"""Build the fictional Northstar files in seed/documents/ from seed/source/*.md.

The Markdown files in seed/source/ are the text everyone edits. This script
turns each one into the format listed in seed/documents/manifest.yaml (PDF,
Word, Markdown or plain text), so ingestion is tested on real file formats.
The PDFs get a running header and footer on every page, like real company
documents, which the extractor has to strip out.

    uv run scripts/make_seed_docs.py

Only needed after editing a file in seed/source/. The generated files are
committed, so you don't have to run this to load the seed data.
"""

import re
import shutil
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

import docx
import yaml
from docx.enum.text import WD_BREAK
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "seed" / "source"
OUT = ROOT / "seed" / "documents"
COMPANY = "Northstar Property Management"
DISCLAIMER = "Fictional company and document, for demonstration only"
# Fixed timestamp so rebuilding unchanged sources gives byte-identical files
# (the file hash decides whether an upload is a duplicate).
FIXED_TIME = datetime(2026, 1, 1)


def parse(markdown: str) -> list[tuple[str, object]]:
    """Markdown -> [(kind, value)]: h1/h2/h3, p, ul, ol, table."""
    out: list[tuple[str, object]] = []
    lines = markdown.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line:
            i += 1
        elif m := re.match(r"^(#{1,3})\s+(.*)$", line):
            out.append((f"h{len(m.group(1))}", m.group(2)))
            i += 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                if not re.match(r"^\|[\s:|-]+\|$", lines[i].strip()):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append(("table", rows))
        elif re.match(r"^(- |\d+\. )", line):
            kind = "ol" if line[0].isdigit() else "ul"
            items = []
            while i < len(lines) and re.match(r"^(- |\d+\. )", lines[i]):
                items.append(re.sub(r"^(- |\d+\. )", "", lines[i]).strip())
                i += 1
            out.append((kind, items))
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not re.match(r"^(#|\||- |\d+\. )", lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(("p", " ".join(para)))
    return out


def inline_pdf(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(text))


def plain(text: str) -> str:
    return text.replace("**", "")


def make_pdf(items, title: str, path: Path) -> None:
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=13, spaceAfter=6)
    cell = ParagraphStyle("cell", parent=body, fontSize=9, leading=11, spaceAfter=0)
    head_cell = ParagraphStyle("headcell", parent=cell, fontName="Helvetica-Bold")
    styles = {
        "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=20, leading=24, spaceAfter=12),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=14, leading=18, spaceBefore=10, spaceAfter=6),
        "h3": ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=11.5, leading=15, spaceBefore=6, spaceAfter=4),
    }

    story = []
    for kind, value in items:
        if kind in styles:
            story.append(Paragraph(inline_pdf(value), styles[kind]))
        elif kind == "p":
            story.append(Paragraph(inline_pdf(value), body))
        elif kind in ("ul", "ol"):
            story.append(
                ListFlowable(
                    [ListItem(Paragraph(inline_pdf(v), body), leftIndent=14) for v in value],
                    bulletType="1" if kind == "ol" else "bullet",
                    start="1" if kind == "ol" else "•",
                    leftIndent=14,
                    bulletFontSize=9,
                    bulletFormat="%s." if kind == "ol" else None,
                )
            )
        elif kind == "table":
            rows = [[Paragraph(inline_pdf(c), head_cell if r == 0 else cell) for c in row] for r, row in enumerate(value)]
            table = Table(rows, repeatRows=1, hAlign="LEFT", colWidths=[6.5 * inch / len(value[0])] * len(value[0]))
            table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            story += [table, Spacer(1, 8)]

    def decorate(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(LETTER[0] - inch, LETTER[1] - 0.5 * inch, COMPANY)
        canvas.drawString(inch, 0.5 * inch, f"{title} - {DISCLAIMER}")
        canvas.drawRightString(LETTER[0] - inch, 0.5 * inch, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(path), pagesize=LETTER, title=title, author=COMPANY, invariant=1,
        leftMargin=inch, rightMargin=inch, topMargin=0.9 * inch, bottomMargin=0.9 * inch,
    )
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)


def make_docx(items, title: str, path: Path) -> None:
    document = docx.Document()
    props = document.core_properties
    props.title, props.author, props.comments = title, COMPANY, DISCLAIMER
    props.created = props.modified = FIXED_TIME
    props.last_modified_by, props.revision = COMPANY, 1
    sections_seen = 0
    for kind, value in items:
        if kind == "h1":
            document.add_paragraph(plain(value), style="Title")
        elif kind == "h2":
            sections_seen += 1
            # A page break before every other main section, so the file has
            # several pages for the page-number logic to count.
            if sections_seen > 1 and sections_seen % 2 == 1:
                document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
            document.add_heading(plain(value), level=1)
        elif kind == "h3":
            document.add_heading(plain(value), level=2)
        elif kind == "p":
            document.add_paragraph(plain(value))
        elif kind in ("ul", "ol"):
            for v in value:
                document.add_paragraph(plain(v), style="List Number" if kind == "ol" else "List Bullet")
        elif kind == "table":
            table = document.add_table(rows=len(value), cols=len(value[0]))
            table.style = "Table Grid"
            for r, row in enumerate(value):
                for c, text in enumerate(row):
                    table.cell(r, c).text = plain(text)
                    if r == 0:
                        for run in table.cell(r, c).paragraphs[0].runs:
                            run.bold = True
    document.save(str(path))


def make_txt(items, path: Path) -> None:
    out = []
    for kind, value in items:
        if kind == "h1":
            out += [plain(value), "=" * len(value), ""]
        elif kind in ("h2", "h3"):
            out += [plain(value).upper(), ""]
        elif kind == "p":
            out += [plain(value), ""]
        elif kind in ("ul", "ol"):
            out += [f"{n}. {plain(v)}" if kind == "ol" else f"- {plain(v)}" for n, v in enumerate(value, 1)] + [""]
        elif kind == "table":
            out += [" | ".join(row) for row in value] + [""]
    path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    manifest = yaml.safe_load((OUT / "manifest.yaml").read_text(encoding="utf-8"))
    for entry in manifest["documents"]:
        target = OUT / entry["file"]
        source = SOURCE / (target.stem + ".md")
        items = parse(source.read_text(encoding="utf-8"))
        suffix = target.suffix.lower()
        if suffix == ".pdf":
            make_pdf(items, entry["title"], target)
        elif suffix == ".docx":
            make_docx(items, entry["title"], target)
        elif suffix == ".md":
            shutil.copyfile(source, target)
        elif suffix == ".txt":
            make_txt(items, target)
        print(f"wrote seed/documents/{target.name}")


if __name__ == "__main__":
    main()
