"""Word (.docx) files -> Blocks.

Word files are easier than PDFs: headings, lists and tables are labelled.
- Headings: the "Heading 1/2/3..." styles. Short paragraphs that are entirely
  bold are also treated as headings, because many real documents fake
  headings that way.
- Lists: "List ..." styles, or any paragraph with Word numbering attached.
- Tables: kept whole, one row per line.

Page numbers are the hard part: a .docx file doesn't store pages, Word works
them out when it displays the file. But when Word saves, it leaves a marker
where each page started last time it laid the file out
(w:lastRenderedPageBreak). We count those. Files that weren't saved by Word
(for example made by a script) have no markers, so we fall back to counting
explicit page breaks. If there are neither, everything is page 1.
"""

from pathlib import Path

import docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from ..blocks import Block, ExtractedDocument
from .common import clean, looks_like_heading, table_text

BOLD_HEADING_LEVEL = 9  # below any real heading style


def _heading_level(par: Paragraph) -> int | None:
    style = (par.style.name if par.style is not None else "") or ""
    if style.lower().startswith("heading"):
        digits = "".join(ch for ch in style if ch.isdigit())
        return int(digits) if digits else 1
    text = par.text.strip()
    runs = [r for r in par.runs if r.text.strip()]
    if runs and all(r.bold for r in runs) and looks_like_heading(text) and len(text.split()) <= 12:
        return BOLD_HEADING_LEVEL
    return None


def _is_list(par: Paragraph) -> bool:
    style = (par.style.name if par.style is not None else "") or ""
    if "list" in style.lower():
        return True
    ppr = par._p.pPr
    return ppr is not None and ppr.numPr is not None


def _is_numbered(par: Paragraph) -> bool:
    style = (par.style.name if par.style is not None else "") or ""
    return "number" in style.lower()


def _page_breaks(par: Paragraph, use_rendered: bool) -> tuple[int, int]:
    """(breaks before the text starts, breaks inside or after it)."""
    p = par._p
    if use_rendered:
        markers = p.findall(".//" + qn("w:lastRenderedPageBreak"))
        if not markers:
            return 0, 0
        # A marker before any text means the paragraph starts on a new page.
        before = 0
        for node in p.iter():
            if node.tag == qn("w:lastRenderedPageBreak"):
                before += 1
            elif node.tag == qn("w:t") and (node.text or "").strip():
                break
        return before, len(markers) - before
    before = 1 if p.pPr is not None and p.pPr.find(qn("w:pageBreakBefore")) is not None else 0
    explicit = [br for br in p.findall(".//" + qn("w:br")) if br.get(qn("w:type")) == "page"]
    return before, len(explicit)


def _table_rows(table: Table) -> list[list[str]]:
    rows = []
    for row in table.rows:
        cells, seen = [], set()
        for cell in row.cells:
            if id(cell._tc) in seen:  # a merged cell shows up once per column it spans
                continue
            seen.add(id(cell._tc))
            cells.append(cell.text)
        rows.append(cells)
    return rows


def extract_docx(path: Path) -> ExtractedDocument:
    document = docx.Document(str(path))
    body = document.element.body
    use_rendered = body.find(".//" + qn("w:lastRenderedPageBreak")) is not None

    title = clean(document.core_properties.title or "") or None
    blocks: list[Block] = []
    list_lines: list[str] = []
    list_pages: list[int] = []
    numbered = 0
    page = 1

    def flush_list() -> None:
        nonlocal list_lines, list_pages, numbered
        if list_lines:
            blocks.append(Block("list", "\n".join(list_lines), page_start=list_pages[0], page_end=list_pages[-1]))
        list_lines, list_pages, numbered = [], [], 0

    for item in document.iter_inner_content():
        if isinstance(item, Table):
            flush_list()
            text = table_text(_table_rows(item))
            if text:
                blocks.append(Block("table", text, page_start=page))
            continue

        par = item
        before, after = _page_breaks(par, use_rendered)
        page += before
        text = clean(par.text)
        if text:
            style = (par.style.name if par.style is not None else "") or ""
            if style.lower() == "title":
                flush_list()
                title = title or text
                # Level 0: above "Heading 1". The chunker drops the title from
                # section paths, because every path already starts with it.
                blocks.append(Block("heading", text, level=0, page_start=page))
            elif (level := _heading_level(par)) is not None:
                flush_list()
                blocks.append(Block("heading", text, level=level, page_start=page))
            elif _is_list(par):
                if _is_numbered(par):
                    numbered += 1
                    list_lines.append(f"{numbered}. {text}")
                else:
                    list_lines.append(f"- {text}")
                list_pages.append(page)
            else:
                flush_list()
                blocks.append(Block("paragraph", text, page_start=page))
        page += after

    flush_list()
    return ExtractedDocument(blocks=blocks, page_count=page, title=title)
