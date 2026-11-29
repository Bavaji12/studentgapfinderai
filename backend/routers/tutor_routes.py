"""Source-grounded AI Study Tutor routes."""

import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user, get_db
from backend.models import TutorMessage, User
from backend.schemas import CitationOut, TutorChatRequest, TutorMessageOut
from backend.services.rag_engine import AIConfigurationError, AIGenerationError
from backend.services.tutor_service import answer_student_question


router = APIRouter(prefix="/api/tutor", tags=["AI Study Tutor"])


def _serialize_message(msg: TutorMessage) -> TutorMessageOut:
    raw_cites = json.loads(msg.citations_json) if msg.citations_json else []
    citations = [CitationOut(**c) for c in raw_cites]
    return TutorMessageOut(
        id=msg.id,
        topic_id=msg.topic_id,
        topic_name=msg.topic_name,
        role=msg.role,
        content=msg.content,
        citations=citations,
        insufficient_coverage=msg.insufficient_coverage,
        created_at=msg.created_at,
    )


@router.post("/chat", response_model=TutorMessageOut)
def tutor_chat(
    payload: TutorChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Ask the AI Study Tutor a question answered strictly from uploaded study materials."""
    try:
        msg = answer_student_question(
            db=db,
            user_id=current_user.id,
            question=payload.question,
            topic_id=payload.topic_id,
        )
        return _serialize_message(msg)
    except AIConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except AIGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get("/history", response_model=List[TutorMessageOut])
def tutor_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the authenticated student's AI Study Tutor conversation history."""
    msgs = (
        db.query(TutorMessage)
        .filter(TutorMessage.user_id == current_user.id)
        .order_by(TutorMessage.created_at.asc(), TutorMessage.id.asc())
        .all()
    )
    return [_serialize_message(m) for m in msgs]
