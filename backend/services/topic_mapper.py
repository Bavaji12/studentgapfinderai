"""Syllabus topic extraction and past-paper question mapping service."""

from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from backend.models import ActivityLog, Document, PastPaperQuestion, Topic
from backend.services.rag_engine import (
    STRICT_RAG_SYSTEM_INSTRUCTION,
    call_gemini_json,
    format_context_block,
)
from backend.services.vector_store import get_chunks_by_doc_type


class TopicMappingError(Exception):
    """Raised when syllabus or past paper mapping prerequisites fail."""


def extract_topics_from_syllabus(
    db: Session,
    user_id: int,
    document_ids: Optional[List[int]] = None,
) -> List[Topic]:
    """Retrieve uploaded syllabus chunks, extract structured topics/subtopics via Gemini, and persist in SQLite."""
    syllabus_docs = (
        db.query(Document)
        .filter(
            Document.user_id == user_id,
            Document.document_type == "syllabus",
            Document.processing_status == "completed",
        )
        .all()
    )
    if document_ids:
        syllabus_docs = [d for d in syllabus_docs if d.id in document_ids]

    if not syllabus_docs:
        raise TopicMappingError(
            "No processed syllabus document found. Please upload a Syllabus PDF or TXT file first."
        )

    chunks = get_chunks_by_doc_type(user_id=user_id, doc_type="syllabus", limit=45)
    if document_ids:
        allowed_ids = {str(did) for did in document_ids}
        # Filter via document filenames as chunks also store document_id in metadata
        allowed_names = {d.filename for d in syllabus_docs}
        chunks = [c for c in chunks if c.get("filename") in allowed_names or c.get("document_id") in allowed_ids]

    if not chunks:
        raise TopicMappingError("No syllabus text chunks available for topic extraction.")

    context_block = format_context_block(chunks[:30])
    prompt = f"""Analyze the uploaded syllabus context below and extract a clean hierarchy of main topics and their subtopics.

{context_block}

Return strictly valid JSON with this exact schema:
{{
  "topics": [
    {{
      "name": "Topic Name",
      "description": "Concise 1-sentence summary grounded in the syllabus",
      "weightage": 1.0,
      "subtopics": [
        {{
          "name": "Subtopic Name",
          "description": "Brief subtopic scope"
        }}
      ]
    }}
  ]
}}

Rules:
- Only extract topics explicitly mentioned in the syllabus context.
- weightage must be a positive float between 0.5 and 2.0 (default 1.0 if unspecified).
- Extract at least 1 topic and include subtopics where present in the syllabus."""

    data = call_gemini_json(prompt, system_instruction=STRICT_RAG_SYSTEM_INSTRUCTION, temperature=0.1)
    raw_topics = data.get("topics") if isinstance(data, dict) else None
    if not isinstance(raw_topics, list) or not raw_topics:
        raise TopicMappingError("Failed to extract structured topics from the uploaded syllabus.")

    # Upsert topics without wiping existing user performance unless brand new
    existing_parents = {
        t.topic_name.lower(): t
        for t in db.query(Topic).filter(Topic.user_id == user_id, Topic.parent_topic_id.is_(None)).all()
    }

    created_or_updated: List[Topic] = []
    for item in raw_topics:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        t_name = str(item["name"]).strip()[:255]
        t_desc = str(item.get("description") or "").strip()
        try:
            weight = float(item.get("weightage", 1.0))
        except (TypeError, ValueError):
            weight = 1.0
        weight = max(0.5, min(2.0, weight))

        parent = existing_parents.get(t_name.lower())
        if parent is None:
            parent = Topic(
                user_id=user_id,
                parent_topic_id=None,
                topic_name=t_name,
                description=t_desc,
                syllabus_weightage=weight,
                past_paper_frequency=0,
            )
            db.add(parent)
            db.flush()
            existing_parents[t_name.lower()] = parent
        else:
            if t_desc:
                parent.description = t_desc
            parent.syllabus_weightage = weight

        existing_subs = {
            s.topic_name.lower(): s
            for s in db.query(Topic).filter(Topic.user_id == user_id, Topic.parent_topic_id == parent.id).all()
        }
        for sub in item.get("subtopics") or []:
            if not isinstance(sub, dict) or not sub.get("name"):
                continue
            s_name = str(sub["name"]).strip()[:255]
            s_desc = str(sub.get("description") or "").strip()
            if s_name.lower() not in existing_subs:
                child = Topic(
                    user_id=user_id,
                    parent_topic_id=parent.id,
                    topic_name=s_name,
                    description=s_desc,
                    syllabus_weightage=1.0,
                    past_paper_frequency=0,
                )
                db.add(child)
                existing_subs[s_name.lower()] = child

        created_or_updated.append(parent)

    db.add(
        ActivityLog(
            user_id=user_id,
            action_type="topics_extracted",
            description=f"Extracted {len(created_or_updated)} syllabus topics from uploaded syllabus.",
        )
    )
    db.commit()
    return get_topic_tree(db, user_id)


