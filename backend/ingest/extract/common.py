"""Small text helpers shared by the extractors."""

import re

# A line that starts a list item: "- x", "* x", "• x", "1. x", "2) x", "a) x".
# "(cid:127)" is how pdfplumber shows a bullet glyph the PDF's font doesn't
# map to a real character, which is common.
LIST_ITEM = re.compile(r"^\s*(?:(?:[-*+•▪◦–]|\(?\d{1,2}[.)]|\(?[a-z][.)])\s+|\(cid:\d+\)\s*)(.+)$")

# A numbered heading such as "3. Emergencies" or "2.1 Water leaks".
NUMBERED_HEADING = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+([A-Z].{0,78})$")


def clean(text: str) -> str:
    """Collapse runs of spaces and strip the ends."""
    return re.sub(r"[ \t ]+", " ", text).strip()


def looks_like_heading(text: str) -> bool:
    """A short line that doesn't read like a sentence."""
    text = text.strip()
    return (
        0 < len(text) <= 80
        and not text.endswith((".", ",", ";", ":"))
        and any(ch.isalpha() for ch in text)
    )


def list_item_text(line: str) -> str | None:
    """If the line is a list item, the item as "- text" (bullets) or
    "2. text" (numbered steps keep their number); otherwise None."""
    m = LIST_ITEM.match(line)
    if not m:
        return None
    marker = line.strip().split()[0].strip("()")
    if marker[:1].isdigit() or (len(marker) == 2 and marker[0].isalpha() and marker[1] in ".)"):
        return f"{marker.rstrip('.)')}. {clean(m.group(1))}"
    return f"- {clean(m.group(1))}"


def table_text(rows: list[list[str | None]]) -> str:
    """Rows of cells -> one line per row, cells joined by ' | '. Empty rows are dropped."""
    lines = []
    for row in rows:
        cells = [clean((cell or "").replace("\n", " ")) for cell in row]
        if any(cells):
            lines.append(" | ".join(cells))
    return "\n".join(lines)
