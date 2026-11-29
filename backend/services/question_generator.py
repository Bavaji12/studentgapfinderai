"""Grounded diagnostic quiz generation service (two-stage RAG)."""

import json
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from backend.models import ActivityLog, Question, Quiz, Topic
from backend.services.rag_engine import (
    AIGenerationError,
    STRICT_RAG_SYSTEM_INSTRUCTION,
    call_gemini_json,
    format_context_block,
    retrieve_topic_context,
)


class QuizGenerationError(Exception):
    """Raised when grounded quiz generation cannot proceed."""


def _validate_and_normalize_questions(
    raw_questions: Any,
    allowed_chunks: List[Dict[str, Any]],
    topic_name: str,
    default_difficulty: str,
) -> List[Dict[str, Any]]:
    """Strictly validate generated question schemas, MCQ options, and source chunk references."""
    if not isinstance(raw_questions, list) or not raw_questions:
        raise AIGenerationError("Quiz generator returned no valid questions.")

    chunk_map = {c["chunk_id"]: c for c in allowed_chunks if c.get("chunk_id")}
    fallback_chunk = allowed_chunks[0]
    validated: List[Dict[str, Any]] = []

    for item in raw_questions:
        if not isinstance(item, dict):
            continue
        q_text = str(item.get("question") or "").strip()
        q_type = str(item.get("question_type") or "mcq").strip().lower()
        if q_type not in ("mcq", "short_answer"):
            q_type = "mcq" if item.get("options") else "short_answer"

        correct_answer = str(item.get("correct_answer") or "").strip()
        explanation = str(item.get("explanation") or "").strip()
        if not q_text or not correct_answer or not explanation:
            continue

        options: Optional[List[str]] = None
        if q_type == "mcq":
            raw_opts = item.get("options")
            if not isinstance(raw_opts, list):
                continue
            cleaned_opts = [str(o).strip() for o in raw_opts if str(o).strip()]
            # Deduplicate preserving order
            dedup_opts = list(dict.fromkeys(cleaned_opts))
            if len(dedup_opts) != 4:
                continue
            if correct_answer not in dedup_opts:
                # Try case-insensitive match
                matched = next((o for o in dedup_opts if o.lower() == correct_answer.lower()), None)
                if matched is None:
                    continue
                correct_answer = matched
            options = dedup_opts

        # Verify source chunk IDs and citation strictly match retrieved context
        raw_chunk_ids = item.get("source_chunk_ids") or []
        valid_chunk_ids = [cid for cid in raw_chunk_ids if isinstance(cid, str) and cid in chunk_map]
        citation_obj = item.get("citation") if isinstance(item.get("citation"), dict) else {}

        if valid_chunk_ids:
            ref_chunk = chunk_map[valid_chunk_ids[0]]
        else:
            # Match by filename + page if provided, else reject fabricated filenames
            req_fname = str(citation_obj.get("filename") or "").strip()
            matched_chunk = next((c for c in allowed_chunks if c.get("filename") == req_fname), None)
            if matched_chunk is None:
                continue
            ref_chunk = matched_chunk
            valid_chunk_ids = [ref_chunk["chunk_id"]]

        difficulty = str(item.get("difficulty") or default_difficulty).strip().lower()
        if difficulty not in ("easy", "medium", "hard"):
            difficulty = default_difficulty

        subtopic = str(item.get("subtopic") or topic_name).strip()[:255]

        validated.append(
            {
                "question": q_text,
                "question_type": q_type,
                "options": options,
                "correct_answer": correct_answer,
                "explanation": explanation,
                "difficulty": difficulty,
                "topic": topic_name,
                "subtopic": subtopic,
                "source_filename": ref_chunk["filename"],
                "source_page": ref_chunk.get("page_number"),
                "source_section": ref_chunk.get("section_heading"),
                "source_chunk_id": valid_chunk_ids[0],
            }
        )

    if not validated:
        raise AIGenerationError(
            "Generated questions failed grounding or schema validation against the retrieved study material."
        )
    return validated