def get_topic_tree(db: Session, user_id: int) -> List[Topic]:
    """Return parent topics with eager-loaded subtopics for user_id."""
    parents = (
        db.query(Topic)
        .filter(Topic.user_id == user_id, Topic.parent_topic_id.is_(None))
        .order_by(Topic.past_paper_frequency.desc(), Topic.id.asc())
        .all()
    )
    # Trigger subtopics relationship load while session is open
    for p in parents:
        _ = p.subtopics
    return parents


def recompute_past_paper_frequencies(db: Session, user_id: int) -> None:
    """Recompute topic past_paper_frequency strictly from stored PastPaperQuestion mappings."""
    topics = db.query(Topic).filter(Topic.user_id == user_id).all()
    counts: Dict[int, int] = {t.id: 0 for t in topics}
    mapped = (
        db.query(PastPaperQuestion)
        .filter(
            PastPaperQuestion.user_id == user_id,
            PastPaperQuestion.topic_id.isnot(None),
            PastPaperQuestion.mapping_status == "mapped",
        )
        .all()
    )
    for q in mapped:
        if q.topic_id in counts:
            counts[q.topic_id] += 1

    # Propagate child counts up to parent if any question was mapped to a subtopic
    topic_by_id = {t.id: t for t in topics}
    for t in topics:
        t.past_paper_frequency = counts.get(t.id, 0)
    for t in topics:
        if t.parent_topic_id and t.parent_topic_id in topic_by_id:
            topic_by_id[t.parent_topic_id].past_paper_frequency += counts.get(t.id, 0)
    db.flush()


