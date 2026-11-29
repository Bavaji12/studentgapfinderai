"""Grounded MCQ and Short-Answer evaluator service."""

from typing import Any, Dict, List

from backend.models import Question
from backend.services.rag_engine import (
    STRICT_RAG_SYSTEM_INSTRUCTION,
    call_gemini_json,
    format_context_block,
    retrieve_topic_context,
)
from backend.utils.citation_utils import format_citation_string


def evaluate_mcq_answer(question: Question, student_answer: str) -> Dict[str, Any]:
    """Deterministically evaluate a multiple-choice answer against the validated correct option."""
    cleaned_student = (student_answer or "").strip()
    cleaned_correct = (question.correct_answer or "").strip()
    is_correct = cleaned_student.lower() == cleaned_correct.lower() and bool(cleaned_student)
    citation = format_citation_string(question.source_filename, question.source_page)

    if not cleaned_student:
        feedback = f"No answer was submitted. The correct answer is '{cleaned_correct}'."
        missing = [question.subtopic_name or "Core concept"]
    elif is_correct:
        feedback = f"Correct! {question.explanation}"
        missing = []
    else:
        feedback = (
            f"Incorrect. You selected '{cleaned_student}', whereas the grounded answer is '{cleaned_correct}'. "
            f"{question.explanation}"
        )
        missing = [question.subtopic_name or "Core concept"]

    return {
        "is_correct": is_correct,
        "score": 1.0 if is_correct else 0.0,
        "max_score": 1.0,
        "feedback": feedback,
        "missing_concepts": missing,
        "correct_explanation": question.explanation,
        "citation": citation,
    }


def evaluate_short_answer(
    user_id: int,
    question: Question,
    student_answer: str,
    retrieved_chunks: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    """Evaluate a short-answer response semantically using Gemini grounded in retrieved study material."""
    cleaned_student = (student_answer or "").strip()
    citation = format_citation_string(question.source_filename, question.source_page)

    if not cleaned_student:
        return {
            "is_correct": False,
            "score": 0.0,
            "max_score": 1.0,
            "feedback": "No answer was provided for this short-answer question.",
            "missing_concepts": [question.subtopic_name or "Required explanation"],
            "correct_explanation": question.explanation,
            "citation": citation,
        }

    # STAGE A: Ensure grounded source chunks exist
    chunks = retrieved_chunks
    if not chunks:
        retrieval = retrieve_topic_context(
            user_id=user_id,
            topic_name=question.subtopic_name or question.question_text,
            top_k=3,
            document_type="study_material",
            query=f"{question.question_text} {question.correct_answer}",
        )
        chunks = retrieval["chunks"]

    context_block = (
        format_context_block(chunks)
        if chunks
        else (
            f"<source_context filename=\"{question.source_filename}\" page_number=\"{question.source_page}\">\n"
            f"Expected Reference Answer: {question.correct_answer}\n"
            f"Explanation: {question.explanation}\n"
            f"</source_context>"
        )
    )

    # STAGE B: Grounded semantic grading
    prompt = f"""Evaluate the student's short answer strictly against the supplied study material context and reference answer.

Question: {question.question_text}
Reference Answer (from notes): {question.correct_answer}
Reference Explanation: {question.explanation}
Student Answer: {cleaned_student}

Source Material Context:
{context_block}

Return strictly valid JSON:
{{
  "is_correct": false,
  "score": 0.5,
  "max_score": 1.0,
  "feedback": "Clear, constructive feedback citing what was accurate and what was missed.",
  "missing_concepts": ["Concept 1"],
  "correct_explanation": "Concise explanation grounded in the source material.",
  "citation": "{citation}"
}}

Grading Rules:
- Award 1.0 (is_correct: true) when all key required concepts from the source context are accurately conveyed, even in different wording.
- Award 0.5 (is_correct: false) for partial understanding that captures the main idea but misses important conditions/details.
- Award 0.0 (is_correct: false) when incorrect, irrelevant, or unsupported.
- Do not award credit for claims contradicted by or absent from the source material."""

    result = call_gemini_json(prompt, system_instruction=STRICT_RAG_SYSTEM_INSTRUCTION, temperature=0.1)
    try:
        score = float(result.get("score", 0.0))
    except (TypeError, ValueError):
        score = 0.0
    score = max(0.0, min(1.0, round(score, 2)))
    is_correct = bool(result.get("is_correct")) or score >= 0.85

    missing = result.get("missing_concepts")
    if not isinstance(missing, list):
        missing = []

    return {
        "is_correct": is_correct,
        "score": score,
        "max_score": 1.0,
        "feedback": str(result.get("feedback") or question.explanation),
        "missing_concepts": [str(m) for m in missing if str(m).strip()],
        "correct_explanation": str(result.get("correct_explanation") or question.explanation),
        "citation": citation,
    }


def evaluate_grounded_answer(
    user_id: int,
    question: Question,
    student_answer: str,
) -> Dict[str, Any]:
    """Dispatch evaluation to deterministic MCQ grader or grounded semantic short-answer grader."""
    if question.question_type == "mcq":
        return evaluate_mcq_answer(question, student_answer)
    return evaluate_short_answer(user_id=user_id, question=question, student_answer=student_answer)