def generate_grounded_quiz(
    db: Session,
    user_id: int,
    topic_id: int,
    difficulty: str = "medium",
    num_questions: int = 3,
) -> Quiz:
    """Two-stage grounded quiz generation: Retrieve topic study material, then generate validated questions."""
    topic = db.query(Topic).filter(Topic.id == topic_id, Topic.user_id == user_id).first()
    if topic is None:
        raise QuizGenerationError("Selected topic not found.")

    subtopic_names = [s.topic_name for s in topic.subtopics]
    search_query = f"{topic.topic_name} {' '.join(subtopic_names[:4])}".strip()

    # STAGE A: Retrieve study material chunks for this user and topic
    retrieval = retrieve_topic_context(
        user_id=user_id,
        topic_name=topic.topic_name,
        top_k=5,
        document_type="study_material",
        query=search_query,
    )
    if not retrieval["sufficient_evidence"]:
        raise QuizGenerationError(
            f"This topic ('{topic.topic_name}') is not sufficiently covered in your uploaded study materials. "
            "Please upload relevant Study Material documents before generating a diagnostic quiz."
        )

    chunks = retrieval["chunks"]
    context_block = format_context_block(chunks)

    # Fetch existing questions on this topic to discourage repetition across attempts
    previous_questions = (
        db.query(Question.question_text)
        .join(Quiz, Quiz.id == Question.quiz_id)
        .filter(Quiz.user_id == user_id, Quiz.topic_id == topic.id)
        .order_by(Question.id.desc())
        .limit(12)
        .all()
    )
    prev_list = [row[0] for row in previous_questions]

    subtopic_hint = f"Subtopics to cover where supported: {subtopic_names}." if subtopic_names else ""
    avoid_hint = f"Avoid repeating these earlier questions:\n{prev_list}" if prev_list else ""

    # STAGE B: Generate strictly grounded questions
    prompt = f"""Generate {num_questions} diagnostic quiz questions for the topic "{topic.topic_name}" at "{difficulty}" difficulty.
{subtopic_hint}
{avoid_hint}

Include a mix of multiple-choice ("mcq") and short-answer ("short_answer") questions (at least 1 short_answer if num_questions >= 2).

Retrieved Student Study Material:
{context_block}

Return strictly valid JSON with this exact schema:
{{
  "questions": [
    {{
      "question": "Clear diagnostic question grounded strictly in the retrieved context",
      "question_type": "mcq",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "correct_answer": "Exact text of the single correct option",
      "explanation": "Explanation citing facts from the retrieved context",
      "difficulty": "{difficulty}",
      "topic": "{topic.topic_name}",
      "subtopic": "Specific subtopic tested",
      "citation": {{
        "filename": "exact filename from <source_context>",
        "page_number": 1,
        "section_heading": "exact section_heading from <source_context>"
      }},
      "source_chunk_ids": ["exact chunk_id from <source_context>"]
    }}
  ]
}}

Rules:
- Every question, answer, and explanation MUST come strictly from the <source_context> blocks above.
- For "mcq", provide exactly 4 distinct options and set "correct_answer" to the exact string of the single right option.
- For "short_answer", set "options" to null and provide a concise expected answer grounded in the notes.
- source_chunk_ids must contain exact chunk_id values from <source_context>."""

    payload = call_gemini_json(prompt, system_instruction=STRICT_RAG_SYSTEM_INSTRUCTION, temperature=0.25)
    validated = _validate_and_normalize_questions(
        payload.get("questions") if isinstance(payload, dict) else None,
        allowed_chunks=chunks,
        topic_name=topic.topic_name,
        default_difficulty=difficulty,
    )

    quiz = Quiz(
        user_id=user_id,
        topic_id=topic.id,
        title=f"{topic.topic_name} Diagnostic ({difficulty.title()})",
        difficulty=difficulty,
        total_questions=len(validated),
        is_demo=False,
    )
    db.add(quiz)
    db.flush()

    for q in validated:
        db.add(
            Question(
                quiz_id=quiz.id,
                subtopic_name=q["subtopic"],
                question_text=q["question"],
                question_type=q["question_type"],
                difficulty=q["difficulty"],
                options_json=json.dumps(q["options"]) if q["options"] is not None else None,
                correct_answer=q["correct_answer"],
                explanation=q["explanation"],
                source_filename=q["source_filename"],
                source_page=q["source_page"],
                source_section=q["source_section"],
                source_chunk_id=q["source_chunk_id"],
            )
        )

    db.add(
        ActivityLog(
            user_id=user_id,
            action_type="quiz_generated",
            description=f"Generated {len(validated)}-question diagnostic quiz for {topic.topic_name}.",
        )
    )
    db.commit()
    db.refresh(quiz)
    _ = quiz.questions
    return quiz
