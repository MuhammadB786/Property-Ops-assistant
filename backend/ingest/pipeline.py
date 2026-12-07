"""The whole ingestion pipeline for one file.

    file -> hash -> duplicate check -> extract text with pages -> chunk by
    section -> embed -> upload original to Storage -> save document + chunks
    (one transaction, which also retires the old version)

Runs server side with the Supabase SECRET key, because it writes to Storage
and calls public.ingest_document, which logged-in users can't call directly.
"""

import hashlib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .blocks import ExtractedDocument
from .chunking import Chunk, chunk_blocks
from .embedding import Embedder
from .extract import MIME_TYPES, extract

BUCKET = "documents"
DOC_TYPES = ("policy", "procedure", "form", "lease", "other")
AUDIENCES = ("tenant", "staff", "vendor")
ROLES = ("staff", "manager", "admin")


@dataclass
class DocumentMeta:
    """What the uploader tells us about the file (the upload form, later)."""

    doc_type: str
    audience: str
    title: str | None = None  # defaults to the title inside the file, then the file name
    property: str | None = None  # property name or id; None = company-wide
    min_role: str = "staff"
    effective_date: date | None = None

    def __post_init__(self) -> None:
        if self.doc_type not in DOC_TYPES:
            raise ValueError(f"doc type must be one of {', '.join(DOC_TYPES)}")
        if self.audience not in AUDIENCES:
            raise ValueError(f"audience must be one of {', '.join(AUDIENCES)}")
        if self.min_role not in ROLES:
            raise ValueError(f"min role must be one of {', '.join(ROLES)}")


@dataclass
class Prepared:
    """A file read, chunked and embedded, not yet saved."""

    path: Path
    file_hash: str
    mime_type: str
    title: str
    extracted: ExtractedDocument
    chunks: list[Chunk]
    embeddings: list[list[float]] = field(default_factory=list)


@dataclass
class IngestResult:
    status: str  # "added", "duplicate" or "needs_ocr"
    title: str
    version: int | None = None
    document_id: str | None = None
    replaced: str | None = None  # id of the version this one retired
    chunks: int = 0
    pages: int | None = None
    warnings: list[str] = field(default_factory=list)


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def title_from_filename(path: Path) -> str:
    name = path.stem.replace("_", " ").replace("-", " ").strip()
    return name[:1].upper() + name[1:]


def prepare(path: Path, meta: DocumentMeta, embedder: Embedder, with_embeddings: bool = True) -> Prepared:
    """Everything that doesn't touch the database."""
    data = path.read_bytes()
    extracted = extract(path)
    title = (meta.title or extracted.title or title_from_filename(path)).strip()
    chunks = (
        []
        if extracted.needs_ocr
        else chunk_blocks(extracted.blocks, title, embedder.count_tokens)
    )
    if not extracted.needs_ocr and not chunks:
        raise ValueError(f"{path.name}: no text found in the file")
    prepared = Prepared(
        path=path,
        file_hash=file_hash(data),
        mime_type=MIME_TYPES[path.suffix.lower()],
        title=title,
        extracted=extracted,
        chunks=chunks,
    )
    if with_embeddings and chunks:
        prepared.embeddings = embedder.embed([c.embed_text for c in chunks])
    return prepared


def resolve_property(client, name_or_id: str | None) -> str | None:
    if not name_or_id:
        return None
    rows = client.table("properties").select("id, name").execute().data
    for row in rows:
        if name_or_id in (row["id"], row["name"]) or name_or_id.lower() == row["name"].lower():
            return row["id"]
    names = ", ".join(sorted(r["name"] for r in rows))
    raise ValueError(f"no property called {name_or_id!r}. Known properties: {names}")


def find_duplicate(client, digest: str) -> dict | None:
    rows = (
        client.table("documents").select("id, title, version").eq("file_hash", digest).execute().data
    )
    return rows[0] if rows else None


def ingest_file(
    client, path: Path, meta: DocumentMeta, embedder: Embedder, uploaded_by: str | None = None
) -> IngestResult:
    """uploaded_by: the profile id of the person who uploaded it (web app)."""
    digest = file_hash(path.read_bytes())
    existing = find_duplicate(client, digest)
    if existing:
        return IngestResult(
            "duplicate", existing["title"], version=existing["version"], document_id=existing["id"]
        )
    property_id = resolve_property(client, meta.property)

    prepared = prepare(path, meta, embedder)
    extracted = prepared.extracted
    status = "needs_ocr" if extracted.needs_ocr else "ready"

    # Content-addressed name: the same bytes always get the same path.
    storage_path = f"{property_id or 'company'}/{digest}{path.suffix.lower()}"
    bucket = client.storage.from_(BUCKET)
    bucket.upload(
        storage_path,
        path.read_bytes(),
        file_options={"content-type": prepared.mime_type, "upsert": "true"},
    )

    document = {
        "title": prepared.title,
        "doc_type": meta.doc_type,
        "audience": meta.audience,
        "property_id": property_id,
        "min_role": meta.min_role,
        "effective_date": meta.effective_date.isoformat() if meta.effective_date else None,
        "storage_path": storage_path,
        "file_hash": digest,
        "mime_type": prepared.mime_type,
        "page_count": extracted.page_count,
        "status": status,
        "uploaded_by": uploaded_by,
    }
    chunks = [
        {
            "chunk_index": c.chunk_index,
            "section_path": c.section_path,
            "page_start": c.page_start,
            "page_end": c.page_end,
            "content": c.content,
            "token_count": c.token_count,
            "embedding": vector,
        }
        for c, vector in zip(prepared.chunks, prepared.embeddings, strict=True)
    ]
    try:
        saved = client.rpc("ingest_document", {"p_document": document, "p_chunks": chunks}).execute().data
    except Exception:
        # Nothing points at the file we just uploaded; don't leave it behind.
        bucket.remove([storage_path])
        raise

    if saved.get("duplicate_of"):  # someone uploaded the same file a moment ago
        return IngestResult("duplicate", saved["title"], version=saved["version"], document_id=saved["duplicate_of"])
    return IngestResult(
        status="added" if status == "ready" else "needs_ocr",
        title=prepared.title,
        version=saved["version"],
        document_id=saved["document_id"],
        replaced=saved.get("replaced"),
        chunks=saved["chunks"],
        pages=extracted.page_count,
        warnings=extracted.warnings,
    )
