"""Demo data seeder creating student@demo.com and sample DBMS, OS, and CN study PDFs."""

import hashlib
import json
from pathlib import Path
from typing import List, Tuple

import fitz
from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.config import get_settings
from backend.database import SessionLocal, init_db
from backend.models import (
    ActivityLog,
    Document,
    PastPaperQuestion,
    Question,
    Quiz,
    QuizAttempt,
    StudentAnswer,
    Topic,
    User,
)
from backend.services.chunking import chunk_extracted_pages
from backend.services.gap_analyzer import recalculate_user_gaps
from backend.services.ingestion import extract_document
from backend.services.revision_planner import generate_revision_plan
from backend.services.vector_store import add_document_chunks
from backend.utils.file_validator import get_user_upload_dir


def _create_sample_pdf(dest_path: Path, pages: List[Tuple[str, str]]) -> bytes:
    """Create a clean, multi-page text-searchable PDF using PyMuPDF."""
    doc = fitz.open()
    for heading, body in pages:
        page = doc.new_page(width=595, height=842)
        content = f"{heading}\n\n{body}"
        rect = fitz.Rect(50, 50, 545, 792)
        page.insert_textbox(rect, content, fontsize=11, fontname="helv")
    pdf_bytes = doc.tobytes()
    doc.close()
    dest_path.write_bytes(pdf_bytes)
    return pdf_bytes


