"""Adaptive revision plan generation, retrieval, task completion, and history routes."""

import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user, get_db
from backend.models import RevisionPlan, User
from backend.schemas import RevisionGenerateRequest, RevisionPlanOut, RevisionTaskToggleRequest
from backend.services.revision_planner import RevisionPlanError, generate_revision_plan


router = APIRouter(prefix="/api/revision", tags=["Revision Planner"])


def _serialize_plan(plan: RevisionPlan) -> RevisionPlanOut:
    return RevisionPlanOut(
        id=plan.id,
        available_days=plan.available_days,
        hours_per_day=plan.hours_per_day,
        session_duration_minutes=plan.session_duration_minutes,
        exam_date=plan.exam_date,
        version=plan.version,
        is_active=plan.is_active,
        trigger_reason=plan.trigger_reason,
        plan=json.loads(plan.plan_json),
        updated_at=plan.updated_at,
    )


@router.post("/generate", response_model=RevisionPlanOut, status_code=status.HTTP_201_CREATED)
def create_revision_plan(
    payload: RevisionGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a personalized, adaptive day-by-day revision schedule."""
    try:
        plan = generate_revision_plan(
            db=db,
            user_id=current_user.id,
            available_days=payload.available_days,
            hours_per_day=payload.hours_per_day,
            session_duration_minutes=payload.session_duration_minutes,
            exam_date=payload.exam_date,
            trigger_reason="manual",
        )
        return _serialize_plan(plan)
    except RevisionPlanError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/current", response_model=RevisionPlanOut)
def get_current_revision_plan(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the active revision schedule for the authenticated student."""
    plan = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == current_user.id, RevisionPlan.is_active.is_(True))
        .order_by(RevisionPlan.version.desc(), RevisionPlan.id.desc())
        .first()
    )
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active revision plan found yet. Generate one using your available days and daily study hours.",
        )
    return _serialize_plan(plan)


@router.patch("/current/task", response_model=RevisionPlanOut)
def toggle_revision_task(
    payload: RevisionTaskToggleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Toggle completion status of a daily study task in the active revision plan."""
    plan = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == current_user.id, RevisionPlan.is_active.is_(True))
        .order_by(RevisionPlan.version.desc())
        .first()
    )
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active revision plan found.")

    data = json.loads(plan.plan_json)
    days = data.get("days", [])
    if not (0 <= payload.day_index < len(days)):
        raise HTTPException(status_code=400, detail="Invalid day index.")
    tasks = days[payload.day_index].get("tasks", [])
    if not (0 <= payload.task_index < len(tasks)):
        raise HTTPException(status_code=400, detail="Invalid task index.")

    tasks[payload.task_index]["completed"] = payload.completed
    plan.plan_json = json.dumps(data)
    db.commit()
    db.refresh(plan)
    return _serialize_plan(plan)


@router.get("/history", response_model=List[RevisionPlanOut])
def get_revision_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return all historical versions of the student's revision schedules."""
    plans = (
        db.query(RevisionPlan)
        .filter(RevisionPlan.user_id == current_user.id)
        .order_by(RevisionPlan.version.desc(), RevisionPlan.id.desc())
        .all()
    )
    return [_serialize_plan(p) for p in plans]
