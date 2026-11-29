"""Adaptive time-bound revision schedule planner with historical versioning."""

import json
import math
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from backend.models import ActivityLog, Document, GapReport, RevisionPlan, Topic
from backend.services.gap_analyzer import recalculate_user_gaps
from backend.services.vector_store import get_chunks_by_doc_type


class RevisionPlanError(Exception):
    """Raised when a revision plan cannot be generated."""


def _get_topic_source_refs(user_id: int, topic_names: List[str]) -> Dict[str, str]:
    """Find real uploaded study-material filename/page references matching each topic."""
    chunks = get_chunks_by_doc_type(user_id=user_id, doc_type="study_material", limit=60)
    refs: Dict[str, str] = {}
    for t_name in topic_names:
        tokens = [w.lower() for w in t_name.split() if len(w) > 2]
        for ch in chunks:
            haystack = f"{ch.get('section_heading', '')} {ch.get('text', '')}".lower()
            if any(tok in haystack for tok in tokens):
                page = ch.get("page_number")
                refs[t_name] = f"{ch.get('filename')}, Page {page}" if page else str(ch.get("filename"))
                break
    return refs


def generate_revision_plan(
    db: Session,
    user_id: int,
    available_days: int,
    hours_per_day: float,
    session_duration_minutes: int = 45,
    exam_date: Optional[str] = None,
    trigger_reason: str = "manual",
) -> RevisionPlan:
    """Generate and persist a realistic adaptive day-by-day revision schedule."""
    if available_days < 1:
        raise RevisionPlanError("Available days must be at least 1.")
    if hours_per_day <= 0:
        raise RevisionPlanError("Daily available study hours must be greater than 0.")

    topics = (
        db.query(Topic)
        .filter(Topic.user_id == user_id, Topic.parent_topic_id.is_(None))
        .all()
    )
    if not topics:
        raise RevisionPlanError(
            "No syllabus topics found. Upload a syllabus and generate topics before creating a revision plan."
        )

    gap_reports = db.query(GapReport).filter(GapReport.user_id == user_id).all()
    if not gap_reports:
        gap_reports = recalculate_user_gaps(db, user_id)

    topic_map = {t.id: t for t in topics}
    source_refs = _get_topic_source_refs(user_id, [t.topic_name for t in topics])

    # Build prioritized topic queue (weak & unassessed high priority get larger weight; strong gets minimal maintenance)
    weighted_topics: List[Dict[str, Any]] = []
    for rep in gap_reports:
        topic = topic_map.get(rep.topic_id)
        if topic is None:
            continue
        status_multiplier = {
            "weak": 2.4,
            "not_assessed_high_priority": 1.9,
            "medium": 1.4,
            "not_assessed": 1.2,
            "strong": 0.45,
        }.get(rep.status, 1.0)
        weight = max(0.3, (rep.priority_score + 0.35) * status_multiplier)
        weighted_topics.append(
            {
                "topic_id": topic.id,
                "topic_name": topic.topic_name,
                "status": rep.status,
                "accuracy": rep.accuracy,
                "priority_score": rep.priority_score,
                "exam_frequency": rep.exam_frequency,
                "weight": weight,
                "source_ref": source_refs.get(topic.topic_name),
                "subtopics": [s.topic_name for s in topic.subtopics],
            }
        )

    weighted_topics.sort(key=lambda x: -x["weight"])

    daily_budget_minutes = int(round(hours_per_day * 60))
    session_len = max(15, min(daily_budget_minutes, session_duration_minutes))

    days_schedule: List[Dict[str, Any]] = []
    n_topics = len(weighted_topics)
    topic_cursor = 0

    for day_num in range(1, available_days + 1):
        remaining = daily_budget_minutes
        tasks: List[Dict[str, Any]] = []

        # Reserve break time if studying > 90 minutes in a day
        break_minutes = 10 if daily_budget_minutes >= 100 else 0
        # Reserve retest/practice quiz block every day (20-30 mins if budget allows)
        retest_minutes = min(30, max(15, int(daily_budget_minutes * 0.25))) if daily_budget_minutes >= 45 else 0
        study_budget = remaining - break_minutes - retest_minutes

        # Allocate study blocks to highest-priority topics rotating smoothly across days
        day_topics_added = 0
        while study_budget >= 15 and day_topics_added < max(2, n_topics):
            item = weighted_topics[topic_cursor % n_topics]
            topic_cursor += 1
            day_topics_added += 1

            # Weak topics get a fuller session; strong topics get concise review
            desired = session_len if item["status"] in ("weak", "not_assessed_high_priority", "medium") else min(session_len, 25)
            alloc = min(study_budget, max(15, desired))
            if study_budget - alloc < 15:
                alloc = study_budget

            focus_label = item["subtopics"][(day_num - 1) % len(item["subtopics"])] if item["subtopics"] else item["topic_name"]
            tasks.append(
                {
                    "topic_id": item["topic_id"],
                    "topic_name": item["topic_name"],
                    "task_type": "study",
                    "title": f"{item['topic_name']} – {focus_label}" if focus_label != item["topic_name"] else item["topic_name"],
                    "duration_minutes": alloc,
                    "priority": "high" if item["status"] in ("weak", "not_assessed_high_priority") else ("medium" if item["status"] in ("medium", "not_assessed") else "low"),
                    "status": item["status"],
                    "source_reference": item["source_ref"],
                    "completed": False,
                }
            )
            study_budget -= alloc

            if break_minutes > 0 and len(tasks) == 1 and study_budget > 0:
                tasks.append(
                    {
                        "topic_id": None,
                        "topic_name": "Break",
                        "task_type": "break",
                        "title": "Short Cognitive Break",
                        "duration_minutes": break_minutes,
                        "priority": "low",
                        "status": "break",
                        "source_reference": None,
                        "completed": False,
                    }
                )
                break_minutes = 0

        if retest_minutes > 0:
            retest_target = weighted_topics[0]
            tasks.append(
                {
                    "topic_id": retest_target["topic_id"],
                    "topic_name": retest_target["topic_name"],
                    "task_type": "retest",
                    "title": f"Diagnostic Retest: {retest_target['topic_name']}",
                    "duration_minutes": retest_minutes,
                    "priority": "high",
                    "status": retest_target["status"],
                    "source_reference": retest_target["source_ref"],
                    "completed": False,
                }
            )

        total_planned = sum(t["duration_minutes"] for t in tasks)
        # Strict validation invariant: total daily study time cannot exceed available hours
        assert total_planned <= daily_budget_minutes, "Planned daily minutes exceeded budget."

        days_schedule.append(
            {
                "day": day_num,
                "label": f"Day {day_num}",
                "total_minutes": total_planned,
                "available_minutes": daily_budget_minutes,
                "tasks": tasks,
            }
        )

    plan_payload = {
        "summary": {
            "available_days": available_days,
            "hours_per_day": hours_per_day,
            "total_topics_scheduled": n_topics,
            "top_priority_topic": weighted_topics[0]["topic_name"],
        },
        "days": days_schedule,
    }

    # Preserve historical plans and determine next version number
    prev_plans = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == user_id)
        .order_by(RevisionPlan.version.desc())
        .all()
    )
    next_version = (prev_plans[0].version + 1) if prev_plans else 1
    for p in prev_plans:
        p.is_active = False

    new_plan = RevisionPlan(
        user_id=user_id,
        available_days=available_days,
        hours_per_day=hours_per_day,
        session_duration_minutes=session_len,
        exam_date=exam_date,
        plan_json=json.dumps(plan_payload),
        version=next_version,
        is_active=True,
        trigger_reason=trigger_reason,
    )
    db.add(new_plan)
    db.add(
        ActivityLog(
            user_id=user_id,
            action_type="revision_plan_updated",
            description=f"Generated adaptive revision plan v{next_version} ({available_days} days, {hours_per_day}h/day).",
        )
    )
    db.commit()
    db.refresh(new_plan)
    return new_plan


def adapt_revision_plan_after_quiz(db: Session, user_id: int) -> Optional[RevisionPlan]:
    """Automatically update the student's active revision schedule after a new quiz attempt."""
    active_plan = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == user_id, RevisionPlan.is_active.is_(True))
        .order_by(RevisionPlan.version.desc())
        .first()
    )
    if active_plan is None:
        return None

    return generate_revision_plan(
        db=db,
        user_id=user_id,
        available_days=active_plan.available_days,
        hours_per_day=active_plan.hours_per_day,
        session_duration_minutes=active_plan.session_duration_minutes,
        exam_date=active_plan.exam_date,
        trigger_reason="adaptive_retest_update",
    )
