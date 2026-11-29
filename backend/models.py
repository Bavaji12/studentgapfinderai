"""Relational SQLAlchemy ORM models for GapFinder AI."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from backend.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    exam_name = Column(String(200), nullable=True)
    exam_date = Column(String(40), nullable=True)
    preferred_daily_hours = Column(Float, default=2.0, nullable=False)
    preferred_session_minutes = Column(Integer, default=45, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    documents = relationship("Document", back_populates="user", cascade="all, delete-orphan")
    topics = relationship("Topic", back_populates="user", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="user", cascade="all, delete-orphan")
    quiz_attempts = relationship("QuizAttempt", back_populates="user", cascade="all, delete-orphan")
    gap_reports = relationship("GapReport", back_populates="user", cascade="all, delete-orphan")
    revision_plans = relationship("RevisionPlan", back_populates="user", cascade="all, delete-orphan")
    tutor_messages = relationship("TutorMessage", back_populates="user", cascade="all, delete-orphan")
    activity_logs = relationship("ActivityLog", back_populates="user", cascade="all, delete-orphan")
    past_paper_questions = relationship(
        "PastPaperQuestion", back_populates="user", cascade="all, delete-orphan"
    )


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    filename = Column(String(255), nullable=False)
    document_type = Column(String(50), nullable=False)  # syllabus | study_material | past_paper
    file_path = Column(String(500), nullable=False)
    file_hash = Column(String(64), index=True, nullable=False)
    file_size_bytes = Column(Integer, default=0, nullable=False)
    total_pages = Column(Integer, default=0, nullable=False)
    total_chunks = Column(Integer, default=0, nullable=False)
    processing_status = Column(String(50), default="pending", nullable=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="documents")


class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    parent_topic_id = Column(
        Integer, ForeignKey("topics.id", ondelete="CASCADE"), index=True, nullable=True
    )
    topic_name = Column(String(255), index=True, nullable=False)
    description = Column(Text, default="", nullable=False)
    syllabus_weightage = Column(Float, default=1.0, nullable=False)
    past_paper_frequency = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="topics")
    subtopics = relationship(
        "Topic",
        back_populates="parent_topic",
        cascade="all, delete-orphan",
        single_parent=True,
    )
    parent_topic = relationship("Topic", remote_side=[id], back_populates="subtopics")
    quizzes = relationship("Quiz", back_populates="topic")
    gap_reports = relationship("GapReport", back_populates="topic", cascade="all, delete-orphan")
    past_paper_questions = relationship("PastPaperQuestion", back_populates="topic")


class PastPaperQuestion(Base):
    __tablename__ = "past_paper_questions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    document_id = Column(
        Integer, ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=True
    )
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), index=True, nullable=True)
    question_text = Column(Text, nullable=False)
    source_filename = Column(String(255), nullable=False)
    source_page = Column(Integer, nullable=True)
    confidence = Column(Float, default=0.0, nullable=False)
    mapping_status = Column(String(40), default="unmapped", nullable=False)  # mapped | needs_review | unmapped
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="past_paper_questions")
    topic = relationship("Topic", back_populates="past_paper_questions")


class Quiz(Base):
    __tablename__ = "quizzes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), index=True, nullable=True)
    title = Column(String(255), nullable=False)
    difficulty = Column(String(30), default="medium", nullable=False)
    total_questions = Column(Integer, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="quizzes")
    topic = relationship("Topic", back_populates="quizzes")
    questions = relationship("Question", back_populates="quiz", cascade="all, delete-orphan")
    attempts = relationship("QuizAttempt", back_populates="quiz", cascade="all, delete-orphan")


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), index=True, nullable=False)
    subtopic_name = Column(String(255), nullable=True)
    question_text = Column(Text, nullable=False)
    question_type = Column(String(40), nullable=False)  # mcq | short_answer
    difficulty = Column(String(30), default="medium", nullable=False)
    options_json = Column(Text, nullable=True)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    source_filename = Column(String(255), nullable=False)
    source_page = Column(Integer, nullable=True)
    source_section = Column(String(255), nullable=True)
    source_chunk_id = Column(String(255), nullable=True)

    quiz = relationship("Quiz", back_populates="questions")
    student_answers = relationship(
        "StudentAnswer", back_populates="question", cascade="all, delete-orphan"
    )


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    quiz_id = Column(Integer, ForeignKey("quizzes.id", ondelete="CASCADE"), index=True, nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), index=True, nullable=True)
    score = Column(Float, nullable=False)
    total_questions = Column(Integer, nullable=False)
    accuracy = Column(Float, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="quiz_attempts")
    quiz = relationship("Quiz", back_populates="attempts")
    answers = relationship("StudentAnswer", back_populates="attempt", cascade="all, delete-orphan")


class StudentAnswer(Base):
    __tablename__ = "student_answers"

    id = Column(Integer, primary_key=True, index=True)
    attempt_id = Column(
        Integer, ForeignKey("quiz_attempts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    question_id = Column(
        Integer, ForeignKey("questions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    student_answer = Column(Text, nullable=False)
    is_correct = Column(Boolean, nullable=False)
    score = Column(Float, default=0.0, nullable=False)
    feedback = Column(Text, nullable=False)
    missing_concepts_json = Column(Text, nullable=True)

    attempt = relationship("QuizAttempt", back_populates="answers")
    question = relationship("Question", back_populates="student_answers")


class GapReport(Base):
    __tablename__ = "gap_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), index=True, nullable=False)
    accuracy = Column(Float, nullable=True)
    status = Column(String(50), nullable=False)  # weak | medium | strong | not_assessed_high_priority | not_assessed
    attempted_questions = Column(Integer, default=0, nullable=False)
    correct_answers = Column(Integer, default=0, nullable=False)
    incorrect_answers = Column(Integer, default=0, nullable=False)
    exam_frequency = Column(Integer, default=0, nullable=False)
    priority_score = Column(Float, default=0.0, nullable=False)
    diagnostic_reason = Column(Text, nullable=False)
    confidence = Column(String(40), nullable=False)  # low | medium | high | unassessed
    subtopic_breakdown_json = Column(Text, nullable=True)
    recommended_action = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="gap_reports")
    topic = relationship("Topic", back_populates="gap_reports")


class RevisionPlan(Base):
    __tablename__ = "revision_plans"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    available_days = Column(Integer, nullable=False)
    hours_per_day = Column(Float, nullable=False)
    session_duration_minutes = Column(Integer, default=45, nullable=False)
    exam_date = Column(String(40), nullable=True)
    plan_json = Column(Text, nullable=False)
    version = Column(Integer, default=1, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    trigger_reason = Column(String(120), default="manual", nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="revision_plans")


class TutorMessage(Base):
    __tablename__ = "tutor_messages"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), index=True, nullable=True)
    topic_name = Column(String(255), nullable=True)
    role = Column(String(20), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    citations_json = Column(Text, nullable=True)
    insufficient_coverage = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="tutor_messages")


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    action_type = Column(String(60), nullable=False)
    description = Column(Text, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    user = relationship("User", back_populates="activity_logs")
