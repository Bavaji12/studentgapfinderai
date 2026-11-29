"""FastAPI application entrypoint for GapFinder AI."""

from contextlib import asynccontextmanager
from pathlib import Path
import sys
import threading

# Ensure repository root is importable when invoked from inside backend/ (e.g., Vercel)
_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from backend import database as db_module
from backend.config import get_settings
from backend.dependencies import get_current_user, get_db
from backend.models import User
from backend.routers import (
    auth_routes,
    dashboard_routes,
    diagnosis_routes,
    quiz_routes,
    revision_routes,
    topic_routes,
    tutor_routes,
    upload_routes,
)
from backend.schemas import RagRetrieveRequest, RagRetrieveResponse, RetrievedChunkOut
from backend.seed_demo import seed_demo_data
from backend.services.embeddings import EmbeddingError
from backend.services.rag_engine import retrieve_topic_context
from backend.services.vector_store import get_user_collection


_init_lock = threading.Lock()
_initialized_db_url: str | None = None


def ensure_initialized() -> None:
    """Idempotently create database tables and seed demo user/data."""
    global _initialized_db_url
    current_url = str(db_module.engine.url)
    if _initialized_db_url == current_url:
        return
    with _init_lock:
        if _initialized_db_url == current_url:
            return
        import backend.models  # noqa: F401
        db_module.Base.metadata.create_all(bind=db_module.engine)
        db = db_module.SessionLocal()
        try:
            seed_demo_data(db)
        finally:
            db.close()
        _initialized_db_url = current_url


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_initialized()
    yield


settings = get_settings()

app = FastAPI(
    title="GapFinder AI API",
    description="AI-Powered Diagnostic Study Assistant – Find What the Student Doesn't Know",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def _ensure_ready_middleware(request: Request, call_next):
    # Guarantees DB tables + demo data exist even if serverless adapter skips lifespan
    if _initialized_db_url != str(db_module.engine.url):
        ensure_initialized()
    return await call_next(request)


allowed_origins = list(
    {
        settings.frontend_url,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    }
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router)
app.include_router(upload_routes.router)
app.include_router(topic_routes.router)
app.include_router(quiz_routes.router)
app.include_router(diagnosis_routes.router)
app.include_router(revision_routes.router)
app.include_router(tutor_routes.router)
app.include_router(dashboard_routes.router)


@app.get("/", tags=["System"])
def root():
    """Root API status endpoint."""
    return {
        "app": "GapFinder AI",
        "status": "ok",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health", tags=["System"])
def api_health():
    """Public health check endpoint."""
    return {
        "status": "ok",
        "app": "GapFinder AI",
        "gemini_configured": settings.has_gemini_key,
        "gemini_model": settings.gemini_model,
    }


@app.post("/api/rag/retrieve", response_model=RagRetrieveResponse, tags=["RAG Debug"])
def rag_retrieve_debug(
    payload: RagRetrieveRequest,
    current_user: User = Depends(get_current_user),
):
    """Inspect Stage-A RAG retrieval chunks, similarity distances, and source metadata for the authenticated user."""
    try:
        result = retrieve_topic_context(
            user_id=current_user.id,
            topic_name=payload.topic_name or payload.query,
            top_k=payload.top_k,
            document_type=payload.document_type,
            query=payload.query,
        )
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )

    chunks = [RetrievedChunkOut(**ch) for ch in result["chunks"]]
    return RagRetrieveResponse(
        query=result["query"],
        sufficient_evidence=result["sufficient_evidence"],
        chunks=chunks,
        embedding_mode=result["embedding_mode"],
    )


@app.get("/api/rag/health", tags=["RAG Debug"])
def rag_health(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Report vector store health and Gemini configuration status for the authenticated user."""
    collection = get_user_collection(current_user.id)
    return {
        "status": "ok",
        "user_id": current_user.id,
        "collection_name": collection.name,
        "indexed_chunks": collection.count(),
        "gemini_configured": settings.has_gemini_key,
        "embedding_model": settings.gemini_embedding_model,
        "local_fallback_enabled": settings.allow_local_embedding_fallback,
    }
