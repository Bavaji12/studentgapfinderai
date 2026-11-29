"""Strict source-grounded AI Study Tutor service."""

import json
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from backend.models import Topic, TutorMessage
from backend.services.rag_engine import (
    STRICT_RAG_SYSTEM_INSTRUCTION,
    call_gemini_text,
    format_context_block,
    retrieve_topic_context,
)
from backend.utils.citation_utils import deduplicate_citations


INSUFFICIENT_COVERAGE_MESSAGE = (
    "This topic is not sufficiently covered in your uploaded study materials. "
    "Please upload relevant study notes or textbook pages containing this concept so I can provide a grounded explanation with citations."
)


def answer_student_question(
    db: Session,
    user_id: int,
    question: str,
    topic_id: Optional[int] = None,
) -> TutorMessage:
    """Answer a student's question exclusively from retrieved uploaded study material with citations."""
    topic_name: Optional[str] = None
    if topic_id is not None:
        topic = db.query(Topic).filter(Topic.id == topic_id, Topic.user_id == user_id).first()
        if topic:
            topic_name = topic.topic_name

    # Persist user message
    user_msg = TutorMessage(
        user_id=user_id,
        topic_id=topic_id,
        topic_name=topic_name,
        role="user",
        content=question.strip(),
        citations_json=json.dumps([]),
        insufficient_coverage=False,
    )
    db.add(user_msg)
    db.flush()

    search_query = f"{topic_name}: {question}" if topic_name else question
    retrieval = retrieve_topic_context(
        user_id=user_id,
        topic_name=topic_name or question,
        top_k=4,
        document_type="study_material",
        query=search_query,
    )

    if not retrieval["sufficient_evidence"]:
        assistant_msg = TutorMessage(
            user_id=user_id,
            topic_id=topic_id,
            topic_name=topic_name,
            role="assistant",
            content=INSUFFICIENT_COVERAGE_MESSAGE,
            citations_json=json.dumps([]),
            insufficient_coverage=True,
        )
        db.add(assistant_msg)
        db.commit()
        db.refresh(assistant_msg)
        return assistant_msg

    chunks = retrieval["chunks"]
    context_block = format_context_block(chunks)

    # Recent conversation history for follow-up continuity
    recent_msgs = (
        db.query(TutorMessage)
        .filter(TutorMessage.user_id == user_id, TutorMessage.id < user_msg.id)
        .order_by(TutorMessage.id.desc())
        .limit(4)
        .all()
    )
    history_lines = [
        f"{m.role.upper()}: {m.content[:300]}" for m in reversed(recent_msgs)
    ]
    history_text = "\n".join(history_lines) if history_lines else "None"

    prompt = f"""Answer the student's study question clearly and pedagogically using ONLY the retrieved study material below.

Selected Topic: {topic_name or "General"}
Recent Conversation:
{history_text}

Student Question:
{question}

Retrieved Study Material:
{context_block}

Instructions:
- Answer strictly using facts from the <source_context> blocks above.
- Include inline citations in the format [Filename, Page X] for factual points.
- If the retrieved chunks do not contain enough evidence to answer the question, respond ONLY with:
  "This topic is not sufficiently covered in your uploaded study materials."
- Do not fabricate citations or bring in outside facts."""

    answer_text = call_gemini_text(
        prompt,
        system_instruction=STRICT_RAG_SYSTEM_INSTRUCTION,
        temperature=0.2,
    )

    insufficient = "not sufficiently covered in your uploaded study materials" in answer_text.lower()
    citations = [] if insufficient else deduplicate_citations(chunks)

    assistant_msg = TutorMessage(
        user_id=user_id,
        topic_id=topic_id,
        topic_name=topic_name,
        role="assistant",
        content=answer_text,
        citations_json=json.dumps(citations),
        insufficient_coverage=insufficient,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)
    return assistant_msg
