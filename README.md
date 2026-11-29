#Live Link: https://studentgapfinderai-frontend.vercel.app/
# GapFinder AI – Find What the Student Doesn't Know

> **"Study smarter. Discover your gaps. Improve your score."**

GapFinder AI is an AI-powered diagnostic study assistant ("Study Doctor") that diagnoses what a student does not know from their own syllabi, textbooks, study notes, and past examination papers—generating strict source-grounded diagnostic quizzes, explaining root-cause weaknesses, and building an adaptive revision schedule that updates automatically after every retest.

---

## Key Features

- **Study Material Ingestion & Vector Indexing**: Upload PDF and TXT documents categorized as **Syllabus**, **Study Material**, or **Past Papers**. Page-by-page extraction via PyMuPDF (with optional Tesseract OCR), ~600-character chunking with 100-character overlap, and persistent user-isolated ChromaDB storage.
- **Topic Intelligence & Past-Paper Mapping**: Extracts structured topic/subtopic hierarchies from syllabi and maps past-paper questions to syllabus topics to compute real exam frequency and flag low-confidence mappings for manual review.
- **Strict Two-Stage RAG Architecture**:
  - **Stage A (Retrieval)**: `retrieve_topic_context()` queries only the authenticated student's ChromaDB partition and preserves exact filenames, page numbers, section headings, and chunk IDs. Includes a live **RAG Retrieval Inspector** inside Study Materials.
  - **Stage B (Generation)**: Google Gemini (`google-genai` SDK) receives only retrieved `<source_context>` blocks with strict anti-hallucination and prompt-injection rules.
- **Diagnostic Quiz Engine & Semantic Evaluator**: Generates grounded MCQ and short-answer questions with verified citations, grades MCQs deterministically and short answers semantically (with partial credit and missing-concept feedback).
- **Knowledge Gap Diagnosis Engine (Primary Output)**: Classifies every syllabus topic into **Weak (<50%)**, **Medium (50–79%)**, **Strong (≥80%)**, or **Not Assessed – High Priority** using accuracy, subtopic breakdown, confidence, and past-paper frequency.
- **Adaptive Revision Planner**: Creates time-bound day-by-day study schedules respecting daily study hour limits, preserving historical plan versions, and automatically adapting after every new quiz submission.
- **Source-Grounded AI Study Tutor**: Answers follow-up study questions exclusively from uploaded study materials with page citations, explicitly refusing unsupported topics.
- **Progress Analytics & Multi-User Isolation**: Database-driven dashboard metrics, Recharts visualizations, JWT authentication, bcrypt password hashing, and strict per-user SQL + vector isolation.

---

## Architecture

```
┌──────────────────────────────────────────────────────────┐
│                 React + Vite + Tailwind UI               │
│  Dashboard │ Materials │ Topics │ Quiz │ Gap Report │... │
└───────────────────────────┬──────────────────────────────┘
                            │ REST + JWT Bearer
┌───────────────────────────▼──────────────────────────────┐
│                  FastAPI Backend (Python)                │
│  Auth │ Upload │ Topics │ Quiz │ Diagnosis │ Plan │ Tutor│
└───┬───────────────────────┬─────────────────────────┬────┘
    │                       │                         │
┌───▼──────────┐   ┌────────▼─────────┐   ┌───────────▼──────────┐
│   SQLite     │   │    ChromaDB      │   │   Google Gemini API  │
│ (SQLAlchemy) │   │ (Per-User Index) │   │   (google-genai SDK) │
└──────────────┘   └──────────────────┘   └──────────────────────┘
```

### Diagnostic Workflow
`UPLOAD → EXTRACT → MAP TOPICS → RETRIEVE → TEST → EVALUATE → DIAGNOSE → PLAN → RETEST → IMPROVE`

---

## Technology Stack

- **Frontend**: React 18, Vite, Tailwind CSS, React Router, Axios, Recharts, Lucide React, React Hot Toast
- **Backend**: Python 3.10+, FastAPI, Uvicorn, SQLAlchemy, Pydantic, PyJWT, bcrypt
- **Database**: SQLite (`storage/study_app.db`), ChromaDB (`storage/chroma_db`)
- **AI & Document Processing**: Google GenAI Python SDK (`google-genai`), PyMuPDF (`fitz`), optional Tesseract OCR
- **Testing**: Pytest, FastAPI `TestClient`, Vite production build

