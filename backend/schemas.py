"""Pydantic request and response schemas for GapFinder AI API."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


# ---------- AUTH & USER ----------
class UserRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserProfileUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    exam_name: Optional[str] = Field(None, max_length=200)
    exam_date: Optional[str] = Field(None, max_length=40)
    preferred_daily_hours: Optional[float] = Field(None, ge=0.5, le=16.0)
    preferred_session_minutes: Optional[int] = Field(None, ge=15, le=180)


class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    exam_name: Optional[str] = None
    exam_date: Optional[str] = None
    preferred_daily_hours: float
    preferred_session_minutes: int
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- DOCUMENTS ----------
class DocumentOut(BaseModel):
    id: int
    user_id: int
    filename: str
    document_type: str
    file_size_bytes: int
    total_pages: int
    total_chunks: int
    processing_status: str
    error_message: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------- TOPICS & PAST PAPERS ----------
class TopicOut(BaseModel):
    id: int
    user_id: int
    parent_topic_id: Optional[int] = None
    topic_name: str
    description: str
    syllabus_weightage: float
    past_paper_frequency: int
    created_at: datetime
    subtopics: List["TopicOut"] = []

    model_config = {"from_attributes": True}


class PastPaperQuestionOut(BaseModel):
    id: int
    topic_id: Optional[int] = None
    topic_name: Optional[str] = None
    question_text: str
    source_filename: str
    source_page: Optional[int] = None
    confidence: float
    mapping_status: str

    model_config = {"from_attributes": True}


class TopicManualMapRequest(BaseModel):
    past_paper_question_id: int
    topic_id: int


class TopicGenerateRequest(BaseModel):
    document_ids: Optional[List[int]] = None


# ---------- CITATIONS & RAG ----------
class CitationOut(BaseModel):
    filename: str
    page_number: Optional[int] = None
    section_heading: Optional[str] = None
    chunk_id: Optional[str] = None


class RagRetrieveRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    topic_name: Optional[str] = None
    top_k: int = Field(default=4, ge=1, le=10)
    document_type: Optional[str] = "study_material"


class RetrievedChunkOut(BaseModel):
    chunk_id: str
    text: str
    filename: str
    doc_type: str
    page_number: Optional[int] = None
    section_heading: Optional[str] = None
    distance: Optional[float] = None
    similarity: Optional[float] = None


class RagRetrieveResponse(BaseModel):
    query: str
    sufficient_evidence: bool
    chunks: List[RetrievedChunkOut]
    embedding_mode: str


# ---------- QUIZZES ----------
class QuizGenerateRequest(BaseModel):
    topic_id: int
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    num_questions: int = Field(default=3, ge=1, le=10)


class QuestionOut(BaseModel):
    id: int
    subtopic_name: Optional[str] = None
    question_text: str
    question_type: str
    difficulty: str
    options: Optional[List[str]] = None
    source_filename: str
    source_page: Optional[int] = None
    source_section: Optional[str] = None
    source_chunk_id: Optional[str] = None


class QuizOut(BaseModel):
    id: int
    topic_id: Optional[int] = None
    topic_name: Optional[str] = None
    title: str
    difficulty: str
    total_questions: int
    is_demo: bool
    created_at: datetime
    questions: List[QuestionOut] = []


class QuizSummaryOut(BaseModel):
    id: int
    topic_id: Optional[int] = None
    topic_name: Optional[str] = None
    title: str
    difficulty: str
    total_questions: int
    is_demo: bool
    created_at: datetime
    latest_accuracy: Optional[float] = None
    attempt_count: int = 0


class AnswerSubmitItem(BaseModel):
    question_id: int
    student_answer: str = ""


class QuizSubmitRequest(BaseModel):
    answers: List[AnswerSubmitItem]


class EvaluatedAnswerOut(BaseModel):
    question_id: int
    question_text: str
    question_type: str
    subtopic_name: Optional[str] = None
    student_answer: str
    correct_answer: str
    is_correct: bool
    score: float
    max_score: float = 1.0
    feedback: str
    missing_concepts: List[str] = []
    explanation: str
    citation: CitationOut


class QuizResultOut(BaseModel):
    attempt_id: int
    quiz_id: int
    topic_id: Optional[int] = None
    topic_name: Optional[str] = None
    score: float
    total_questions: int
    accuracy: float
    is_demo: bool
    created_at: datetime
    answers: List[EvaluatedAnswerOut]


# ---------- GAP DIAGNOSIS ----------
class SubtopicBreakdownItem(BaseModel):
    subtopic: str
    attempted: int
    correct: int
    accuracy: float
    status: str


class GapReportOut(BaseModel):
    id: int
    topic_id: int
    topic_name: str
    accuracy: Optional[float] = None
    status: str
    attempted_questions: int
    correct_answers: int
    incorrect_answers: int
    exam_frequency: int
    priority_score: float
    diagnostic_reason: str
    confidence: str
    subtopic_breakdown: List[SubtopicBreakdownItem] = []
    recommended_action: Optional[str] = None
    is_demo: bool
    updated_at: datetime


# ---------- REVISION PLANNER ----------
class RevisionGenerateRequest(BaseModel):
    available_days: int = Field(..., ge=1, le=90)
    hours_per_day: float = Field(..., ge=0.5, le=16.0)
    session_duration_minutes: int = Field(default=45, ge=15, le=180)
    exam_date: Optional[str] = None


class RevisionTaskToggleRequest(BaseModel):
    day_index: int
    task_index: int
    completed: bool


class RevisionPlanOut(BaseModel):
    id: int
    available_days: int
    hours_per_day: float
    session_duration_minutes: int
    exam_date: Optional[str] = None
    version: int
    is_active: bool
    trigger_reason: str
    plan: Dict[str, Any]
    updated_at: datetime


# ---------- AI TUTOR ----------
class TutorChatRequest(BaseModel):
    topic_id: Optional[int] = None
    question: str = Field(..., min_length=2, max_length=1500)


class TutorMessageOut(BaseModel):
    id: int
    topic_id: Optional[int] = None
    topic_name: Optional[str] = None
    role: str
    content: str
    citations: List[CitationOut] = []
    insufficient_coverage: bool = False
    created_at: datetime


# ---------- DASHBOARD ----------
class DashboardOverviewOut(BaseModel):
    total_documents: int
    total_topics: int
    quizzes_completed: int
    average_accuracy: Optional[float] = None
    weak_topics: int
    medium_topics: int
    strong_topics: int
    not_assessed_topics: int
    study_streak_days: int
    has_demo_data: bool
    upcoming_tasks: List[Dict[str, Any]]
    weak_recommendations: List[Dict[str, Any]]
    recent_activity: List[Dict[str, Any]]


TopicOut.model_rebuild()
