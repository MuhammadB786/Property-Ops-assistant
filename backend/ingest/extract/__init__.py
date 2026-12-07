"""Pick the right extractor for a file, by its extension."""

from pathlib import Path

from ..blocks import ExtractedDocument
from .docx import extract_docx
from .pdf import extract_pdf
from .text import extract_markdown, extract_text

MIME_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".txt": "text/plain",
}

_EXTRACTORS = {
    ".pdf": extract_pdf,
    ".docx": extract_docx,
    ".md": extract_markdown,
    ".markdown": extract_markdown,
    ".txt": extract_text,
}


class UnsupportedFile(ValueError):
    pass


def extract(path: Path) -> ExtractedDocument:
    ext = path.suffix.lower()
    if ext == ".doc":
        raise UnsupportedFile(f"{path.name}: old .doc format. Open it in Word and Save As .docx.")
    if ext not in _EXTRACTORS:
        raise UnsupportedFile(f"{path.name}: unsupported file type. Use PDF, .docx, .md or .txt.")
    return _EXTRACTORS[ext](path)