def map_past_papers_to_topics(db: Session, user_id: int) -> Dict[str, Any]:
    """Extract questions from uploaded past papers and map them to user's syllabus topics."""
    paper_docs = (
        db.query(Document)
        .filter(
            Document.user_id == user_id,
            Document.document_type == "past_paper",
            Document.processing_status == "completed",
        )
        .all()
    )
    if not paper_docs:
        raise TopicMappingError(
            "No processed past-paper documents found. Please upload a Past Paper PDF or TXT file first."
        )

    parent_topics = (
        db.query(Topic)
        .filter(Topic.user_id == user_id, Topic.parent_topic_id.is_(None))
        .all()
    )
    if not parent_topics:
        raise TopicMappingError(
            "No syllabus topics exist yet. Please generate topics from your syllabus before mapping past papers."
        )

    chunks = get_chunks_by_doc_type(user_id=user_id, doc_type="past_paper", limit=45)
    if not chunks:
        raise TopicMappingError("No text chunks found in uploaded past papers.")

    topic_catalog = [
        {
            "id": t.id,
            "name": t.topic_name,
            "subtopics": [s.topic_name for s in t.subtopics],
        }
        for t in parent_topics
    ]
    topic_lookup = {t.id: t for t in parent_topics}
    doc_lookup = {d.filename: d.id for d in paper_docs}

    context_block = format_context_block(chunks[:30])
    prompt = f"""Extract individual examination questions from the past-paper context below and match each question to the closest syllabus topic from the provided topic list.

Syllabus Topics:
{topic_catalog}

Past Paper Context:
{context_block}

Return strictly valid JSON:
{{
  "questions": [
    {{
      "question_text": "Exact or faithfully extracted exam question",
      "matched_topic_id": 1,
      "confidence": 0.85,
      "source_filename": "exact filename from context",
      "source_page": 1
    }}
  ]
}}

Rules:
- Only extract questions actually present in the past paper context.
- matched_topic_id must be one of the provided syllabus topic IDs, or null if no topic matches.
- confidence must be between 0.0 and 1.0 reflecting match certainty."""

    data = call_gemini_json(prompt, system_instruction=STRICT_RAG_SYSTEM_INSTRUCTION, temperature=0.1)
    extracted = data.get("questions") if isinstance(data, dict) else None
    if not isinstance(extracted, list):
        raise TopicMappingError("Failed to extract structured questions from past papers.")

    # Clear prior auto-extracted questions for these documents so re-running is idempotent
    db.query(PastPaperQuestion).filter(PastPaperQuestion.user_id == user_id).delete()

    mapped_count = 0
    review_count = 0
    for q in extracted:
        if not isinstance(q, dict) or not q.get("question_text"):
            continue
        q_text = str(q["question_text"]).strip()
        raw_tid = q.get("matched_topic_id")
        try:
            conf = max(0.0, min(1.0, float(q.get("confidence", 0.0))))
        except (TypeError, ValueError):
            conf = 0.0

        valid_tid = raw_tid if isinstance(raw_tid, int) and raw_tid in topic_lookup else None
        if valid_tid is not None and conf >= 0.55:
            status = "mapped"
            mapped_count += 1
        elif valid_tid is not None:
            status = "needs_review"
            review_count += 1
        else:
            status = "unmapped"
            review_count += 1

        src_file = str(q.get("source_filename") or paper_docs[0].filename)
        if src_file not in doc_lookup:
            src_file = paper_docs[0].filename
        src_page = q.get("source_page") if isinstance(q.get("source_page"), int) else 1

        db.add(
            PastPaperQuestion(
                user_id=user_id,
                document_id=doc_lookup.get(src_file),
                topic_id=valid_tid,
                question_text=q_text,
                source_filename=src_file,
                source_page=src_page,
                confidence=round(conf, 2),
                mapping_status=status,
            )
        )

    db.flush()
    recompute_past_paper_frequencies(db, user_id)
    db.add(
        ActivityLog(
            user_id=user_id,
            action_type="past_papers_mapped",
            description=f"Mapped {mapped_count} past-paper questions ({review_count} flagged for review).",
        )
    )
    db.commit()
    return {
        "mapped_count": mapped_count,
        "needs_review_count": review_count,
        "total_extracted": mapped_count + review_count,
    }


def manually_map_past_paper_question(
    db: Session,
    user_id: int,
    question_id: int,
    topic_id: int,
) -> PastPaperQuestion:
    """Allow student to review and confirm/assign a low-confidence or unmapped past-paper question."""
    ppq = (
        db.query(PastPaperQuestion)
        .filter(PastPaperQuestion.id == question_id, PastPaperQuestion.user_id == user_id)
        .first()
    )
    if ppq is None:
        raise TopicMappingError("Past-paper question not found.")

    topic = db.query(Topic).filter(Topic.id == topic_id, Topic.user_id == user_id).first()
    if topic is None:
        raise TopicMappingError("Target topic not found.")

    ppq.topic_id = topic.id
    ppq.confidence = 1.0
    ppq.mapping_status = "mapped"
    db.flush()
    recompute_past_paper_frequencies(db, user_id)
    db.commit()
    db.refresh(ppq)
    return ppq
