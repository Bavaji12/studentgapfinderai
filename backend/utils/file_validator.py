"""File validation and safe storage path utilities."""

import hashlib
import re
from pathlib import Path
from typing import Tuple
from fastapi import HTTPException, status


ALLOWED_EXTENSIONS = {".pdf", ".txt"}
ALLOWED_MIME_TYPES = {
    ".pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    ".txt": {"text/plain", "text/markdown", "application/octet-stream", ""},
}
ALLOWED_DOC_TYPES = {"syllabus", "study_material", "past_paper"}


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and unsafe characters from a filename."""
    base = Path(filename or "upload.txt").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "document.txt"


def validate_upload_file(
    filename: str,
    content_type: str,
    document_type: str,
    file_bytes: bytes,
    max_mb: int = 25,
) -> Tuple[str, str, str]:
    """Validate uploaded file extension, MIME type, category, size, and return (safe_name, ext, sha256)."""
    if document_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid document_type '{document_type}'. Allowed: syllabus, study_material, past_paper.",
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Only PDF (.pdf) and text (.txt) files are accepted.",
        )

    normalized_mime = (content_type or "").split(";")[0].strip().lower()
    if normalized_mime and normalized_mime not in ALLOWED_MIME_TYPES[ext]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid MIME type '{normalized_mime}' for {ext} file.",
        )

    if not file_bytes or len(file_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    max_bytes = max_mb * 1024 * 1024
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {max_mb} MB.",
        )

    if ext == ".pdf" and not file_bytes.lstrip()[:5].startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File has a .pdf extension but does not appear to be a valid PDF document.",
        )

    file_hash = hashlib.sha256(file_bytes).hexdigest()
    return safe_name, ext, file_hash


def get_user_upload_dir(base_uploads_dir: str, user_id: int) -> Path:
    """Return and create the isolated upload directory for a specific user."""
    user_dir = (Path(base_uploads_dir).resolve() / str(user_id)).resolve()
    user_dir.mkdir(parents=True, exist_ok=True)
    return user_dir