SAMPLE_FILES = [
    (
        "CS_Core_Syllabus.pdf",
        "syllabus",
        [
            (
                "UNIT 1: Database Management Systems (DBMS)",
                "Course Objectives: Understand relational database design, normalization, SQL querying, and transaction management.\n"
                "Topics Covered:\n"
                "1.1 Database Normalization: Functional dependencies, First Normal Form (1NF), Second Normal Form (2NF), "
                "Third Normal Form (3NF), Boyce-Codd Normal Form (BCNF), lossless-join decomposition.\n"
                "1.2 SQL Joins & Relational Algebra: Inner join, left/right outer join, full outer join, self join, relational selection and projection.\n"
                "1.3 Transaction Management & Concurrency: ACID properties (Atomicity, Consistency, Isolation, Durability), "
                "conflict serializability, two-phase locking (2PL), deadlock handling.",
            ),
            (
                "UNIT 2: Operating Systems (OS)",
                "Course Objectives: Master process scheduling, synchronization, deadlocks, and memory management.\n"
                "Topics Covered:\n"
                "2.1 CPU Scheduling: Preemptive vs non-preemptive scheduling, FCFS, Shortest Job First (SJF), Round Robin (RR), "
                "turnaround time, waiting time, and convoy effect.\n"
                "2.2 Virtual Memory & Paging: Page tables, Translation Lookaside Buffer (TLB), page faults, "
                "page replacement algorithms (FIFO, LRU, Optimal), thrashing.",
            ),
            (
                "UNIT 3: Computer Networks (CN)",
                "Course Objectives: Analyze layered network architectures, transport protocols, and routing.\n"
                "Topics Covered:\n"
                "3.1 TCP vs UDP & Transport Layer: Three-way handshake, flow control, congestion control, reliable delivery vs low-latency datagrams.\n"
                "3.2 Network Layer & Routing: IP addressing, subnetting, Distance Vector (Bellman-Ford), Link State (Dijkstra) routing.",
            ),
        ],
    ),
    (
        "DBMS_Study_Notes.pdf",
        "study_material",
        [
            (
                "1.1 Database Normalization",
                "Normalization is the systematic process of organizing attributes and relations in a relational database to minimize data redundancy "
                "and prevent insertion, update, and deletion anomalies.\n\n"
                "First Normal Form (1NF): A relation is in 1NF if every attribute domain contains only atomic (indivisible) values and there are no repeating groups.\n\n"
                "Second Normal Form (2NF): A relation is in 2NF if it is in 1NF and every non-prime attribute is fully functionally dependent on the entire primary key. "
                "2NF specifically eliminates partial dependency, which occurs when a non-key attribute depends on only part of a composite candidate key.\n\n"
                "Third Normal Form (3NF): A relation is in 3NF if it is in 2NF and has no transitive dependency of non-prime attributes on the primary key "
                "(if A -> B and B -> C where B is non-key, C is transitively dependent on A).\n\n"
                "Boyce-Codd Normal Form (BCNF): Every non-trivial functional dependency X -> Y must have X as a superkey.",
            ),
            (
                "1.2 SQL Joins",
                "SQL Joins combine rows from two or more tables based on a related column between them.\n"
                "- INNER JOIN: Returns only the rows where there is a match in both tables.\n"
                "- LEFT OUTER JOIN: Returns all rows from the left table and matched rows from the right table; unmatched right columns become NULL.\n"
                "- RIGHT OUTER JOIN: Returns all rows from the right table and matched rows from the left table.\n"
                "- FULL OUTER JOIN: Returns rows when there is a match in either left or right table, filling unmatched sides with NULL.\n"
                "- SELF JOIN: Joins a table to itself, useful for hierarchical relationships such as employees and managers.",
            ),
            (
                "1.3 Transaction Management & ACID",
                "A database transaction is a logical unit of work that must either complete entirely or have no effect.\n"
                "ACID Properties:\n"
                "- Atomicity: All operations of a transaction succeed together or are rolled back completely ('all-or-nothing').\n"
                "- Consistency: A transaction transforms the database from one valid state to another, preserving integrity constraints.\n"
                "- Isolation: Concurrent execution of transactions leaves the database in the same state as serial execution.\n"
                "- Durability: Once a transaction commits, its changes persist permanently even after system crashes.\n\n"
                "Two-Phase Locking (2PL) ensures conflict serializability using a growing phase (acquiring locks) and a shrinking phase (releasing locks).",
            ),
        ],
    ),
    (
        "OS_Study_Notes.pdf",
        "study_material",
        [
            (
                "2.1 CPU Scheduling",
                "CPU scheduling selects which ready process in the ready queue receives the CPU.\n"
                "- First-Come, First-Served (FCFS): Non-preemptive scheduling in arrival order. Simple, but suffers from the convoy effect when a long CPU-bound process delays shorter processes.\n"
                "- Shortest Job First (SJF): Selects the process with the smallest next CPU burst. Optimal for minimizing average waiting time, though burst times must be estimated.\n"
                "- Round Robin (RR): Preemptive scheduling assigning a fixed time quantum q to each process in cyclic order. Good response time for time-sharing systems; if q is too large it degenerates to FCFS, and if q is too small context-switch overhead increases.\n"
                "Key metrics: Turnaround Time = Completion Time - Arrival Time; Waiting Time = Turnaround Time - Burst Time.",
            ),
            (
                "2.2 Virtual Memory and Paging",
                "Virtual memory separates logical memory seen by processes from physical RAM.\n"
                "Paging divides physical memory into fixed-size frames and logical memory into same-sized pages, avoiding external fragmentation.\n"
                "The Translation Lookaside Buffer (TLB) is a fast hardware associative cache storing recent virtual-to-physical page translations.\n"
                "When a referenced page is not in RAM, a page fault trap occurs and the OS loads the page from disk.\n"
                "Page Replacement Algorithms:\n"
                "- FIFO: Evicts oldest loaded page; susceptible to Belady's Anomaly.\n"
                "- LRU (Least Recently Used): Evicts page unused for the longest time; approximates Optimal well.\n"
                "Thrashing occurs when a process spends more time paging (swapping) than executing instructions.",
            ),
        ],
    ),
    (
        "CN_Study_Notes.pdf",
        "study_material",
        [
            (
                "3.1 TCP vs UDP Transport Layer",
                "The Transport Layer provides end-to-end communication between application processes.\n"
                "TCP (Transmission Control Protocol) is connection-oriented, reliable, and byte-stream based. It establishes connections via a three-way handshake (SYN, SYN-ACK, ACK), "
                "guarantees ordered delivery using sequence numbers and acknowledgments, and enforces flow control (sliding window) and congestion control (AIMD, slow start).\n"
                "UDP (User Datagram Protocol) is connectionless, unreliable, and lightweight with an 8-byte header. It offers minimal overhead and low latency, ideal for DNS queries, VoIP, and live video streaming.",
            ),
            (
                "3.2 Network Layer and Routing",
                "The Network Layer delivers packets from source host to destination host across multiple networks using IP addresses.\n"
                "Routing algorithms compute optimal paths:\n"
                "- Link State Routing (e.g., OSPF): Each router floods link-state advertisements to build a complete topology graph and runs Dijkstra's shortest-path algorithm.\n"
                "- Distance Vector Routing (e.g., RIP): Each router periodically exchanges distance vectors with immediate neighbors using the Bellman-Ford equation.",
            ),
        ],
    ),
    (
        "Past_Exam_Papers_2023_2025.pdf",
        "past_paper",
        [
            (
                "University CS Core Past Examination Questions",
                "Q1. Explain why Second Normal Form (2NF) eliminates partial dependency with an example.\n"
                "Q2. Distinguish between Third Normal Form (3NF) and Boyce-Codd Normal Form (BCNF).\n"
                "Q3. What is transitive dependency and how does 3NF resolve it?\n"
                "Q4. Compare INNER JOIN and LEFT OUTER JOIN with SQL examples.\n"
                "Q5. Explain the four ACID properties of database transactions.\n"
                "Q6. Define conflict serializability and Two-Phase Locking (2PL).\n"
                "Q7. What is the convoy effect in FCFS CPU scheduling, and how does Round Robin address response time?\n"
                "Q8. Explain how the Translation Lookaside Buffer (TLB) speeds up paging and describe Belady's Anomaly in FIFO.\n"
                "Q9. Contrast TCP three-way handshake reliability with UDP low-latency transmission.\n"
                "Q10. Compare Link State (Dijkstra) and Distance Vector (Bellman-Ford) routing algorithms.",
            ),
        ],
    ),
]


