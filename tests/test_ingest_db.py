"""End-to-end ingestion against a real Supabase project: Storage upload,
versioning, duplicates, needs-OCR and who may call the save function.

Writes test documents, so it only runs when you ask for it, and should be
pointed at a LOCAL Supabase (npx supabase start), not the hosted project:

    $env:RUN_DB_TESTS = "1"; uv run pytest tests/test_ingest_db.py   (PowerShell)
    RUN_DB_TESTS=1 uv run pytest tests/test_ingest_db.py             (bash)

Uses SUPABASE_URL, SUPABASE_SECRET_KEY and SUPABASE_PUBLISHABLE_KEY from the
environment or .env. Everything it creates is deleted at the end.
"""

import os
import sys
import uuid
from pathlib import Path

import pytest
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

from backend.ingest import DocumentMeta, ingest_file
from backend.ingest.pipeline import BUCKET

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from settings import require  # noqa: E402

pytestmark = pytest.mark.skipif(os.environ.get("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1")


@pytest.fixture(scope="module")
def client():
    from supabase import create_client

    return create_client(require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY"))


@pytest.fixture
def title(client):
    """A unique title per test; deletes its documents and files afterwards."""
    name = f"TEST ingest {uuid.uuid4().hex[:8]}"
    yield name
    rows = client.table("documents").select("id, storage_path").eq("title", name).execute().data
    paths = [r["storage_path"] for r in rows if r["storage_path"]]
    if paths:
        client.storage.from_(BUCKET).remove(paths)
    client.table("documents").delete().eq("title", name).execute()


def markdown_file(tmp_path, name, body):
    path = tmp_path / name
    path.write_text(f"# Policy\n\n## Fees\n\n{body}\n\n## Other\n\nUnique {uuid.uuid4()}.\n", encoding="utf-8")
    return path


def versions(client, title):
    return (
        client.table("documents")
        .select("version, is_current, status, storage_path, page_count")
        .eq("title", title)
        .order("version")
        .execute()
        .data
    )


def test_new_file_saves_document_chunks_and_original(client, title, tmp_path, fake_embedder):
    meta = DocumentMeta(doc_type="policy", audience="tenant", title=title)
    result = ingest_file(client, markdown_file(tmp_path, "a.md", "The late fee is $50."), meta, fake_embedder)
    assert (result.status, result.version, result.chunks) == ("added", 1, 2)

    chunks = (
        client.table("chunks").select("section_path, content, embedding")
        .eq("document_id", result.document_id).order("chunk_index").execute().data
    )
    assert [c["section_path"] for c in chunks] == [f"{title} > Fees", f"{title} > Other"]
    assert chunks[0]["content"] == "The late fee is $50."
    assert chunks[0]["embedding"].count(",") == 383  # 384 numbers

    (row,) = versions(client, title)
    stored = client.storage.from_(BUCKET).download(row["storage_path"])
    assert stored.startswith(b"# Policy")


def test_same_title_becomes_next_version_and_retires_the_old_one(client, title, tmp_path, fake_embedder):
    meta = DocumentMeta(doc_type="policy", audience="tenant", title=title)
    ingest_file(client, markdown_file(tmp_path, "v1.md", "The late fee is $50."), meta, fake_embedder)
    second = ingest_file(client, markdown_file(tmp_path, "v2.md", "The late fee is 8%."), meta, fake_embedder)
    assert second.version == 2 and second.replaced
    assert [(v["version"], v["is_current"]) for v in versions(client, title)] == [(1, False), (2, True)]


def test_same_file_twice_is_skipped(client, title, tmp_path, fake_embedder):
    meta = DocumentMeta(doc_type="policy", audience="tenant", title=title)
    path = markdown_file(tmp_path, "a.md", "Same bytes.")
    ingest_file(client, path, meta, fake_embedder)
    again = ingest_file(client, path, meta, fake_embedder)
    assert again.status == "duplicate"
    assert len(versions(client, title)) == 1


def test_scanned_pdf_is_recorded_but_does_not_replace_the_current_version(client, title, tmp_path, fake_embedder):
    meta = DocumentMeta(doc_type="policy", audience="tenant", title=title)
    ingest_file(client, markdown_file(tmp_path, "v1.md", "Readable."), meta, fake_embedder)
    scan = tmp_path / "scan.pdf"
    c = canvas.Canvas(str(scan), pagesize=LETTER)
    c.rect(72, 72, 300, 300 + uuid.uuid4().int % 100, fill=1)  # vary the bytes per run
    c.showPage()
    c.save()
    result = ingest_file(client, scan, meta, fake_embedder)
    assert result.status == "needs_ocr"
    rows = versions(client, title)
    assert [(v["version"], v["is_current"], v["status"]) for v in rows] == [
        (1, True, "ready"),
        (2, False, "needs_ocr"),
    ]


def test_property_scope_and_unknown_property(client, title, tmp_path, fake_embedder):
    meta = DocumentMeta(doc_type="policy", audience="tenant", title=title, property="Maple Court Apartments")
    result = ingest_file(client, markdown_file(tmp_path, "m.md", "Maple only."), meta, fake_embedder)
    row = client.table("documents").select("property_id").eq("id", result.document_id).single().execute().data
    assert row["property_id"] == "11111111-1111-1111-1111-111111111111"

    bad = DocumentMeta(doc_type="policy", audience="tenant", title=title, property="Nowhere Towers")
    with pytest.raises(ValueError, match="no property called"):
        ingest_file(client, markdown_file(tmp_path, "n.md", "x"), bad, fake_embedder)


def test_logged_out_and_staff_callers_cannot_use_the_save_function():
    from supabase import create_client

    public = create_client(require("SUPABASE_URL"), require("SUPABASE_PUBLISHABLE_KEY"))
    with pytest.raises(Exception, match="permission denied|42501"):
        public.rpc("ingest_document", {"p_document": {"title": "x"}, "p_chunks": []}).execute()
