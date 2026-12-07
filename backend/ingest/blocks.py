"""The common shape every extractor produces.

PDF, Word, Markdown and plain text all look different on the inside. Each
extractor turns its file into the same simple list of Blocks, so the chunker
only has to understand one format.
"""

from dataclasses import dataclass, field


@dataclass
class Block:
    """One piece of a document, in reading order.

    kind:   "heading", "paragraph", "list" or "table".
    text:   the text. Lists are one "- item" per line; tables are one row per
            line with cells separated by " | " (first line is the header row).
    level:  for headings only: 1 is the biggest heading, 2 the next, ...
    page_start / page_end: 1-based page numbers, or None when the format has
            no pages (Markdown, plain text).
    """

    kind: str
    text: str
    level: int = 0
    page_start: int | None = None
    page_end: int | None = None

    def __post_init__(self) -> None:
        if self.page_end is None:
            self.page_end = self.page_start


@dataclass
class ExtractedDocument:
    blocks: list[Block]
    page_count: int | None = None
    # A title found inside the file (PDF metadata, Word "Title" style, a
    # Markdown "# " line). Used when the uploader doesn't give one.
    title: str | None = None
    # True for scanned PDFs: pages are pictures with no text to extract.
    needs_ocr: bool = False
    # Pages that had no extractable text (maybe a scanned page or a diagram).
    empty_pages: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