def seed_demo_data(db: Session) -> User:
    """Ensure the demo student account, sample PDFs, vector chunks, topics, and demo baseline exist."""
    demo_email = "student@demo.com"
    existing_user = db.query(User).filter(User.email == demo_email).first()
    if existing_user is not None:
        return existing_user

    settings = get_settings()
    user = User(
        name="Alex Rivera (Demo)",
        email=demo_email,
        hashed_password=hash_password("demo123"),
        exam_name="B.Tech CS Core Mid-Term",
        preferred_daily_hours=2.5,
        preferred_session_minutes=45,
    )
    db.add(user)
    db.flush()

    user_dir = get_user_upload_dir(settings.uploads_dir, user.id)
    for filename, doc_type, pages_spec in SAMPLE_FILES:
        dest_path = user_dir / filename
        pdf_bytes = _create_sample_pdf(dest_path, pages_spec)
        file_hash = hashlib.sha256(pdf_bytes).hexdigest()

        doc = Document(
            user_id=user.id,
            filename=filename,
            document_type=doc_type,
            file_path=str(dest_path),
            file_hash=file_hash,
            file_size_bytes=len(pdf_bytes),
            processing_status="processing",
        )
        db.add(doc)
        db.flush()

        extracted_pages, total_pages = extract_document(dest_path)
        chunks = chunk_extracted_pages(
            pages=extracted_pages,
            user_id=user.id,
            document_id=doc.id,
            filename=filename,
            doc_type=doc_type,
        )
        # Use Gemini embeddings when configured, otherwise explicit local dev fallback for demo bootstrap
        count, mode = add_document_chunks(
            user_id=user.id,
            chunks=chunks,
            allow_fallback=True,
        )
        doc.total_pages = total_pages
        doc.total_chunks = count
        doc.processing_status = "completed"
        if mode == "local_dev_fallback":
            doc.error_message = "Demo seeded with local fallback embeddings; configure GEMINI_API_KEY for Gemini embeddings."

    db.flush()

    # Seed hierarchical syllabus topics
    topic_specs = [
        (
            "Database Normalization",
            "Functional dependencies, 1NF, 2NF, 3NF, and BCNF decomposition.",
            1.5,
            3,
            ["First Normal Form (1NF)", "Second Normal Form (2NF)", "Third Normal Form (3NF)", "BCNF"],
        ),
        (
            "SQL Joins",
            "Inner join, outer joins, and self joins across relational tables.",
            1.1,
            1,
            ["INNER JOIN", "LEFT & RIGHT OUTER JOIN", "FULL & SELF JOIN"],
        ),
        (
            "Transaction Management & ACID",
            "ACID properties, conflict serializability, and Two-Phase Locking.",
            1.4,
            2,
            ["ACID Properties", "Two-Phase Locking (2PL)"],
        ),
        (
            "CPU Scheduling",
            "FCFS, SJF, Round Robin scheduling metrics and convoy effect.",
            1.3,
            2,
            ["FCFS & Convoy Effect", "Shortest Job First", "Round Robin"],
        ),
        (
            "Virtual Memory and Paging",
            "Paging, TLB caching, page replacement algorithms, and thrashing.",
            1.2,
            1,
            ["TLB & Page Tables", "FIFO & Belady's Anomaly", "LRU Replacement"],
        ),
        (
            "TCP vs UDP Transport Layer",
            "Reliable three-way handshake, congestion control vs lightweight UDP.",
            1.0,
            1,
            ["TCP Three-Way Handshake", "UDP Characteristics"],
        ),
    ]

    topics_by_name = {}
    for t_name, t_desc, weight, freq, subs in topic_specs:
        parent = Topic(
            user_id=user.id,
            parent_topic_id=None,
            topic_name=t_name,
            description=t_desc,
            syllabus_weightage=weight,
            past_paper_frequency=freq,
        )
        db.add(parent)
        db.flush()
        topics_by_name[t_name] = parent
        for s_name in subs:
            db.add(
                Topic(
                    user_id=user.id,
                    parent_topic_id=parent.id,
                    topic_name=s_name,
                    description=f"Subtopic of {t_name}",
                    syllabus_weightage=1.0,
                    past_paper_frequency=0,
                )
            )

    # Seed past paper questions mapped to topics
    paper_doc = (
        db.query(Document)
        .filter(Document.user_id == user.id, Document.filename == "Past_Exam_Papers_2023_2025.pdf")
        .first()
    )
    past_q_specs = [
        ("Explain why Second Normal Form (2NF) eliminates partial dependency with an example.", "Database Normalization", 0.96, "mapped"),
        ("Distinguish between Third Normal Form (3NF) and Boyce-Codd Normal Form (BCNF).", "Database Normalization", 0.94, "mapped"),
        ("What is transitive dependency and how does 3NF resolve it?", "Database Normalization", 0.92, "mapped"),
        ("Compare INNER JOIN and LEFT OUTER JOIN with SQL examples.", "SQL Joins", 0.95, "mapped"),
        ("Explain the four ACID properties of database transactions.", "Transaction Management & ACID", 0.97, "mapped"),
        ("Define conflict serializability and Two-Phase Locking (2PL).", "Transaction Management & ACID", 0.91, "mapped"),
        ("What is the convoy effect in FCFS CPU scheduling, and how does Round Robin address response time?", "CPU Scheduling", 0.93, "mapped"),
        ("Explain how the Translation Lookaside Buffer (TLB) speeds up paging and describe Belady's Anomaly in FIFO.", "Virtual Memory and Paging", 0.89, "mapped"),
        ("Contrast TCP three-way handshake reliability with UDP low-latency transmission.", "TCP vs UDP Transport Layer", 0.95, "mapped"),
        ("Compare Link State (Dijkstra) and Distance Vector (Bellman-Ford) routing algorithms.", None, 0.42, "needs_review"),
    ]
    for q_text, t_name, conf, m_status in past_q_specs:
        t_obj = topics_by_name.get(t_name) if t_name else None
        db.add(
            PastPaperQuestion(
                user_id=user.id,
                document_id=paper_doc.id if paper_doc else None,
                topic_id=t_obj.id if t_obj else None,
                question_text=q_text,
                source_filename="Past_Exam_Papers_2023_2025.pdf",
                source_page=1,
                confidence=conf,
                mapping_status=m_status,
            )
        )

    # Seed clearly labelled demonstration quiz attempts so judges see immediate Gap Report + Progress analytics
    demo_quizzes = [
        (
            "Database Normalization",
            "Database Normalization Diagnostic (Demo)",
            "medium",
            [
                (
                    "Second Normal Form (2NF)",
                    "Which dependency is eliminated when converting a 1NF relation to Second Normal Form (2NF)?",
                    "mcq",
                    ["Transitive dependency", "Partial dependency", "Multivalued dependency", "Join dependency"],
                    "Partial dependency",
                    "2NF requires that every non-prime attribute be fully functionally dependent on the entire primary key, eliminating partial dependencies.",
                    "DBMS_Study_Notes.pdf",
                    1,
                    "1.1 Database Normalization",
                    "Transitive dependency",
                    False,
                    0.0,
                    "Incorrect. Transitive dependency is eliminated in 3NF, whereas 2NF eliminates partial dependency.",
                ),
                (
                    "Third Normal Form (3NF)",
                    "What condition must hold for a relation in 2NF to satisfy Third Normal Form (3NF)?",
                    "mcq",
                    [
                        "No repeating groups",
                        "No partial dependency on composite keys",
                        "No transitive dependency of non-prime attributes on the primary key",
                        "Every determinant is a candidate key",
                    ],
                    "No transitive dependency of non-prime attributes on the primary key",
                    "3NF requires a relation to be in 2NF with no transitive dependency of non-prime attributes on the primary key.",
                    "DBMS_Study_Notes.pdf",
                    1,
                    "1.1 Database Normalization",
                    "Every determinant is a candidate key",
                    False,
                    0.0,
                    "Incorrect. Every determinant being a superkey defines BCNF, whereas 3NF eliminates transitive dependencies.",
                ),
                (
                    "First Normal Form (1NF)",
                    "What does First Normal Form (1NF) require for attribute values?",
                    "mcq",
                    [
                        "Atomic (indivisible) values with no repeating groups",
                        "All attributes are foreign keys",
                        "Zero NULL values in the table",
                        "At least two candidate keys",
                    ],
                    "Atomic (indivisible) values with no repeating groups",
                    "A relation is in 1NF if every attribute domain contains only atomic values and there are no repeating groups.",
                    "DBMS_Study_Notes.pdf",
                    1,
                    "1.1 Database Normalization",
                    "Atomic (indivisible) values with no repeating groups",
                    True,
                    1.0,
                    "Correct! 1NF requires atomic attribute values and no repeating groups.",
                ),
            ],
        ),
        (
            "CPU Scheduling",
            "CPU Scheduling Diagnostic (Demo)",
            "medium",
            [
                (
                    "FCFS & Convoy Effect",
                    "Which scheduling algorithm suffers from the convoy effect when a long CPU-bound process delays shorter processes?",
                    "mcq",
                    ["Round Robin", "First-Come, First-Served (FCFS)", "Shortest Job First", "Multilevel Feedback Queue"],
                    "First-Come, First-Served (FCFS)",
                    "FCFS is non-preemptive and processes arrive in order, leading to the convoy effect behind long CPU bursts.",
                    "OS_Study_Notes.pdf",
                    1,
                    "2.1 CPU Scheduling",
                    "First-Come, First-Served (FCFS)",
                    True,
                    1.0,
                    "Correct! FCFS suffers from the convoy effect.",
                ),
                (
                    "Round Robin",
                    "What happens in Round Robin scheduling if the time quantum q becomes very small?",
                    "mcq",
                    [
                        "It degenerates into FCFS",
                        "Context-switch overhead increases significantly",
                        "Starvation of short jobs occurs",
                        "Turnaround time becomes zero",
                    ],
                    "Context-switch overhead increases significantly",
                    "If the time quantum q is too small, frequent preemptions cause high context-switch overhead.",
                    "OS_Study_Notes.pdf",
                    1,
                    "2.1 CPU Scheduling",
                    "It degenerates into FCFS",
                    False,
                    0.0,
                    "Incorrect. Large q causes RR to degenerate to FCFS; small q increases context-switch overhead.",
                ),
                (
                    "Shortest Job First",
                    "Why is Shortest Job First (SJF) considered optimal in theory?",
                    "mcq",
                    [
                        "It guarantees zero context switches",
                        "It minimizes average waiting time for a given set of processes",
                        "It eliminates the need for a ready queue",
                        "It works without estimating CPU burst length",
                    ],
                    "It minimizes average waiting time for a given set of processes",
                    "SJF provably yields the minimum average waiting time among scheduling policies.",
                    "OS_Study_Notes.pdf",
                    1,
                    "2.1 CPU Scheduling",
                    "It minimizes average waiting time for a given set of processes",
                    True,
                    1.0,
                    "Correct! SJF minimizes average waiting time.",
                ),
            ],
        ),
        (
            "TCP vs UDP Transport Layer",
            "TCP vs UDP Diagnostic (Demo)",
            "easy",
            [
                (
                    "TCP Three-Way Handshake",
                    "Which sequence of flags establishes a reliable TCP connection?",
                    "mcq",
                    ["SYN, SYN-ACK, ACK", "ACK, FIN, RST", "GET, OK, ACK", "SYN, FIN, ACK"],
                    "SYN, SYN-ACK, ACK",
                    "TCP establishes connections via a three-way handshake: SYN, SYN-ACK, ACK.",
                    "CN_Study_Notes.pdf",
                    1,
                    "3.1 TCP vs UDP Transport Layer",
                    "SYN, SYN-ACK, ACK",
                    True,
                    1.0,
                    "Correct! TCP uses SYN, SYN-ACK, ACK.",
                ),
                (
                    "UDP Characteristics",
                    "Why is UDP preferred for DNS queries, VoIP, and live streaming?",
                    "mcq",
                    [
                        "It performs slow-start congestion control",
                        "It has minimal 8-byte header overhead and low latency",
                        "It guarantees ordered byte-stream delivery",
                        "It requires a three-way handshake",
                    ],
                    "It has minimal 8-byte header overhead and low latency",
                    "UDP is connectionless with an 8-byte header, offering minimal overhead and low latency.",
                    "CN_Study_Notes.pdf",
                    1,
                    "3.1 TCP vs UDP Transport Layer",
                    "It has minimal 8-byte header overhead and low latency",
                    True,
                    1.0,
                    "Correct! UDP provides low latency and minimal overhead.",
                ),
            ],
        ),
    ]

    for t_name, q_title, diff, q_items in demo_quizzes:
        t_obj = topics_by_name[t_name]
        quiz = Quiz(
            user_id=user.id,
            topic_id=t_obj.id,
            title=q_title,
            difficulty=diff,
            total_questions=len(q_items),
            is_demo=True,
        )
        db.add(quiz)
        db.flush()

        score_sum = 0.0
        q_rows = []
        for sub_name, q_text, q_type, opts, corr, expl, fname, page, sect, stud_ans, is_corr, sc, fb in q_items:
            q_row = Question(
                quiz_id=quiz.id,
                subtopic_name=sub_name,
                question_text=q_text,
                question_type=q_type,
                difficulty=diff,
                options_json=json.dumps(opts),
                correct_answer=corr,
                explanation=expl,
                source_filename=fname,
                source_page=page,
                source_section=sect,
                source_chunk_id=None,
            )
            db.add(q_row)
            db.flush()
            score_sum += sc
            q_rows.append((q_row, stud_ans, is_corr, sc, fb))

        acc = round(score_sum / len(q_items), 4)
        attempt = QuizAttempt(
            user_id=user.id,
            quiz_id=quiz.id,
            topic_id=t_obj.id,
            score=score_sum,
            total_questions=len(q_items),
            accuracy=acc,
            is_demo=True,
        )
        db.add(attempt)
        db.flush()

        for q_row, stud_ans, is_corr, sc, fb in q_rows:
            db.add(
                StudentAnswer(
                    attempt_id=attempt.id,
                    question_id=q_row.id,
                    student_answer=stud_ans,
                    is_correct=is_corr,
                    score=sc,
                    feedback=fb,
                    missing_concepts_json=json.dumps([] if is_corr else [q_row.subtopic_name]),
                )
            )

    db.add_all(
        [
            ActivityLog(
                user_id=user.id,
                action_type="demo_seeded",
                description="Seeded sample DBMS, OS, and Computer Networks syllabus & notes (Demo Data).",
                is_demo=True,
            ),
            ActivityLog(
                user_id=user.id,
                action_type="quiz_completed",
                description="Completed Database Normalization Diagnostic (Demo) – 33% accuracy.",
                is_demo=True,
            ),
            ActivityLog(
                user_id=user.id,
                action_type="quiz_completed",
                description="Completed CPU Scheduling Diagnostic (Demo) – 67% accuracy.",
                is_demo=True,
            ),
        ]
    )
    db.commit()

    recalculate_user_gaps(db, user.id)
    generate_revision_plan(
        db=db,
        user_id=user.id,
        available_days=5,
        hours_per_day=2.5,
        session_duration_minutes=45,
        trigger_reason="demo_initial_plan",
    )
    return user


if __name__ == "__main__":
    init_db()
    session = SessionLocal()
    try:
        demo_user = seed_demo_data(session)
        print(f"Demo user ready: {demo_user.email} (id={demo_user.id})")
    finally:
        session.close()