---

## Setup & Installation

### 1. Environment Variables
Copy `.env.example` to `.env` at the project root and set your keys:
```powershell
copy .env.example .env
```
Edit `.env`:
```env
GEMINI_API_KEY=your_actual_gemini_api_key
SECRET_KEY=replace_with_a_long_random_secret
```
- Obtain a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).
- Never commit `.env` to version control.
- For offline/local development without an API key, `ALLOW_LOCAL_EMBEDDING_FALLBACK=true` enables clearly labelled local fallback embeddings for indexing/retrieval, while AI generation endpoints require a valid `GEMINI_API_KEY`.

### 2. Backend Setup
```powershell
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements-local.txt
cd ..
python -m backend.seed_demo
```
> **Deployment Note (Vercel / Serverless):** `backend/requirements.txt` intentionally excludes heavy local-only packages (`chromadb`/`onnxruntime`/`kubernetes` and `pytest`) so serverless bundles stay well under Vercel's 500 MB limit. When `chromadb` is not installed, `vector_store.py` automatically uses the built-in SQLite vector partition, and on Vercel (`VERCEL=1`) writable files are routed to `/tmp/gapfinder`. For local development with persistent ChromaDB and Pytest, install `backend/requirements-local.txt`.

### 3. Frontend Setup
```powershell
cd frontend
npm install
```

### 4. Run the Application
**Option A – One-click Windows launcher:**
```powershell
.\start.bat
```
**Option B – Manual terminals:**
- Backend:
  ```powershell
  .\backend\venv\Scripts\activate
  uvicorn backend.main:app --reload --port 8000
  ```
- Frontend:
  ```powershell
  cd frontend
  npm run dev
  ```

Access URLs:
- **Frontend**: `http://localhost:5173`
- **Backend API**: `http://localhost:8000`
- **Swagger / OpenAPI Docs**: `http://localhost:8000/docs`

---

## Demo Credentials

On first startup, GapFinder AI automatically seeds a working demo student account with sample DBMS, Operating Systems, and Computer Networks PDFs, syllabus topics, past-paper mappings, clearly labelled demo quiz results, a Gap Report, and an initial Revision Plan:

- **Email**: `student@demo.com`
- **Password**: `demo123`

---

## API Endpoints Overview

- **Auth**: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `PUT /api/auth/me`
- **Documents**: `POST /api/documents/upload`, `GET /api/documents`, `GET /api/documents/{id}`, `DELETE /api/documents/{id}`
- **Topics**: `POST /api/topics/generate`, `GET /api/topics`, `GET /api/topics/{id}`, `POST /api/topics/map-past-papers`, `GET /api/topics/past-papers/questions`, `POST /api/topics/past-papers/assign`
- **Quizzes**: `POST /api/quizzes/generate`, `GET /api/quizzes`, `GET /api/quizzes/{id}`, `POST /api/quizzes/{id}/submit`, `GET /api/quizzes/{id}/results`
- **Diagnosis**: `GET /api/diagnosis`, `GET /api/diagnosis/{topic_id}`, `POST /api/diagnosis/recalculate`
- **Revision**: `POST /api/revision/generate`, `GET /api/revision/current`, `PATCH /api/revision/current/task`, `GET /api/revision/history`
- **AI Tutor**: `POST /api/tutor/chat`, `GET /api/tutor/history`
- **Dashboard**: `GET /api/dashboard/overview`, `GET /api/dashboard/progress`, `GET /api/dashboard/topic-performance`
- **RAG Debug**: `POST /api/rag/retrieve`, `GET /api/rag/health`

---

## Running Tests & Build Verification

**Backend Pytest Suite:**
```powershell
.\backend\venv\Scripts\python.exe -m pytest backend\tests -v
```

**Frontend Production Build:**
```powershell
cd frontend
npm run build
```

---

## Future Enhancements
- Spaced-repetition reminders (SM-2) synced to calendar exports
- Multi-modal diagram extraction from textbook figures
- Timed mock-exam simulation mode across multiple topics
# studentgapfinderai
