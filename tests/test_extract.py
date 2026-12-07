"""Extraction from each file type, using the Northstar seed files plus a few
small files built on the spot for edge cases."""

import docx
from docx.oxml import OxmlElement
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

from backend.ingest.extract import UnsupportedFile, extract
from conftest import SEED

import pytest


def headings(doc):
    return [b.text for b in doc.blocks if b.kind == "heading"]


def all_text(doc):
    return "\n".join(b.text for b in doc.blocks)


# --- PDF -------------------------------------------------------------------

def test_pdf_pages_headings_and_title():
    doc = extract(SEED / "tenant-handbook.pdf")
    assert doc.page_count == 3
    assert doc.title == "Tenant handbook"
    assert "Damage and charge-backs" in headings(doc)
    assert "Drain clogs" in headings(doc)
    # "How charges are billed" sits at the top of page 3 in the generated file
    billed = next(b for b in doc.blocks if b.text == "How charges are billed")
    assert billed.page_start == 3


def test_pdf_running_header_and_footer_are_removed():
    text = all_text(extract(SEED / "tenant-handbook.pdf"))
    assert "Page 2" not in text
    assert "Fictional company and document" not in text
    assert "Northstar Property Management\n" not in text + "\n"


def test_pdf_lists_keep_bullets_and_step_numbers():
    doc = extract(SEED / "maintenance-and-emergency-procedure.pdf")
    steps = next(b for b in doc.blocks if b.kind == "list" and "shut off the water" in b.text)
    assert steps.text.startswith("1. Ask the tenant")
    assert "\n2. If water is coming through a ceiling" in steps.text
    bullets = next(b for b in extract(SEED / "tenant-handbook.pdf").blocks if b.kind == "list")
    assert bullets.text.startswith("- Office: (612) 555-0100")


def test_pdf_table_is_one_block_with_rows():
    doc = extract(SEED / "vendor-rates-and-contracts.pdf")
    table = next(b for b in doc.blocks if b.kind == "table")
    rows = table.text.split("\n")
    assert rows[0].startswith("Trade | Vendor | Standard rate")
    assert any(r.startswith("Plumbing | Lakeside Plumbing Co. | $125 per hour") for r in rows)
    assert len(rows) == 8  # header + 7 vendors


def test_scanned_pdf_is_flagged_needs_ocr(tmp_path):
    path = tmp_path / "scan.pdf"
    c = canvas.Canvas(str(path), pagesize=LETTER)
    for _ in range(2):  # two "scanned" pages: shapes only, no text layer
        c.rect(72, 72, 400, 600, fill=1)
        c.showPage()
    c.save()
    doc = extract(path)
    assert doc.needs_ocr
    assert doc.blocks == []
    assert doc.empty_pages == [1, 2]


# --- Word ------------------------------------------------------------------

def test_docx_headings_lists_tables_and_explicit_page_breaks():
    doc = extract(SEED / "work-order-lifecycle.docx")
    assert doc.title == "Work order lifecycle"
    assert headings(doc)[:3] == ["Work order lifecycle", "Statuses", "Review"]
    table = next(b for b in doc.blocks if b.kind == "table")
    assert table.text.split("\n")[0] == "Status | Meaning | Who sets it"
    steps = next(b for b in doc.blocks if b.kind == "list" and "unit and tenant" in b.text)
    assert steps.text.startswith("1. The unit and tenant are correct.")
    # The generator puts a page break before every other main section.
    overdue = next(b for b in doc.blocks if b.text == "Overdue work orders")
    assert overdue.page_start == 3
    assert doc.page_count == 3


def test_docx_bold_paragraphs_count_as_headings(tmp_path):
    d = docx.Document()
    d.add_paragraph().add_run("Quiet hours").bold = True
    d.add_paragraph("Quiet hours are 10 p.m. to 8 a.m.")
    path = tmp_path / "bold.docx"
    d.save(str(path))
    doc = extract(path)
    assert [b.kind for b in doc.blocks] == ["heading", "paragraph"]


def test_docx_uses_words_own_page_markers_when_present(tmp_path):
    d = docx.Document()
    d.add_paragraph("Page one text.")
    p = d.add_paragraph()
    # What Word writes when it saves: a marker where page 2 started.
    p.add_run()._r.append(OxmlElement("w:lastRenderedPageBreak"))
    p.add_run("Page two text.")
    # An explicit page break is ignored when Word's markers exist, because
    # Word also puts a marker after it and we'd count the break twice.
    d.add_paragraph().add_run().add_break()
    path = tmp_path / "rendered.docx"
    d.save(str(path))
    doc = extract(path)
    pages = {b.text: b.page_start for b in doc.blocks}
    assert pages == {"Page one text.": 1, "Page two text.": 2}


# --- Markdown and text -------------------------------------------------------

def test_markdown_structure_without_pages():
    doc = extract(SEED / "riverside-parking-rules.md")
    assert doc.title == "Riverside parking rules"
    assert doc.page_count is None
    guest = next(b for b in doc.blocks if b.kind == "list" and "guest spaces" in b.text)
    assert "**" not in guest.text
    assert all(b.page_start is None for b in doc.blocks)


def test_plain_text_headings_from_underlines_and_capitals():
    doc = extract(SEED / "riverside-vendor-key-access.txt")
    assert doc.title == "Riverside vendor key access"
    assert [b.level for b in doc.blocks if b.kind == "heading"][:2] == [1, 2]
    assert "KEY LOG" in headings(doc)


def test_old_word_format_is_refused(tmp_path):
    path = tmp_path / "old.doc"
    path.write_bytes(b"not really")
    with pytest.raises(UnsupportedFile, match="Save As .docx"):
        extract(path)


@pytest.mark.parametrize("path", sorted(SEED.glob("*.*")), ids=lambda p: p.name)
def test_every_seed_file_extracts(path):
    if path.name == "manifest.yaml":
        pytest.skip("not a document")
    doc = extract(path)
    assert not doc.needs_ocr
    assert len(doc.blocks) >= 5
    assert "(cid:" not in all_text(doc)


def test_one_page_pdf_header_and_footer_are_removed():
    doc = extract(SEED / "rent-and-late-fee-policy-2026.pdf")
    assert doc.page_count == 1
    assert doc.blocks[0].kind == "heading" and doc.blocks[0].text == "Rent and late fee policy"
    text = all_text(doc)
    assert "Northstar Property Management" not in text
    assert "Page 1" not in text
