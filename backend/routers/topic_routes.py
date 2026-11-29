"""Syllabus topic extraction and past-paper question mapping routes."""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user, get_db
from backend.models import PastPaperQuestion, Topic, User
from backend.schemas import (
    PastPaperQuestionOut,
    TopicGenerateRequest,
    TopicManualMapRequest,
    TopicOut,
)
from backend.services.gap_analyzer import recalculate_user_gaps
from backend.services.rag_engine import AIConfigurationError, AIGenerationError
from backend.services.topic_mapper import (
    TopicMappingError,
    extract_topics_from_syllabus,
    get_topic_tree,
    manually_map_past_paper_question,
    map_past_papers_to_topics,
)


router = APIRouter(prefix="/api/topics", tags=["Topics"])


@router.post("/generate", response_model=List[TopicOut])
def generate_topics(
    payload: TopicGenerateRequest = TopicGenerateRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Extract hierarchical syllabus topics and subtopics from uploaded syllabus documents."""
    try:
        topics = extract_topics_from_syllabus(
            db=db,
            user_id=current_user.id,
            document_ids=payload.document_ids,
        )
        recalculate_user_gaps(db, current_user.id)
        return topics
    except TopicMappingError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except AIConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except AIGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get("", response_model=List[TopicOut])
def list_topics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List the student's hierarchical topic tree."""
    return get_topic_tree(db, current_user.id)


@router.get("/past-papers/questions", response_model=List[PastPaperQuestionOut])
def list_past_paper_questions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List extracted past-paper questions including low-confidence / unmapped ones for review."""
    rows = (
        db.query(PastPaperQuestion)
        .filter(PastPaperQuestion.user_id == current_user.id)
        .order_by(PastPaperQuestion.mapping_status.asc(), PastPaperQuestion.confidence.asc())
        .all()
    )
    topic_lookup = {
        t.id: t.topic_name
        for t in db.query(Topic).filter(Topic.user_id == current_user.id).all()
    }
    return [
        PastPaperQuestionOut(
            id=r.id,
            topic_id=r.topic_id,
            topic_name=topic_lookup.get(r.topic_id) if r.topic_id else None,
            question_text=r.question_text,
            source_filename=r.source_filename,
            source_page=r.source_page,
            confidence=r.confidence,
            mapping_status=r.mapping_status,
        )
        for r in rows
    ]


@router.post("/past-papers/assign", response_model=PastPaperQuestionOut)
def assign_past_paper_question(
    payload: TopicManualMapRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Manually map or confirm a low-confidence past-paper question to a syllabus topic."""
    try:
        ppq = manually_map_past_paper_question(
            db=db,
            user_id=current_user.id,
            question_id=payload.past_paper_question_id,
            topic_id=payload.topic_id,
        )
        recalculate_user_gaps(db, current_user.id)
        topic = db.query(Topic).filter(Topic.id == ppq.topic_id).first()
        return PastPaperQuestionOut(
            id=ppq.id,
            topic_id=ppq.topic_id,
            topic_name=topic.topic_name if topic else None,
            question_text=ppq.question_text,
            source_filename=ppq.source_filename,
            source_page=ppq.source_page,
            confidence=ppq.confidence,
            mapping_status=ppq.mapping_status,
        )
    except TopicMappingError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/map-past-papers")
def map_past_papers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Extract past-paper questions, match to syllabus topics, and update exam frequency."""
    try:
        result = map_past_papers_to_topics(db=db, user_id=current_user.id)
        recalculate_user_gaps(db, current_user.id)
        return result
    except TopicMappingError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except AIConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except AIGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get("/{topic_id}", response_model=TopicOut)
def get_topic(
    topic_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get details and subtopics for a single topic owned by the student."""
    topic = (
        db.query(Topic)
        .filter(Topic.id == topic_id, Topic.user_id == current_user.id)
        .first()
    )
    if topic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    _ = topic.subtopics
    return topic
