"""Knowledge Gap Analysis Engine – the primary diagnostic output of GapFinder AI."""

from collections import defaultdict
import json
from typing import Dict, List
from sqlalchemy.orm import Session

from backend.models import GapReport, Question, QuizAttempt, StudentAnswer, Topic
from backend.utils.scoring import (
    calculate_priority_score,
    classify_accuracy,
    determine_confidence,
)


STATUS_SORT_ORDER = {
    "weak": 0,
    "not_assessed_high_priority": 1,
    "medium": 2,
    "not_assessed": 3,
    "strong": 4,
}


def _build_diagnostic_reason(
    topic_name: str,
    status: str,
    accuracy: float | None,
    attempted: int,
    correct: int,
    exam_freq: int,
    subtopic_breakdown: List[Dict],
) -> tuple[str, str]:
    """Generate human-readable diagnostic reason and recommended next action based on real attempt data."""
    if status == "not_assessed_high_priority":
        reason = (
            f"{topic_name} has not been assessed yet, but appears {exam_freq} time(s) in uploaded past papers. "
            "It carries high exam importance without measured mastery."
        )
        action = f"Take a 3-question diagnostic quiz on {topic_name} immediately to establish your baseline."
        return reason, action

    if status == "not_assessed":
        reason = f"{topic_name} has not been tested in any diagnostic quiz yet."
        action = f"Generate an initial diagnostic quiz on {topic_name} to measure your understanding."
        return reason, action

    pct = round((accuracy or 0.0) * 100)
    weak_subs = [s["subtopic"] for s in subtopic_breakdown if s["accuracy"] < 0.6]
    sub_phrase = f" Most errors occurred in: {', '.join(weak_subs[:3])}." if weak_subs else ""

    if status == "weak":
        reason = (
            f"{topic_name} is currently weak ({pct}% accuracy across {attempted} attempted question(s), "
            f"{correct} correct).{sub_phrase}"
        )
        action = f"Review your study notes on {weak_subs[0] if weak_subs else topic_name} and schedule a retest."
    elif status == "medium":
        reason = (
            f"{topic_name} shows partial mastery ({pct}% accuracy across {attempted} attempted question(s), "
            f"{correct} correct).{sub_phrase}"
        )
        action = f"Target the remaining weak concepts in {weak_subs[0] if weak_subs else topic_name} with medium/hard practice."
    else:
        reason = (
            f"{topic_name} is strong ({pct}% accuracy across {attempted} attempted question(s), "
            f"{correct} correct)."
        )
        action = "Maintain with light spaced review and prioritize weaker topics."

    return reason, action


def recalculate_user_gaps(db: Session, user_id: int) -> List[GapReport]:
    """Recalculate topic and subtopic knowledge gaps from all persisted quiz attempts for user_id."""
    parent_topics = (
        db.query(Topic)
        .filter(Topic.user_id == user_id, Topic.parent_topic_id.is_(None))
        .all()
    )

    if not parent_topics:
        db.query(GapReport).filter(GapReport.user_id == user_id).delete()
        db.commit()
        return []

    max_freq = max((t.past_paper_frequency for t in parent_topics), default=1) or 1

    # Load all attempts & answers joined with question metadata
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user_id)
        .order_by(QuizAttempt.created_at.asc())
        .all()
    )

    topic_stats: Dict[int, Dict] = {}
    for t in parent_topics:
        topic_stats[t.id] = {
            "scores": [],
            "correct_count": 0,
            "incorrect_count": 0,
            "subtopics": defaultdict(lambda: {"attempted": 0, "score_sum": 0.0, "correct": 0}),
            "has_real_attempt": False,
            "has_demo_attempt": False,
        }

    for attempt in attempts:
        if attempt.topic_id not in topic_stats:
            continue
        bucket = topic_stats[attempt.topic_id]
        if attempt.is_demo:
            bucket["has_demo_attempt"] = True
        else:
            bucket["has_real_attempt"] = True

        answers = (
            db.query(StudentAnswer, Question)
            .join(Question, Question.id == StudentAnswer.question_id)
            .filter(StudentAnswer.attempt_id == attempt.id)
            .all()
        )
        for ans, q in answers:
            bucket["scores"].append(float(ans.score))
            if ans.is_correct:
                bucket["correct_count"] += 1
            else:
                bucket["incorrect_count"] += 1

            sub_name = q.subtopic_name or "General"
            sub_b = bucket["subtopics"][sub_name]
            sub_b["attempted"] += 1
            sub_b["score_sum"] += float(ans.score)
            if ans.is_correct:
                sub_b["correct"] += 1

    # Replace existing gap reports cleanly for this user
    db.query(GapReport).filter(GapReport.user_id == user_id).delete()
    db.flush()

    reports: List[GapReport] = []
    for t in parent_topics:
        bucket = topic_stats[t.id]
        attempted = len(bucket["scores"])
        correct = bucket["correct_count"]
        incorrect = bucket["incorrect_count"]
        accuracy = round(sum(bucket["scores"]) / attempted, 4) if attempted > 0 else None

        status = classify_accuracy(
            accuracy=accuracy,
            attempted_questions=attempted,
            exam_frequency=t.past_paper_frequency,
        )
        priority = calculate_priority_score(
            accuracy=accuracy,
            attempted_questions=attempted,
            exam_frequency=t.past_paper_frequency,
            max_exam_frequency=max_freq,
            syllabus_weightage=t.syllabus_weightage,
        )
        confidence = determine_confidence(attempted)

        sub_breakdown = []
        for sub_name, sb in bucket["subtopics"].items():
            sub_acc = round(sb["score_sum"] / sb["attempted"], 4) if sb["attempted"] > 0 else 0.0
            sub_status = classify_accuracy(sub_acc, sb["attempted"], 0)
            sub_breakdown.append(
                {
                    "subtopic": sub_name,
                    "attempted": sb["attempted"],
                    "correct": sb["correct"],
                    "accuracy": sub_acc,
                    "status": sub_status,
                }
            )
        sub_breakdown.sort(key=lambda x: x["accuracy"])

        reason, action = _build_diagnostic_reason(
            topic_name=t.topic_name,
            status=status,
            accuracy=accuracy,
            attempted=attempted,
            correct=correct,
            exam_freq=t.past_paper_frequency,
            subtopic_breakdown=sub_breakdown,
        )

        is_demo_only = bucket["has_demo_attempt"] and not bucket["has_real_attempt"]
        report = GapReport(
            user_id=user_id,
            topic_id=t.id,
            accuracy=accuracy,
            status=status,
            attempted_questions=attempted,
            correct_answers=correct,
            incorrect_answers=incorrect,
            exam_frequency=t.past_paper_frequency,
            priority_score=priority,
            diagnostic_reason=reason,
            confidence=confidence,
            subtopic_breakdown_json=json.dumps(sub_breakdown),
            recommended_action=action,
            is_demo=is_demo_only,
        )
        db.add(report)
        reports.append(report)

    db.commit()
    return get_sorted_gap_reports(db, user_id)


def get_sorted_gap_reports(db: Session, user_id: int) -> List[GapReport]:
    """Return user's gap reports ordered: Weak -> Not Assessed High Priority -> Medium -> Not Assessed -> Strong."""
    reports = (
        db.query(GapReport)
        .filter(GapReport.user_id == user_id)
        .all()
    )
    for r in reports:
        _ = r.topic
    reports.sort(
        key=lambda r: (
            STATUS_SORT_ORDER.get(r.status, 99),
            -r.priority_score,
            r.topic_id,
        )
    )
    return reports
