"""Diagnostic quiz generation, retrieval, submission, and results routes."""

import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.dependencies import get_current_user, get_db
from backend.models import ActivityLog, Question, Quiz, QuizAttempt, StudentAnswer, Topic, User
from backend.schemas import (
    CitationOut,
    EvaluatedAnswerOut,
    QuestionOut,
    QuizGenerateRequest,
    QuizOut,
    QuizResultOut,
    QuizSubmitRequest,
    QuizSummaryOut,
)
from backend.services.answer_evaluator import evaluate_grounded_answer
from backend.services.gap_analyzer import recalculate_user_gaps
from backend.services.question_generator import QuizGenerationError, generate_grounded_quiz
from backend.services.rag_engine import AIConfigurationError, AIGenerationError
from backend.services.revision_planner import adapt_revision_plan_after_quiz


router = APIRouter(prefix="/api/quizzes", tags=["Quizzes"])


def _serialize_quiz(quiz: Quiz, db: Session) -> QuizOut:
    topic = db.query(Topic).filter(Topic.id == quiz.topic_id).first() if quiz.topic_id else None
    questions_out = [
        QuestionOut(
            id=q.id,
            subtopic_name=q.subtopic_name,
            question_text=q.question_text,
            question_type=q.question_type,
            difficulty=q.difficulty,
            options=json.loads(q.options_json) if q.options_json else None,
            source_filename=q.source_filename,
            source_page=q.source_page,
            source_section=q.source_section,
            source_chunk_id=q.source_chunk_id,
        )
        for q in quiz.questions
    ]
    return QuizOut(
        id=quiz.id,
        topic_id=quiz.topic_id,
        topic_name=topic.topic_name if topic else None,
        title=quiz.title,
        difficulty=quiz.difficulty,
        total_questions=quiz.total_questions,
        is_demo=quiz.is_demo,
        created_at=quiz.created_at,
        questions=questions_out,
    )


def _serialize_attempt_result(attempt: QuizAttempt, db: Session) -> QuizResultOut:
    topic = db.query(Topic).filter(Topic.id == attempt.topic_id).first() if attempt.topic_id else None
    rows = (
        db.query(StudentAnswer, Question)
        .join(Question, Question.id == StudentAnswer.question_id)
        .filter(StudentAnswer.attempt_id == attempt.id)
        .order_by(Question.id.asc())
        .all()
    )
    answers_out: List[EvaluatedAnswerOut] = []
    for ans, q in rows:
        missing = json.loads(ans.missing_concepts_json) if ans.missing_concepts_json else []
        answers_out.append(
            EvaluatedAnswerOut(
                question_id=q.id,
                question_text=q.question_text,
                question_type=q.question_type,
                subtopic_name=q.subtopic_name,
                student_answer=ans.student_answer,
                correct_answer=q.correct_answer,
                is_correct=ans.is_correct,
                score=ans.score,
                max_score=1.0,
                feedback=ans.feedback,
                missing_concepts=missing,
                explanation=q.explanation,
                citation=CitationOut(
                    filename=q.source_filename,
                    page_number=q.source_page,
                    section_heading=q.source_section,
                    chunk_id=q.source_chunk_id,
                ),
            )
        )

    return QuizResultOut(
        attempt_id=attempt.id,
        quiz_id=attempt.quiz_id,
        topic_id=attempt.topic_id,
        topic_name=topic.topic_name if topic else None,
        score=attempt.score,
        total_questions=attempt.total_questions,
        accuracy=attempt.accuracy,
        is_demo=attempt.is_demo,
        created_at=attempt.created_at,
        answers=answers_out,
    )


