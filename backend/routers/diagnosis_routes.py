"""Knowledge gap diagnosis routes."""

import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user, get_db
from backend.models import GapReport, User
from backend.schemas import GapReportOut, SubtopicBreakdownItem
from backend.services.gap_analyzer import get_sorted_gap_reports, recalculate_user_gaps


router = APIRouter(prefix="/api/diagnosis", tags=["Diagnosis"])


def _serialize_gap_report(report: GapReport) -> GapReportOut:
    raw_subs = json.loads(report.subtopic_breakdown_json) if report.subtopic_breakdown_json else []
    subs = [SubtopicBreakdownItem(**item) for item in raw_subs]
    return GapReportOut(
        id=report.id,
        topic_id=report.topic_id,
        topic_name=report.topic.topic_name if report.topic else f"Topic #{report.topic_id}",
        accuracy=report.accuracy,
        status=report.status,
        attempted_questions=report.attempted_questions,
        correct_answers=report.correct_answers,
        incorrect_answers=report.incorrect_answers,
        exam_frequency=report.exam_frequency,
        priority_score=report.priority_score,
        diagnostic_reason=report.diagnostic_reason,
        confidence=report.confidence,
        subtopic_breakdown=subs,
        recommended_action=report.recommended_action,
        is_demo=report.is_demo,
        updated_at=report.updated_at,
    )


@router.get("", response_model=List[GapReportOut])
def get_gap_reports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get prioritized topic-level knowledge gap reports for the authenticated student."""
    reports = get_sorted_gap_reports(db, current_user.id)
    if not reports:
        reports = recalculate_user_gaps(db, current_user.id)
    return [_serialize_gap_report(r) for r in reports]


@router.post("/recalculate", response_model=List[GapReportOut])
def recalculate_gaps(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Recalculate all topic and subtopic knowledge gaps from quiz attempts and exam weightage."""
    reports = recalculate_user_gaps(db, current_user.id)
    return [_serialize_gap_report(r) for r in reports]


@router.get("/{topic_id}", response_model=GapReportOut)
def get_topic_gap_report(
    topic_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get detailed gap diagnosis for a single topic."""
    report = (
        db.query(GapReport)
        .filter(GapReport.user_id == current_user.id, GapReport.topic_id == topic_id)
        .first()
    )
    if report is None:
        reports = recalculate_user_gaps(db, current_user.id)
        report = next((r for r in reports if r.topic_id == topic_id), None)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gap report not found for topic.")
    _ = report.topic
    return _serialize_gap_report(report)
