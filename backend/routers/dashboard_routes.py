"""Database-driven Dashboard and Progress Analytics routes."""

import json
from typing import Any, Dict, List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user, get_db
from backend.models import (
    ActivityLog,
    Document,
    GapReport,
    Quiz,
    QuizAttempt,
    RevisionPlan,
    Topic,
    User,
)
from backend.schemas import DashboardOverviewOut


router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


def _compute_study_streak_days(attempts: List[QuizAttempt], docs: List[Document]) -> int:
    """Compute consecutive unique activity days from actual stored timestamps."""
    dates = set()
    for a in attempts:
        if a.created_at:
            dates.add(a.created_at.date())
    for d in docs:
        if d.created_at:
            dates.add(d.created_at.date())
    if not dates:
        return 0
    sorted_dates = sorted(dates, reverse=True)
    streak = 1
    for idx in range(len(sorted_dates) - 1):
        delta = (sorted_dates[idx] - sorted_dates[idx + 1]).days
        if delta == 1:
            streak += 1
        elif delta > 1:
            break
    return streak


@router.get("/overview", response_model=DashboardOverviewOut)
def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return real database-driven metrics, weak-topic recommendations, tasks, and activity."""
    docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id, Document.processing_status == "completed")
        .all()
    )
    parent_topics = (
        db.query(Topic)
        .filter(Topic.user_id == current_user.id, Topic.parent_topic_id.is_(None))
        .all()
    )
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.created_at.desc())
        .all()
    )
    gap_reports = db.query(GapReport).filter(GapReport.user_id == current_user.id).all()
    topic_lookup = {t.id: t for t in parent_topics}

    weak = sum(1 for g in gap_reports if g.status == "weak")
    medium = sum(1 for g in gap_reports if g.status == "medium")
    strong = sum(1 for g in gap_reports if g.status == "strong")
    not_assessed = sum(1 for g in gap_reports if g.status in ("not_assessed", "not_assessed_high_priority"))

    avg_accuracy = (
        round(sum(a.accuracy for a in attempts) / len(attempts), 4) if attempts else None
    )

    # Upcoming revision tasks from active plan
    active_plan = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == current_user.id, RevisionPlan.is_active.is_(True))
        .order_by(RevisionPlan.version.desc())
        .first()
    )
    upcoming_tasks: List[Dict[str, Any]] = []
    if active_plan:
        plan_data = json.loads(active_plan.plan_json)
        for day in plan_data.get("days", []):
            for task in day.get("tasks", []):
                if not task.get("completed") and task.get("task_type") != "break":
                    upcoming_tasks.append(
                        {
                            "day": day.get("label"),
                            "title": task.get("title"),
                            "topic_name": task.get("topic_name"),
                            "duration_minutes": task.get("duration_minutes"),
                            "priority": task.get("priority"),
                            "source_reference": task.get("source_reference"),
                        }
                    )
                if len(upcoming_tasks) >= 5:
                    break
            if len(upcoming_tasks) >= 5:
                break

    weak_recs = []
    sorted_gaps = sorted(gap_reports, key=lambda g: -g.priority_score)
    for g in sorted_gaps:
        if g.status in ("weak", "not_assessed_high_priority", "medium"):
            t = topic_lookup.get(g.topic_id)
            weak_recs.append(
                {
                    "topic_id": g.topic_id,
                    "topic_name": t.topic_name if t else f"Topic #{g.topic_id}",
                    "status": g.status,
                    "accuracy": g.accuracy,
                    "priority_score": g.priority_score,
                    "recommended_action": g.recommended_action,
                }
            )
        if len(weak_recs) >= 4:
            break

    logs = (
        db.query(ActivityLog)
        .filter(ActivityLog.user_id == current_user.id)
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
        .limit(8)
        .all()
    )
    recent_activity = [
        {
            "id": l.id,
            "action_type": l.action_type,
            "description": l.description,
            "is_demo": l.is_demo,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]

    has_demo = any(a.is_demo for a in attempts) or any(g.is_demo for g in gap_reports)

    return DashboardOverviewOut(
        total_documents=len(docs),
        total_topics=len(parent_topics),
        quizzes_completed=len(attempts),
        average_accuracy=avg_accuracy,
        weak_topics=weak,
        medium_topics=medium,
        strong_topics=strong,
        not_assessed_topics=not_assessed,
        study_streak_days=_compute_study_streak_days(attempts, docs),
        has_demo_data=has_demo,
        upcoming_tasks=upcoming_tasks,
        weak_recommendations=weak_recs,
        recent_activity=recent_activity,
    )


@router.get("/progress")
def get_dashboard_progress(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return chronological attempt history, improvement trend, and daily study time."""
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.created_at.asc(), QuizAttempt.id.asc())
        .all()
    )
    topic_lookup = {
        t.id: t.topic_name for t in db.query(Topic).filter(Topic.user_id == current_user.id).all()
    }
    quiz_lookup = {
        q.id: q.title for q in db.query(Quiz).filter(Quiz.user_id == current_user.id).all()
    }

    attempt_series = [
        {
            "attempt_id": a.id,
            "quiz_id": a.quiz_id,
            "quiz_title": quiz_lookup.get(a.quiz_id, f"Quiz #{a.quiz_id}"),
            "topic_id": a.topic_id,
            "topic_name": topic_lookup.get(a.topic_id, "General"),
            "score": a.score,
            "total_questions": a.total_questions,
            "accuracy_pct": round(a.accuracy * 100, 1),
            "is_demo": a.is_demo,
            "created_at": a.created_at.isoformat(),
        }
        for a in attempts
    ]

    active_plan = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == current_user.id, RevisionPlan.is_active.is_(True))
        .order_by(RevisionPlan.version.desc())
        .first()
    )
    study_time_by_day = []
    if active_plan:
        plan_data = json.loads(active_plan.plan_json)
        for day in plan_data.get("days", []):
            study_time_by_day.append(
                {
                    "day": day.get("label"),
                    "planned_minutes": day.get("total_minutes", 0),
                    "completed_minutes": sum(
                        t.get("duration_minutes", 0)
                        for t in day.get("tasks", [])
                        if t.get("completed")
                    ),
                }
            )

    return {
        "attempt_history": attempt_series,
        "study_time_by_day": study_time_by_day,
    }


