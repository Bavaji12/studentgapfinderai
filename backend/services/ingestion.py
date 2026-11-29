"""Document text extraction for PDF and TXT files with heading detection and optional OCR."""

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import List

import fitz  # PyMuPDF


class DocumentExtractionError(Exception):
    """Raised when a document cannot be extracted cleanly."""


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    section_heading: str


_HEADING_PATTERNS = [
    re.compile(r"^#{1,4}\s+(.+)$"),
    re.compile(r"^(?:UNIT|CHAPTER|MODULE|SECTION)\s+[IVX0-9]+[:.\-\s]+(.+)$", re.IGNORECASE),
    re.compile(r"^\d+(?:\.\d+){0,3}\s+([A-Z][A-Za-z0-9 ,\-()/]{2,70})$"),
]


def detect_section_heading(text: str, previous_heading: str = "General") -> str:
    """Heuristically extract the most prominent section heading from a page or block."""
    for raw_line in text.splitlines()[:15]:
        line = raw_line.strip()
        if not line or len(line) > 90:
            continue
        for pat in _HEADING_PATTERNS:
            m = pat.match(line)
            if m:
                return m.group(1).strip(" :.-") if m.lastindex else line.strip(" :.-")
        # Short title-like or uppercase heading on its own line
        words = line.split()
        if 1 <= len(words) <= 8 and not line.endswith((".", "?", ";", ",")):
            if line.isupper() or (line[0].isupper() and sum(1 for w in words if w[0].isupper()) >= max(1, len(words) - 1)):
                return line.strip(" :.-")
    return previous_heading


def _ocr_page_with_tesseract(page: fitz.Page) -> str:
    """Attempt OCR on a single PDF page using the system tesseract binary if installed."""
    tesseract_bin = shutil.which("tesseract")
    if not tesseract_bin:
        raise DocumentExtractionError(
            "This PDF appears to be scanned (image-only) and contains no selectable text. "
            "Tesseract OCR is not installed on the server. Please install Tesseract OCR or upload a text-searchable PDF/TXT file."
        )

    pix = page.get_pixmap(dpi=200)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        pix.save(str(tmp_path))
        result = subprocess.run(
            [tesseract_bin, str(tmp_path), "stdout", "--psm", "6"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            raise DocumentExtractionError(f"OCR failed: {result.stderr.strip() or 'unknown error'}")
        return result.stdout.strip()
    finally:
        tmp_path.unlink(missing_ok=True)


def extract_pdf_pages(file_path: Path) -> tuple[List[ExtractedPage], int]:
    """Extract text page-by-page from a PDF file. Returns (non_empty_pages, total_pdf_pages)."""
    try:
        doc = fitz.open(str(file_path))
    except Exception as exc:
        raise DocumentExtractionError(f"Failed to open PDF (corrupted or unreadable): {exc}") from exc

    try:
        if doc.is_encrypted:
            if not doc.authenticate(""):
                raise DocumentExtractionError(
                    "The uploaded PDF is password-protected / encrypted and cannot be processed."
                )

        total_pages = len(doc)
        if total_pages == 0:
            raise DocumentExtractionError("The uploaded PDF contains zero pages.")

        pages: List[ExtractedPage] = []
        current_heading = "Introduction"
        saw_images_without_text = False

        for idx in range(total_pages):
            page = doc.load_page(idx)
            text = (page.get_text("text") or "").strip()

            if not text and page.get_images(full=True):
                saw_images_without_text = True
                text = _ocr_page_with_tesseract(page)

            if not text:
                continue

            current_heading = detect_section_heading(text, current_heading)
            pages.append(
                ExtractedPage(
                    page_number=idx + 1,
                    text=text,
                    section_heading=current_heading,
                )
            )

        if not pages:
            if saw_images_without_text:
                raise DocumentExtractionError(
                    "No text could be extracted from scanned PDF pages."
                )
            raise DocumentExtractionError(
                "The uploaded PDF contains no extractable text (all pages are empty)."
            )

        return pages, total_pages
    finally:
        doc.close()


def extract_txt_pages(file_path: Path, chars_per_page: int = 2400) -> tuple[List[ExtractedPage], int]:
    """Extract text from a TXT file and segment into logical pages for citation tracking."""
    raw = file_path.read_bytes()
    text = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if text is None or not text.strip():
        raise DocumentExtractionError("The uploaded text file is empty or unreadable.")

    # Respect explicit page markers like "--- Page 2 ---" or form-feeds if present
    if "\f" in text:
        raw_segments = [seg.strip() for seg in text.split("\f") if seg.strip()]
    else:
        page_marker_split = re.split(r"(?im)^\s*---\s*page\s+\d+\s*---\s*$", text)
        if len(page_marker_split) > 1:
            raw_segments = [seg.strip() for seg in page_marker_split if seg.strip()]
        else:
            raw_segments = []
            paragraphs = text.split("\n\n")
            buf = ""
            for para in paragraphs:
                para = para.strip()
                if not para:
                    continue
                if buf and len(buf) + len(para) + 2 > chars_per_page:
                    raw_segments.append(buf)
                    buf = para
                else:
                    buf = f"{buf}\n\n{para}".strip() if buf else para
            if buf:
                raw_segments.append(buf)

    if not raw_segments:
        raise DocumentExtractionError("The uploaded text file contains no usable text.")

    pages: List[ExtractedPage] = []
    current_heading = "Overview"
    for idx, seg in enumerate(raw_segments, start=1):
        current_heading = detect_section_heading(seg, current_heading)
        pages.append(
            ExtractedPage(
                page_number=idx,
                text=seg,
                section_heading=current_heading,
            )
        )

    return pages, len(pages)


def extract_document(file_path: Path) -> tuple[List[ExtractedPage], int]:
    """Dispatch document extraction based on file extension."""
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        return extract_pdf_pages(file_path)
    if ext == ".txt":
        return extract_txt_pages(file_path)
    raise DocumentExtractionError(f"Unsupported extension: {ext}")