@router.post("/generate", response_model=QuizOut, status_code=status.HTTP_201_CREATED)
def generate_quiz(
    payload: QuizGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a grounded diagnostic quiz for a specific topic from uploaded study materials."""
    try:
        quiz = generate_grounded_quiz(
            db=db,
            user_id=current_user.id,
            topic_id=payload.topic_id,
            difficulty=payload.difficulty,
            num_questions=payload.num_questions,
        )
        return _serialize_quiz(quiz, db)
    except QuizGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except AIConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except AIGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get("", response_model=List[QuizSummaryOut])
def list_quizzes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all diagnostic quizzes for the authenticated student."""
    quizzes = (
        db.query(Quiz)
        .filter(Quiz.user_id == current_user.id)
        .order_by(Quiz.created_at.desc(), Quiz.id.desc())
        .all()
    )
    topic_lookup = {
        t.id: t.topic_name
        for t in db.query(Topic).filter(Topic.user_id == current_user.id).all()
    }
    summaries: List[QuizSummaryOut] = []
    for q in quizzes:
        attempts = (
            db.query(QuizAttempt)
            .filter(QuizAttempt.quiz_id == q.id, QuizAttempt.user_id == current_user.id)
            .order_by(QuizAttempt.created_at.desc())
            .all()
        )
        summaries.append(
            QuizSummaryOut(
                id=q.id,
                topic_id=q.topic_id,
                topic_name=topic_lookup.get(q.topic_id) if q.topic_id else None,
                title=q.title,
                difficulty=q.difficulty,
                total_questions=q.total_questions,
                is_demo=q.is_demo,
                created_at=q.created_at,
                latest_accuracy=attempts[0].accuracy if attempts else None,
                attempt_count=len(attempts),
            )
        )
    return summaries


@router.get("/{quiz_id}", response_model=QuizOut)
def get_quiz(
    quiz_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get quiz questions without revealing correct answers before submission."""
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id, Quiz.user_id == current_user.id).first()
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")
    _ = quiz.questions
    return _serialize_quiz(quiz, db)


@router.post("/{quiz_id}/submit", response_model=QuizResultOut)
def submit_quiz(
    quiz_id: int,
    payload: QuizSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Evaluate submitted answers, store attempt, recalculate knowledge gaps, and adapt revision plan."""
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id, Quiz.user_id == current_user.id).first()
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")

    questions = db.query(Question).filter(Question.quiz_id == quiz.id).order_by(Question.id.asc()).all()
    if not questions:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quiz has no questions.")

    answer_map = {a.question_id: a.student_answer for a in payload.answers}

    try:
        evaluated_rows = []
        total_score = 0.0
        for q in questions:
            student_ans = answer_map.get(q.id, "")
            eval_res = evaluate_grounded_answer(
                user_id=current_user.id,
                question=q,
                student_answer=student_ans,
            )
            total_score += float(eval_res["score"])
            evaluated_rows.append((q, student_ans, eval_res))
    except AIConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except AIGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    total_questions = len(questions)
    accuracy = round(total_score / total_questions, 4) if total_questions > 0 else 0.0

    attempt = QuizAttempt(
        user_id=current_user.id,
        quiz_id=quiz.id,
        topic_id=quiz.topic_id,
        score=round(total_score, 2),
        total_questions=total_questions,
        accuracy=accuracy,
        is_demo=False,
    )
    db.add(attempt)
    db.flush()

    for q, student_ans, eval_res in evaluated_rows:
        db.add(
            StudentAnswer(
                attempt_id=attempt.id,
                question_id=q.id,
                student_answer=student_ans,
                is_correct=bool(eval_res["is_correct"]),
                score=float(eval_res["score"]),
                feedback=eval_res["feedback"],
                missing_concepts_json=json.dumps(eval_res.get("missing_concepts", [])),
            )
        )

    topic = db.query(Topic).filter(Topic.id == quiz.topic_id).first() if quiz.topic_id else None
    pct = round(accuracy * 100)
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action_type="quiz_completed",
            description=f"Completed {quiz.title} with {pct}% accuracy ({round(total_score, 1)}/{total_questions}).",
        )
    )
    db.commit()
    db.refresh(attempt)

    # Recalculate gaps & automatically adapt active revision schedule
    recalculate_user_gaps(db, current_user.id)
    adapt_revision_plan_after_quiz(db, current_user.id)

    return _serialize_attempt_result(attempt, db)


@router.get("/{quiz_id}/results", response_model=QuizResultOut)
def get_quiz_results(
    quiz_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch the latest evaluated attempt results for a quiz."""
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id, Quiz.user_id == current_user.id).first()
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz not found.")

    attempt = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.quiz_id == quiz.id, QuizAttempt.user_id == current_user.id)
        .order_by(QuizAttempt.created_at.desc(), QuizAttempt.id.desc())
        .first()
    )
    if attempt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No completed attempts found for this quiz yet.",
        )

    return _serialize_attempt_result(attempt, db)
