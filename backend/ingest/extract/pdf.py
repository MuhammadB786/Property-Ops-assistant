"""Text PDFs -> Blocks, keeping the page number of every block.

A PDF has no real "headings" or "paragraphs" inside it: it only says "draw
these letters at this spot in this font". So we rebuild the structure from
clues:

- Headings are lines in a bigger font than the body text, or short lines
  that are entirely bold.
- Paragraphs are runs of lines with small gaps between them. A paragraph that
  doesn't end in . ! ? at the bottom of a page carries on to the next page.
- List items start with a bullet or number; indented lines after one belong
  to it.
- Tables with ruled lines are found by pdfplumber and kept whole.
- Running headers and footers (the same text at the top or bottom of most
  pages, like "Page 3 of 8") are dropped so they don't pollute search.

Scanned PDFs are pictures of pages with no text in them. If fewer than half
the pages have text, the file is flagged needs_ocr instead of being chunked.
"""

import re
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

from ..blocks import Block, ExtractedDocument
from .common import clean, list_item_text, looks_like_heading, table_text

# A page with fewer characters than this counts as having no text.
MIN_PAGE_CHARS = 25
# Top and bottom slice of the page where running headers/footers live.
MARGIN = 0.08
PAGE_NUMBER = re.compile(r"^(page\s*)?#(\s*(of|/)\s*#)?$")
SENTENCE_END = (".", "!", "?", ":", '"', "”")


@dataclass
class _Line:
    text: str
    size: float
    bold: bool
    top: float
    bottom: float
    x0: float
    page: int


def _is_bold(fontname: str) -> bool:
    name = fontname.lower()
    return any(word in name for word in ("bold", "black", "heavy", "semibold"))


def _read_pages(pdf) -> tuple[list[list[tuple[float, object]]], list[int], list[float]]:
    """Each page as a list of (top, _Line or table text), in reading order."""
    pages, empty, heights = [], [], []
    for number, page in enumerate(pdf.pages, start=1):
        heights.append(page.height)
        items: list[tuple[float, object]] = []
        tables = page.find_tables()
        boxes = [t.bbox for t in tables]
        for table in tables:
            text = table_text(table.extract())
            if text:
                items.append((table.bbox[1], text))

        for raw in page.extract_text_lines(return_chars=True, strip=True):
            mid_x = (raw["x0"] + raw["x1"]) / 2
            mid_y = (raw["top"] + raw["bottom"]) / 2
            if any(x0 <= mid_x <= x1 and top <= mid_y <= bottom for x0, top, x1, bottom in boxes):
                continue  # already part of a table
            chars = [c for c in raw["chars"] if c["text"].strip()]
            text = clean(raw["text"])
            if not chars or not text:
                continue
            items.append(
                (
                    raw["top"],
                    _Line(
                        text=text,
                        size=round(statistics.median(c["size"] for c in chars), 1),
                        bold=sum(_is_bold(c["fontname"]) for c in chars) >= 0.8 * len(chars),
                        top=raw["top"],
                        bottom=raw["bottom"],
                        x0=raw["x0"],
                        page=number,
                    ),
                )
            )
        items.sort(key=lambda item: item[0])
        chars_on_page = sum(len(i[1].text) if isinstance(i[1], _Line) else len(i[1]) for i in items)
        if chars_on_page < MIN_PAGE_CHARS:
            empty.append(number)
        pages.append(items)
    return pages, empty, heights


def _body_size(lines: list[_Line]) -> float:
    """The font size most of the text is written in."""
    weights = Counter()
    for line in lines:
        weights[line.size] += len(line.text)
    return weights.most_common(1)[0][0] if weights else 10.0


