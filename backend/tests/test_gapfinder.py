"""Comprehensive automated test suite for GapFinder AI backend."""

import io
import json
from pathlib import Path
from unittest.mock import patch

import fitz
import pytest
from fastapi.testclient import TestClient

from backend.auth import hash_password, verify_password
from backend.config import get_settings
from backend.database import SessionLocal, init_db
from backend.main import app
from backend.models import Document, GapReport, Quiz, RevisionPlan, Topic, User
from backend.services.chunking import chunk_extracted_pages, split_text_with_overlap
from backend.services.gap_analyzer import recalculate_user_gaps
from backend.services.ingestion import ExtractedPage, extract_pdf_pages
from backend.services.revision_planner import generate_revision_plan
from backend.services.vector_store import (
    add_document_chunks,
    delete_document_chunks,
    retrieve_relevant_chunks,
)
from backend.utils.scoring import calculate_priority_score, classify_accuracy


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    """Create a FastAPI TestClient backed by an isolated temporary database and storage."""
    tmp_root = tmp_path_factory.mktemp("gapfinder_test")
    db_file = tmp_root / "test.db"
    chroma_dir = tmp_root / "chroma"
    uploads_dir = tmp_root / "uploads"

    settings = get_settings()
    settings.database_url = f"sqlite:///{db_file.as_posix()}"
    settings.chroma_db_path = str(chroma_dir)
    settings.uploads_dir = str(uploads_dir)
    settings.allow_local_embedding_fallback = True
    settings.gemini_api_key = ""

    # Rebind engine to isolated test DB
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    import backend.database as db_mod
    import backend.dependencies as dep_mod

    test_engine = create_engine(settings.database_url, connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(test_engine, "connect")
    def _fk(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, future=True)
    db_mod.engine = test_engine
    db_mod.SessionLocal = TestSession
    dep_mod.SessionLocal = TestSession

    import backend.models  # noqa: F401
    db_mod.Base.metadata.create_all(bind=test_engine)

    with TestClient(app) as test_client:
        yield test_client


def _make_pdf_bytes(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(40, 40, 550, 780), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _register_and_login(client: TestClient, email: str, password: str = "secret123", name: str = "Test Student") -> dict:
    res = client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_password_hashing_and_auth_flow(client: TestClient):
    hashed = hash_password("mySecurePass99")
    assert hashed != "mySecurePass99"
    assert verify_password("mySecurePass99", hashed) is True
    assert verify_password("wrongPass", hashed) is False

    headers = _register_and_login(client, "alice@test.edu", "pass1234", "Alice")
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "alice@test.edu"

    login = client.post("/api/auth/login", json={"email": "alice@test.edu", "password": "pass1234"})
    assert login.status_code == 200
    assert "access_token" in login.json()

    bad_login = client.post("/api/auth/login", json={"email": "alice@test.edu", "password": "wrong"})
    assert bad_login.status_code == 401


def test_pdf_extraction_chunking_and_metadata(tmp_path: Path):
    pdf_path = tmp_path / "notes.pdf"
    long_body = ("Second Normal Form (2NF) eliminates partial dependencies on composite primary keys. " * 22).strip()
    pdf_path.write_bytes(_make_pdf_bytes(["UNIT 1: Normalization\n" + long_body, "UNIT 2: Transactions\nACID guarantees atomicity."]))

    pages, total = extract_pdf_pages(pdf_path)
    assert total == 2
    assert len(pages) == 2
    assert pages[0].page_number == 1
    assert pages[1].page_number == 2

    segments = split_text_with_overlap(long_body, chunk_size=600, overlap=100)
    assert len(segments) >= 2
    assert all(len(s) <= 620 for s in segments)

    chunks = chunk_extracted_pages(pages, user_id=77, document_id=10, filename="notes.pdf", doc_type="study_material")
    assert len(chunks) >= 3
    first_meta = chunks[0].metadata
    assert first_meta["user_id"] == "77"
    assert first_meta["filename"] == "notes.pdf"
    assert first_meta["doc_type"] == "study_material"
    assert first_meta["page_number"] == 1
    assert first_meta["chunk_id"]


def test_user_data_isolation_and_document_lifecycle(client: TestClient):
    headers_u1 = _register_and_login(client, "user1@test.edu", "pass1234", "User One")
    headers_u2 = _register_and_login(client, "user2@test.edu", "pass1234", "User Two")

    # Reject invalid extension
    bad = client.post(
        "/api/documents/upload",
        headers=headers_u1,
        data={"document_type": "study_material"},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad.status_code == 400

    # Upload syllabus & study material for User 1
    syllabus_pdf = _make_pdf_bytes(["Syllabus:\n1. Database Normalization (1NF, 2NF, 3NF)\n2. CPU Scheduling"])
    up_syl = client.post(
        "/api/documents/upload",
        headers=headers_u1,
        data={"document_type": "syllabus"},
        files={"file": ("u1_syllabus.pdf", syllabus_pdf, "application/pdf")},
    )
    assert up_syl.status_code == 201
    assert up_syl.json()["processing_status"] == "completed"
    assert up_syl.json()["total_pages"] == 1

    notes_pdf = _make_pdf_bytes([
        "1.1 Normalization\nSecond Normal Form (2NF) removes partial dependency where a non-prime attribute depends on part of a composite key.",
        "2.1 CPU Scheduling\nRound Robin assigns a fixed time quantum q to each ready process in cyclic order.",
    ])
    up_notes = client.post(
        "/api/documents/upload",
        headers=headers_u1,
        data={"document_type": "study_material"},
        files={"file": ("u1_notes.pdf", notes_pdf, "application/pdf")},
    )
    assert up_notes.status_code == 201
    doc_id = up_notes.json()["id"]
    assert up_notes.json()["total_pages"] == 2
    assert up_notes.json()["total_chunks"] >= 2

    # User 2 cannot list or access User 1's documents or retrieve User 1's vectors
    u2_docs = client.get("/api/documents", headers=headers_u2)
    assert u2_docs.status_code == 200
    assert len(u2_docs.json()) == 0

    u2_get = client.get(f"/api/documents/{doc_id}", headers=headers_u2)
    assert u2_get.status_code == 404

    u2_rag = client.post(
        "/api/rag/retrieve",
        headers=headers_u2,
        json={"query": "partial dependency Second Normal Form", "top_k": 4},
    )
    assert u2_rag.status_code == 200
    assert u2_rag.json()["chunks"] == []
    assert u2_rag.json()["sufficient_evidence"] is False

    # User 1 retrieves their own chunks with exact citation metadata
    u1_rag = client.post(
        "/api/rag/retrieve",
        headers=headers_u1,
        json={"query": "partial dependency Second Normal Form", "top_k": 4},
    )
    assert u1_rag.status_code == 200
    assert u1_rag.json()["sufficient_evidence"] is True
    assert u1_rag.json()["chunks"][0]["filename"] == "u1_notes.pdf"
    assert u1_rag.json()["chunks"][0]["page_number"] in (1, 2)


def test_end_to_end_topics_quiz_evaluation_gap_revision_and_tutor(client: TestClient):
    headers = _register_and_login(client, "flow@test.edu", "pass1234", "Flow Student")

    # Upload syllabus, study material, and past paper
    syl_pdf = _make_pdf_bytes(["1. Database Normalization: 1NF, 2NF, 3NF\n2. CPU Scheduling: FCFS, Round Robin"])
    notes_pdf = _make_pdf_bytes([
        "Normalization\nSecond Normal Form (2NF) eliminates partial dependency on composite primary keys. Third Normal Form (3NF) removes transitive dependency.",
        "CPU Scheduling\nRound Robin uses a fixed time quantum q for preemptive time-sharing scheduling.",
    ])
    paper_pdf = _make_pdf_bytes(["Q1. Explain why 2NF eliminates partial dependency.\nQ2. Explain Round Robin time quantum q."])

    assert client.post("/api/documents/upload", headers=headers, data={"document_type": "syllabus"}, files={"file": ("syl.pdf", syl_pdf, "application/pdf")}).status_code == 201
    notes_res = client.post("/api/documents/upload", headers=headers, data={"document_type": "study_material"}, files={"file": ("notes.pdf", notes_pdf, "application/pdf")})
    assert notes_res.status_code == 201
    notes_doc_id = notes_res.json()["id"]
    assert client.post("/api/documents/upload", headers=headers, data={"document_type": "past_paper"}, files={"file": ("paper.pdf", paper_pdf, "application/pdf")}).status_code == 201

    # Mock Gemini JSON for topic extraction
    mock_topics = {
        "topics": [
            {
                "name": "Database Normalization",
                "description": "1NF, 2NF, and 3NF",
                "weightage": 1.5,
                "subtopics": [{"name": "Second Normal Form (2NF)"}, {"name": "Third Normal Form (3NF)"}],
            },
            {
                "name": "CPU Scheduling",
                "description": "FCFS and Round Robin",
                "weightage": 1.0,
                "subtopics": [{"name": "Round Robin"}],
            },
        ]
    }
    with patch("backend.services.topic_mapper.call_gemini_json", return_value=mock_topics):
        t_res = client.post("/api/topics/generate", headers=headers, json={})
        assert t_res.status_code == 200
        topics = t_res.json()
        assert len(topics) == 2

    norm_topic = next(t for t in topics if t["topic_name"] == "Database Normalization")
    cpu_topic = next(t for t in topics if t["topic_name"] == "CPU Scheduling")

    # Mock Gemini JSON for past-paper mapping
    mock_map = {
        "questions": [
            {
                "question_text": "Explain why 2NF eliminates partial dependency.",
                "matched_topic_id": norm_topic["id"],
                "confidence": 0.92,
                "source_filename": "paper.pdf",
                "source_page": 1,
            },
            {
                "question_text": "Explain Round Robin time quantum q.",
                "matched_topic_id": cpu_topic["id"],
                "confidence": 0.88,
                "source_filename": "paper.pdf",
                "source_page": 1,
            },
        ]
    }
    with patch("backend.services.topic_mapper.call_gemini_json", return_value=mock_map):
        m_res = client.post("/api/topics/map-past-papers", headers=headers)
        assert m_res.status_code == 200
        assert m_res.json()["mapped_count"] == 2

    # Retrieve real chunk_id for citation integrity
    rag_res = client.post("/api/rag/retrieve", headers=headers, json={"query": "Second Normal Form partial dependency", "top_k": 3})
    chunk_id = rag_res.json()["chunks"][0]["chunk_id"]
    chunk_file = rag_res.json()["chunks"][0]["filename"]
    chunk_page = rag_res.json()["chunks"][0]["page_number"]

    # Mock Gemini JSON for grounded quiz generation
    mock_quiz = {
        "questions": [
            {
                "question": "Which dependency is removed by Second Normal Form (2NF)?",
                "question_type": "mcq",
                "options": ["Partial dependency", "Transitive dependency", "Multivalued dependency", "None"],
                "correct_answer": "Partial dependency",
                "explanation": "2NF eliminates partial dependency on composite keys.",
                "difficulty": "medium",
                "topic": "Database Normalization",
                "subtopic": "Second Normal Form (2NF)",
                "citation": {"filename": chunk_file, "page_number": chunk_page, "section_heading": "Normalization"},
                "source_chunk_ids": [chunk_id],
            },
            {
                "question": "What does Third Normal Form (3NF) eliminate?",
                "question_type": "short_answer",
                "options": None,
                "correct_answer": "Transitive dependency",
                "explanation": "3NF removes transitive dependencies of non-prime attributes.",
                "difficulty": "medium",
                "topic": "Database Normalization",
                "subtopic": "Third Normal Form (3NF)",
                "citation": {"filename": chunk_file, "page_number": chunk_page, "section_heading": "Normalization"},
                "source_chunk_ids": [chunk_id],
            },
        ]
    }
    with patch("backend.services.question_generator.call_gemini_json", return_value=mock_quiz):
        q_res = client.post("/api/quizzes/generate", headers=headers, json={"topic_id": norm_topic["id"], "difficulty": "medium", "num_questions": 2})
        assert q_res.status_code == 201
        quiz_data = q_res.json()
        assert len(quiz_data["questions"]) == 2
        assert quiz_data["questions"][0]["source_filename"] == "notes.pdf"

    # Generate initial revision plan before quiz submission
    rev_res = client.post(
        "/api/revision/generate",
        headers=headers,
        json={"available_days": 3, "hours_per_day": 2.0, "session_duration_minutes": 45},
    )
    assert rev_res.status_code == 201
    plan_v1 = rev_res.json()
    assert plan_v1["version"] == 1
    for day in plan_v1["plan"]["days"]:
        assert day["total_minutes"] <= 120

    # Submit quiz with 0/2 (1 wrong MCQ + 1 wrong short answer) to trigger WEAK gap & adaptive revision v2
    q_mcq = quiz_data["questions"][0]
    q_short = quiz_data["questions"][1]
    mock_short_eval = {
        "is_correct": False,
        "score": 0.0,
        "max_score": 1.0,
        "feedback": "Missed transitive dependency.",
        "missing_concepts": ["Transitive dependency"],
        "correct_explanation": "3NF removes transitive dependency.",
        "citation": "notes.pdf, Page 1",
    }
    with patch("backend.services.answer_evaluator.call_gemini_json", return_value=mock_short_eval):
        sub_res = client.post(
            f"/api/quizzes/{quiz_data['id']}/submit",
            headers=headers,
            json={
                "answers": [
                    {"question_id": q_mcq["id"], "student_answer": "Transitive dependency"},
                    {"question_id": q_short["id"], "student_answer": "Repeating groups"},
                ]
            },
        )
        assert sub_res.status_code == 200
        assert sub_res.json()["accuracy"] == 0.0

    # Verify Gap Report classifies Database Normalization as WEAK and CPU Scheduling as Not Assessed – High Priority
    diag_res = client.get("/api/diagnosis", headers=headers)
    assert diag_res.status_code == 200
    gaps = diag_res.json()
    norm_gap = next(g for g in gaps if g["topic_id"] == norm_topic["id"])
    cpu_gap = next(g for g in gaps if g["topic_id"] == cpu_topic["id"])
    assert norm_gap["status"] == "weak"
    assert norm_gap["incorrect_answers"] == 2
    assert cpu_gap["status"] == "not_assessed_high_priority"

    # Verify revision plan auto-adapted to v2 and preserved v1 in history
    hist_res = client.get("/api/revision/history", headers=headers)
    assert hist_res.status_code == 200
    assert len(hist_res.json()) == 2
    assert hist_res.json()[0]["version"] == 2
    assert hist_res.json()[0]["trigger_reason"] == "adaptive_retest_update"

    # Verify AI Tutor answers from notes with citations & refuses uncovered topics
    with patch("backend.services.tutor_service.call_gemini_text", return_value="2NF removes partial dependency [notes.pdf, Page 1]."):
        tut_ok = client.post("/api/tutor/chat", headers=headers, json={"topic_id": norm_topic["id"], "question": "Explain Second Normal Form"})
        assert tut_ok.status_code == 200
        assert tut_ok.json()["insufficient_coverage"] is False
        assert len(tut_ok.json()["citations"]) >= 1

    tut_missing = client.post("/api/tutor/chat", headers=headers, json={"question": "Explain Photosynthesis Calvin Cycle chloroplasts"})
    assert tut_missing.status_code == 200
    assert tut_missing.json()["insufficient_coverage"] is True
    assert "not sufficiently covered" in tut_missing.json()["content"].lower()

    # Verify Dashboard overview computes real stored metrics
    dash = client.get("/api/dashboard/overview", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["total_documents"] == 3
    assert dash.json()["quizzes_completed"] == 1
    assert dash.json()["weak_topics"] == 1

    # Verify deleting a document removes its ChromaDB chunks too
    del_res = client.delete(f"/api/documents/{notes_doc_id}", headers=headers)
    assert del_res.status_code == 200
    after_del = client.post("/api/rag/retrieve", headers=headers, json={"query": "Second Normal Form", "top_k": 3})
    assert after_del.json()["chunks"] == []


def test_scoring_classification_and_priority():
    assert classify_accuracy(0.45, 4, 2) == "weak"
    assert classify_accuracy(0.50, 4, 2) == "medium"
    assert classify_accuracy(0.79, 4, 2) == "medium"
    assert classify_accuracy(0.80, 4, 2) == "strong"
    assert classify_accuracy(None, 0, 3) == "not_assessed_high_priority"
    assert classify_accuracy(None, 0, 0) == "not_assessed"

    p_weak_high_freq = calculate_priority_score(0.2, 5, exam_frequency=4, max_exam_frequency=4)
    p_weak_low_freq = calculate_priority_score(0.2, 5, exam_frequency=0, max_exam_frequency=4)
    p_strong = calculate_priority_score(0.9, 5, exam_frequency=4, max_exam_frequency=4)
    assert p_weak_high_freq > p_weak_low_freq > p_strong


def test_sqlite_vector_store_fallback_isolation(tmp_path: Path):
    """Verify lightweight SQLite vector partition fallback (used in Vercel serverless) preserves isolation and retrieval."""
    import backend.services.vector_store as vs

    chunks_u1 = chunk_extracted_pages(
        [ExtractedPage(page_number=3, text="Second Normal Form eliminates partial dependency.", section_heading="2NF")],
        user_id=101,
        document_id=1,
        filename="dbms.pdf",
        doc_type="study_material",
    )
    with patch.object(vs, "HAS_CHROMADB", False):
        count, mode = vs.add_document_chunks(
            user_id=101,
            chunks=chunks_u1,
            persist_path=str(tmp_path),
            allow_fallback=True,
        )
        assert count == 1
        assert mode == "local_dev_fallback"

        res_u1, _ = vs.retrieve_relevant_chunks(
            user_id=101,
            query="partial dependency Second Normal Form",
            top_k=3,
            document_type="study_material",
            persist_path=str(tmp_path),
            allow_fallback=True,
        )
        assert len(res_u1) == 1
        assert res_u1[0]["filename"] == "dbms.pdf"
        assert res_u1[0]["page_number"] == 3

        # User 202 must never see User 101's vectors
        res_u2, _ = vs.retrieve_relevant_chunks(
            user_id=202,
            query="partial dependency Second Normal Form",
            top_k=3,
            document_type="study_material",
            persist_path=str(tmp_path),
            allow_fallback=True,
        )
        assert res_u2 == []

        deleted = vs.delete_document_chunks(user_id=101, document_id=1, persist_path=str(tmp_path))
        assert deleted == 1
