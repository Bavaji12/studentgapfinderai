"""Document upload, extraction, chunking, embedding, and deletion routes."""

from pathlib import Path
from typing import List
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.dependencies import get_current_user, get_db
from backend.models import ActivityLog, Document, PastPaperQuestion, User
from backend.schemas import DocumentOut
from backend.services.chunking import chunk_extracted_pages
from backend.services.embeddings import EmbeddingError
from backend.services.ingestion import DocumentExtractionError, extract_document
from backend.services.vector_store import add_document_chunks, delete_document_chunks
from backend.utils.file_validator import get_user_upload_dir, validate_upload_file


router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload, validate, extract, chunk, and embed a PDF or TXT study document."""
    settings = get_settings()
    file_bytes = await file.read()

    safe_name, ext, file_hash = validate_upload_file(
        filename=file.filename or "document.txt",
        content_type=file.content_type or "",
        document_type=document_type.strip().lower(),
        file_bytes=file_bytes,
        max_mb=settings.max_upload_mb,
    )

    # Check duplicate upload for this user
    duplicate = (
        db.query(Document)
        .filter(
            Document.user_id == current_user.id,
            Document.file_hash == file_hash,
            Document.document_type == document_type.strip().lower(),
            Document.processing_status == "completed",
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This file has already been uploaded and processed as '{duplicate.filename}'.",
        )

    user_dir = get_user_upload_dir(settings.uploads_dir, current_user.id)
    unique_disk_name = f"{uuid.uuid4().hex[:10]}_{safe_name}"
    dest_path = (user_dir / unique_disk_name).resolve()
    # Prevent path traversal outside user_dir
    if user_dir not in dest_path.parents:
        raise HTTPException(status_code=400, detail="Invalid target file path.")

    dest_path.write_bytes(file_bytes)

    doc = Document(
        user_id=current_user.id,
        filename=safe_name,
        document_type=document_type.strip().lower(),
        file_path=str(dest_path),
        file_hash=file_hash,
        file_size_bytes=len(file_bytes),
        processing_status="processing",
    )
    db.add(doc)
    db.flush()

    try:
        pages, total_pages = extract_document(dest_path)
        chunks = chunk_extracted_pages(
            pages=pages,
            user_id=current_user.id,
            document_id=doc.id,
            filename=safe_name,
            doc_type=doc.document_type,
        )
        if not chunks:
            raise DocumentExtractionError("Document yielded zero usable text chunks.")

        chunk_count, embedding_mode = add_document_chunks(
            user_id=current_user.id,
            chunks=chunks,
        )

        doc.total_pages = total_pages
        doc.total_chunks = chunk_count
        doc.processing_status = "completed"
        doc.error_message = (
            "Indexed using local dev fallback embeddings (configure GEMINI_API_KEY for Gemini embeddings)."
            if embedding_mode == "local_dev_fallback"
            else None
        )

        db.add(
            ActivityLog(
                user_id=current_user.id,
                action_type="document_uploaded",
                description=f"Uploaded {safe_name} ({doc.document_type.replace('_', ' ')}, {total_pages} pages).",
            )
        )
        db.commit()
        db.refresh(doc)
        return doc

    except (DocumentExtractionError, EmbeddingError) as exc:
        doc.processing_status = "failed"
        doc.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        doc.processing_status = "failed"
        doc.error_message = f"Unexpected processing error: {exc}"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document processing failed: {exc}",
        )


@router.get("", response_model=List[DocumentOut])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all uploaded documents belonging to the authenticated student."""
    return (
        db.query(Document)
        .filter(Document.user_id == current_user.id)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .all()
    )


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get metadata and processing status for a single document owned by the student."""
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return doc


@router.delete("/{document_id}", status_code=status.HTTP_200_OK)
def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a document, its disk file, associated ChromaDB chunks, and past-paper question links."""
    doc = (
        db.query(Document)
        .filter(Document.id == document_id, Document.user_id == current_user.id)
        .first()
    )
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    deleted_chunks = delete_document_chunks(
        user_id=current_user.id,
        document_id=doc.id,
        filename=doc.filename,
    )

    # Remove disk file safely if it exists
    try:
        disk_file = Path(doc.file_path)
        if disk_file.exists():
            disk_file.unlink()
    except OSError:
        pass

    db.query(PastPaperQuestion).filter(
        PastPaperQuestion.document_id == doc.id,
        PastPaperQuestion.user_id == current_user.id,
    ).delete()

    filename = doc.filename
    db.delete(doc)
    db.add(
        ActivityLog(
            user_id=current_user.id,
            action_type="document_deleted",
            description=f"Deleted {filename} and {deleted_chunks} associated vector chunks.",
        )
    )
    db.commit()

    return {"detail": f"Deleted '{filename}' and {deleted_chunks} vector chunk(s)."}