@router.get("/topic-performance")
def get_topic_performance(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return topic-wise accuracy, exam weightage, and distribution counts for Recharts."""
    reports = db.query(GapReport).filter(GapReport.user_id == current_user.id).all()
    topic_lookup = {
        t.id: t for t in db.query(Topic).filter(Topic.user_id == current_user.id).all()
    }

    topics_data = []
    for r in reports:
        t = topic_lookup.get(r.topic_id)
        topics_data.append(
            {
                "topic_id": r.topic_id,
                "topic_name": t.topic_name if t else f"Topic #{r.topic_id}",
                "accuracy_pct": round((r.accuracy or 0.0) * 100, 1) if r.accuracy is not None else 0.0,
                "assessed": r.attempted_questions > 0,
                "status": r.status,
                "exam_frequency": r.exam_frequency,
                "priority_score": r.priority_score,
                "attempted_questions": r.attempted_questions,
                "is_demo": r.is_demo,
            }
        )

    distribution = [
        {"name": "Weak", "value": sum(1 for r in reports if r.status == "weak"), "color": "#ef4444"},
        {"name": "Medium", "value": sum(1 for r in reports if r.status == "medium"), "color": "#eab308"},
        {"name": "Strong", "value": sum(1 for r in reports if r.status == "strong"), "color": "#22c55e"},
        {
            "name": "Not Assessed",
            "value": sum(1 for r in reports if r.status in ("not_assessed", "not_assessed_high_priority")),
            "color": "#64748b",
        },
    ]

    return {
        "topics": topics_data,
        "distribution": distribution,
    }
