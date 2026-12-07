"""Markdown and plain text -> Blocks. These formats have no pages.

Markdown: "#" lines are headings, "-"/"1." lines are list items, "|" lines are
table rows, blank lines separate paragraphs.

Plain text: same idea, with these heading clues:
- a line underlined with ==== (level 1, usually the title) or ---- (level 2),
- a short line in CAPITALS ("EMERGENCIES", level 2),
- a numbered line like "2.1 Water leaks" (level 2 for "2", 3 for "2.1").
"""

import re
from pathlib import Path

from ..blocks import Block, ExtractedDocument
from .common import NUMBERED_HEADING, clean, list_item_text, looks_like_heading

ATX_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
UNDERLINE = re.compile(r"^(=+|-+)\s*$")
TABLE_DIVIDER = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _read(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252"):  # cp1252: older Windows files
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _strip_markdown(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # [label](link) -> label
    return text.replace("`", "")


def _blocks_from_lines(lines: list[str], markdown: bool) -> tuple[list[Block], str | None]:
    blocks: list[Block] = []
    title = None
    para: list[str] = []
    items: list[str] = []
    rows: list[str] = []

    def flush() -> None:
        nonlocal para, items, rows
        if para:
            blocks.append(Block("paragraph", clean(" ".join(para))))
        if items:
            blocks.append(Block("list", "\n".join(items)))
        if rows:
            blocks.append(Block("table", "\n".join(rows)))
        para, items, rows = [], [], []

    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        i += 1
        if not stripped:
            flush()
            continue

        heading = None
        if markdown and (m := ATX_HEADING.match(stripped)):
            heading = (len(m.group(1)), _strip_markdown(m.group(2)))
        elif nxt and UNDERLINE.match(nxt) and not para and looks_like_heading(stripped):
            heading = (1 if nxt.startswith("=") else 2, stripped)
            i += 1  # skip the underline
        elif not markdown and not para and (m := NUMBERED_HEADING.match(stripped)) and looks_like_heading(stripped):
            heading = (m.group(1).count(".") + 2, stripped)
        elif (
            not markdown
            and not para
            and stripped.upper() == stripped
            and looks_like_heading(stripped)
            and len(stripped.split()) <= 8
        ):
            heading = (2, stripped)
        if heading:
            flush()
            level, text = heading
            if title is None and level == 1:
                title = text
            blocks.append(Block("heading", clean(text), level=level))
            continue

        if stripped.startswith("|"):
            if items or para:
                flush()
            if not TABLE_DIVIDER.match(stripped):
                cells = [clean(_strip_markdown(c)) for c in stripped.strip("|").split("|")]
                rows.append(" | ".join(cells))
            continue
        if (bullet := list_item_text(stripped)) is not None:
            if para or rows:
                flush()
            items.append(_strip_markdown(bullet) if markdown else bullet)
            continue
        if items and line[:1].isspace():
            items[-1] += " " + clean(stripped)  # wrapped list item
            continue
        if items or rows:
            flush()
        para.append(_strip_markdown(stripped) if markdown else stripped)

    flush()
    return blocks, title


def extract_markdown(path: Path) -> ExtractedDocument:
    blocks, title = _blocks_from_lines(_read(path).splitlines(), markdown=True)
    return ExtractedDocument(blocks=blocks, title=title)


def extract_text(path: Path) -> ExtractedDocument:
    blocks, title = _blocks_from_lines(_read(path).splitlines(), markdown=False)
    return ExtractedDocument(blocks=blocks, title=title)