def _drop_headers_and_footers(pages, heights, body: float) -> None:
    """Remove running headers and footers from the top and bottom margins:
    lines repeated on most pages, page numbers, and small print (which is
    how a one-page document's header and footer are spotted)."""

    def key(line: _Line) -> str:
        return re.sub(r"\d+", "#", line.text.lower())

    def in_margin(line: _Line) -> bool:
        h = heights[line.page - 1]
        return line.top < h * MARGIN or line.bottom > h * (1 - MARGIN)

    seen = Counter()
    for items in pages:
        keys = {key(i) for _, i in items if isinstance(i, _Line) and in_margin(i)}
        seen.update(keys)
    repeat_at = max(2, len(pages) // 2)

    def is_furniture(line: _Line) -> bool:
        return in_margin(line) and (
            seen[key(line)] >= repeat_at or PAGE_NUMBER.match(key(line)) or line.size < body - 1
        )

    for items in pages:
        items[:] = [(top, i) for top, i in items if not (isinstance(i, _Line) and is_furniture(i))]


def extract_pdf(path: Path) -> ExtractedDocument:
    with pdfplumber.open(path) as pdf:
        meta_title = clean((pdf.metadata or {}).get("Title") or "") or None
        pages, empty, heights = _read_pages(pdf)
    page_count = len(pages)

    if page_count == 0 or len(empty) * 2 > page_count:
        return ExtractedDocument(
            blocks=[],
            page_count=page_count,
            title=meta_title,
            needs_ocr=True,
            empty_pages=empty,
            warnings=[f"{len(empty)} of {page_count} pages have no text: looks scanned, needs OCR"],
        )

    body = _body_size([i for items in pages for _, i in items if isinstance(i, _Line)])
    _drop_headers_and_footers(pages, heights, body)
    lines = [i for items in pages for _, i in items if isinstance(i, _Line)]
    heading_sizes = sorted(
        {l.size for l in lines if l.size >= body + 1 and looks_like_heading(l.text)}, reverse=True
    )

    def heading_level(line: _Line) -> int | None:
        if not looks_like_heading(line.text) or len(line.text.split()) > 12:
            return None
        if line.size in heading_sizes:
            return heading_sizes.index(line.size) + 1
        if line.bold and line.size >= body - 0.5 and list_item_text(line.text) is None:
            return len(heading_sizes) + 1
        return None

    blocks: list[Block] = []
    para: list[_Line] = []
    items: list[list[_Line]] = []  # list items, each a list of lines

    def join(group: list[_Line]) -> str:
        text = ""
        for line in group:
            if text.endswith("-") and line.text[:1].islower():
                text = text[:-1] + line.text  # "main-" + "tenance"
            else:
                text = f"{text} {line.text}" if text else line.text
        return text

    def flush() -> None:
        nonlocal para, items
        if para:
            blocks.append(Block("paragraph", join(para), page_start=para[0].page, page_end=para[-1].page))
            para = []
        if items:
            text = "\n".join(join(item) for item in items)
            blocks.append(Block("list", text, page_start=items[0][0].page, page_end=items[-1][-1].page))
            items = []

    title = meta_title
    for page_number, page_items in enumerate(pages, start=1):
        for _, item in page_items:
            if not isinstance(item, _Line):  # a table
                flush()
                blocks.append(Block("table", item, page_start=page_number))
                continue
            line = item
            level = heading_level(line)
            if level is not None:
                flush()
                if title is None and not blocks and line.page == 1 and level == 1:
                    title = line.text
                blocks.append(Block("heading", line.text, level=level, page_start=line.page))
                continue

            bullet = list_item_text(line.text)
            if bullet is not None:
                if para:
                    flush()
                items.append([_Line(bullet, line.size, line.bold, line.top, line.bottom, line.x0, line.page)])
                continue
            if items:
                last = items[-1][-1]
                first = items[-1][0]
                same_page_close = line.page == last.page and line.top - last.bottom < line.size * 0.6
                if line.x0 > first.x0 + 2 and (same_page_close or line.page != last.page):
                    items[-1].append(line)  # wrapped text of the same item
                    continue
                flush()

            if para:
                prev = para[-1]
                if line.page == prev.page:
                    continues = line.top - prev.bottom < line.size * 0.6
                else:  # carries over a page break unless the sentence ended
                    continues = not prev.text.endswith(SENTENCE_END)
                if not continues:
                    flush()
            para.append(line)
    flush()

    warnings = []
    if empty:
        warnings.append(f"pages with no text (skipped): {', '.join(map(str, empty))}")
    return ExtractedDocument(
        blocks=blocks, page_count=page_count, title=title, empty_pages=empty, warnings=warnings
    )
