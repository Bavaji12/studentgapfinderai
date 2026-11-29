"""Text chunking with sliding-window overlap and citation metadata preservation."""

from dataclasses import dataclass
import re
from typing import Dict, List
import uuid

from backend.services.ingestion import ExtractedPage, detect_section_heading


@dataclass
class DocumentChunk:
    chunk_id: str
    text: str
    metadata: Dict[str, object]


def split_text_with_overlap(text: str, chunk_size: int = 600, overlap: int = 100) -> List[str]:
    """Split text into chunks of ~chunk_size characters with ~overlap character overlap."""
    cleaned = re.sub(r"[ \t]+", " ", text).strip()
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: List[str] = []
    start = 0
    text_len = len(cleaned)

    while start < text_len:
        end = min(text_len, start + chunk_size)
        if end < text_len:
            # Prefer breaking cleanly on sentence or whitespace boundary near end
            window = cleaned[start:end]
            last_break = max(
                window.rfind("\n"),
                window.rfind(". "),
                window.rfind("? "),
                window.rfind("! "),
                window.rfind(" "),
            )
            if last_break > int(chunk_size * 0.55):
                end = start + last_break + 1

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= text_len:
            break

        next_start = max(start + 1, end - overlap)
        start = next_start

    return chunks


def chunk_extracted_pages(
    pages: List[ExtractedPage],
    user_id: int,
    document_id: int,
    filename: str,
    doc_type: str,
    chunk_size: int = 600,
    overlap: int = 100,
) -> List[DocumentChunk]:
    """Convert extracted pages into tracked chunks with complete source metadata."""
    tracked_chunks: List[DocumentChunk] = []

    for page in pages:
        segments = split_text_with_overlap(page.text, chunk_size=chunk_size, overlap=overlap)
        current_heading = page.section_heading or "General"
        for idx, segment in enumerate(segments):
            detected = detect_section_heading(segment, current_heading)
            if detected:
                current_heading = detected
            chunk_id = f"doc{document_id}_p{page.page_number}_c{idx}_{uuid.uuid4().hex[:8]}"
            metadata = {
                "user_id": str(user_id),
                "document_id": str(document_id),
                "filename": filename,
                "doc_type": doc_type,
                "page_number": int(page.page_number),
                "section_heading": current_heading[:150],
                "chunk_id": chunk_id,
            }
            tracked_chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    text=segment,
                    metadata=metadata,
                )
            )

    return tracked_chunks
