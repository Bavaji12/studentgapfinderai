"""Citation formatting and validation helpers."""

from typing import Any, Dict, List, Optional


def format_citation_dict(
    filename: str,
    page_number: Optional[int] = None,
    section_heading: Optional[str] = None,
    chunk_id: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "filename": filename,
        "page_number": page_number,
        "section_heading": section_heading,
        "chunk_id": chunk_id,
    }


def format_citation_string(filename: str, page_number: Optional[int] = None) -> str:
    if page_number is not None:
        return f"{filename}, Page {page_number}"
    return filename


def deduplicate_citations(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return unique citations preserving order from retrieved chunks."""
    seen = set()
    citations = []
    for chunk in chunks:
        fname = chunk.get("filename") or "Unknown"
        page = chunk.get("page_number")
        key = (fname, page)
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            format_citation_dict(
                filename=fname,
                page_number=page,
                section_heading=chunk.get("section_heading"),
                chunk_id=chunk.get("chunk_id"),
            )
        )
    return citations
