"""Phase 6: the web app's API (FastAPI).

Run it on your computer with:

    uv run uvicorn backend.api.app:app --reload --port 8000

and open http://localhost:8000/docs to try each endpoint by hand.

How logging in works
--------------------
The web app logs people in with Supabase Auth (in the browser, publishable
key). Every request to this API carries that person's access token:

    Authorization: Bearer <token>

For each request the API makes a Supabase client that acts AS THAT PERSON
(publishable key + their token). So reading documents, searching and
downloading all go through row-level security from phase 1: the API can
only see what the person may see, and needs no permission code of its own.

The one exception is saving an upload. public.ingest_document (phase 2) is
only callable with the secret key, because it writes Storage and versions
in one go. So the API first asks the database, as the person, "may you add
this document?" (public.can_upload_document, the phase 1 rule), and only
then saves it with the secret key, stamped with the person's id.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
import threading
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client, ClientOptions, create_client

from backend.ingest import DocumentMeta, ingest_file
from backend.ingest.embedding import EdgeEmbedder, Embedder, EmbeddingError, embedder_kind
from backend.ingest.extract import MIME_TYPES
from backend.ingest.pipeline import AUDIENCES, BUCKET, DOC_TYPES, ROLES
from backend.search import search as run_search

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")
log = logging.getLogger("property-ops.api")

# Supabase's free plan allows 50 MB per file, but a Vercel function accepts at
# most 4.5 MB per request, so uploads through the hosted API stop at 4 MB.
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_MB") or ("4" if os.environ.get("VERCEL") else "20")) * 1024 * 1024
ALLOWED_SUFFIXES = sorted(MIME_TYPES)  # .docx .md .pdf .txt


# ---------------------------------------------------------------------------
# Settings and shared objects
# ---------------------------------------------------------------------------
def setting(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


class Settings:
    def __init__(self) -> None:
        self.url = setting("SUPABASE_URL")
        self.publishable_key = setting("SUPABASE_PUBLISHABLE_KEY")
        self.secret_key = setting("SUPABASE_SECRET_KEY")
        # Where the web app runs, so the browser may call this API.
        self.web_origins = [
            o.strip()
            for o in setting("WEB_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
            if o.strip()
        ]
        missing = [
            name
            for name, value in [
                ("SUPABASE_URL", self.url),
                ("SUPABASE_PUBLISHABLE_KEY", self.publishable_key),
                ("SUPABASE_SECRET_KEY", self.secret_key),
            ]
            if not value
        ]
        if missing:
            raise RuntimeError(f"Missing in .env: {', '.join(missing)}. See web/README.md.")


settings = Settings()

# gte-small. Phase 7 default (EMBEDDER=edge): the Supabase edge function
# "embed" runs it, called with the person's own token, so this API needs no
# PyTorch and fits in a Vercel function. EMBEDDER=local loads the model here
# once (a few seconds); one upload or search embeds at a time then, because
# the model isn't built for parallel calls.
embedder = Embedder() if embedder_kind() == "local" else None
embed_lock = threading.Lock()


class LockedEmbedder:
    """The shared local model, one caller at a time."""

    def count_tokens(self, text: str) -> int:
        with embed_lock:
            return embedder.count_tokens(text)

    def embed(self, texts: list[str]) -> list[list[float]]:
        with embed_lock:
            return embedder.embed(texts)


locked_embedder = LockedEmbedder()


def embedder_for(caller: "Caller"):
    if embedder is not None:
        return locked_embedder
    return EdgeEmbedder(settings.url, settings.publishable_key, caller.token)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if embedder is not None and setting("API_SKIP_MODEL_WARMUP") != "1":
        log.info("Loading gte-small...")
        locked_embedder.embed(["warm up"])
    yield


app = FastAPI(title="Property ops assistant API", version="0.8.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.web_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


# ---------------------------------------------------------------------------
# Who is calling?
# ---------------------------------------------------------------------------
bearer = HTTPBearer(auto_error=False)


class Caller:
    def __init__(self, token: str, user_id: str, email: str, profile: dict, client: Client):
        self.token = token
        self.user_id = user_id
        self.email = email
        self.profile = profile
        self.client = client  # acts as this person: RLS applies

    @property
    def role(self) -> str:
        return self.profile["role"]


def client_for_token(token: str) -> Client:
    return create_client(
        settings.url,
        settings.publishable_key,
        options=ClientOptions(
            headers={"Authorization": f"Bearer {token}"},
            auto_refresh_token=False,
            persist_session=False,
        ),
    )


def secret_client() -> Client:
    """Bypasses row-level security. Only used to save an upload that the
    database already said this person may add."""
    return create_client(settings.url, settings.secret_key)


def current_caller(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Caller:
    if creds is None:
        raise HTTPException(401, "Please log in.")
    token = creds.credentials
    client = client_for_token(token)
    try:
        user = client.auth.get_user(token).user
    except Exception:
        user = None
    if user is None:
        raise HTTPException(401, "Your login has expired. Please log in again.")
    rows = (
        client.table("profiles")
        .select("id, email, full_name, role, is_active")
        .eq("id", user.id)
        .execute()
        .data
    )
    if not rows or not rows[0]["is_active"]:
        raise HTTPException(
            403, "Your login isn't switched on yet. Ask an admin to activate it."
        )
    return Caller(token, user.id, user.email or rows[0]["email"], rows[0], client)


CallerDep = Annotated[Caller, Depends(current_caller)]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/me")
def me(caller: CallerDep) -> dict:
    properties = caller.client.table("properties").select("id, name").order("name").execute().data
    return {
        "id": caller.user_id,
        "email": caller.email,
        "full_name": caller.profile.get("full_name"),
        "role": caller.role,
        "properties": properties,
        # Managers and admins may upload (phase 1 rule); staff read and search.
        "can_upload": caller.role in ("manager", "admin"),
        "can_upload_company_wide": caller.role == "admin",
    }


@app.get("/api/options")
def options(caller: CallerDep) -> dict:
    """Choices for the upload form."""
    return {
        "doc_types": list(DOC_TYPES),
        "audiences": list(AUDIENCES),
        "roles": list(ROLES),
        "file_types": ALLOWED_SUFFIXES,
        "max_upload_mb": MAX_UPLOAD_BYTES // (1024 * 1024),
    }


@app.get("/api/documents")
def list_documents(
    caller: CallerDep,
    include_old: bool = False,
    property_id: str | None = None,
) -> dict:
    """The document library: every document this person may read."""
    query = caller.client.table("documents").select(
        "id, title, doc_type, audience, min_role, version, is_current, effective_date,"
        " status, mime_type, page_count, created_at, property_id,"
        " properties(name), chunks(count)"
    )
    if not include_old:
        query = query.eq("is_current", True)
    if property_id == "company":
        query = query.is_("property_id", "null")
    elif property_id:
        query = query.eq("property_id", property_id)
    rows = query.order("title").order("version", desc=True).execute().data
    documents = []
    for r in rows:
        prop = r.pop("properties", None)
        chunks = r.pop("chunks", None) or [{"count": 0}]
        documents.append(
            {
                **r,
                "property_name": prop["name"] if prop else None,
                "chunk_count": chunks[0]["count"],
            }
        )
    return {"documents": documents}


@app.get("/api/documents/{document_id}/file")
def document_file(document_id: str, caller: CallerDep) -> dict:
    """A download link for the original file, valid for 5 minutes."""
    rows = (
        caller.client.table("documents")
        .select("storage_path, title")
        .eq("id", document_id)
        .execute()
        .data
    )
    if not rows or not rows[0]["storage_path"]:
        raise HTTPException(404, "Document not found.")
    signed = caller.client.storage.from_(BUCKET).create_signed_url(rows[0]["storage_path"], 300)
    url = signed.get("signedURL") or signed.get("signedUrl")
    return {"url": url, "title": rows[0]["title"]}


def safe_filename(name: str) -> str:
    stem = Path(name).stem
    suffix = Path(name).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9 _.,()&'-]+", " ", stem).strip()[:120] or "upload"
    return stem + suffix


@app.post("/api/documents", status_code=201)
def upload_document(
    caller: CallerDep,
    file: Annotated[UploadFile, File()],
    doc_type: Annotated[str, Form()],
    audience: Annotated[str, Form()],
    property_id: Annotated[str, Form()] = "",  # empty = company-wide
    effective_date: Annotated[str, Form()] = "",
    min_role: Annotated[str, Form()] = "staff",
    title: Annotated[str, Form()] = "",
) -> dict:
    """Upload a file with its details. It is read, chunked, embedded and
    saved before this returns (a few seconds), so it is searchable at once."""
    name = safe_filename(file.filename or "upload")
    suffix = Path(name).suffix
    if suffix not in MIME_TYPES:
        raise HTTPException(400, f"Upload a {', '.join(ALLOWED_SUFFIXES)} file.")
    if doc_type not in DOC_TYPES:
        raise HTTPException(400, f"Doc type must be one of {', '.join(DOC_TYPES)}.")
    if audience not in AUDIENCES:
        raise HTTPException(400, f"Audience must be one of {', '.join(AUDIENCES)}.")
    if min_role not in ROLES:
        raise HTTPException(400, f"Who can read it must be one of {', '.join(ROLES)}.")
    when = None
    if effective_date:
        try:
            when = date.fromisoformat(effective_date)
        except ValueError:
            raise HTTPException(400, "Effective date must look like 2026-12-31.") from None
    prop = property_id.strip() or None

    # The phase 1 rule, asked as this person. Also rejects a property id
    # they can't see, because has_property_access is part of it.
    allowed = caller.client.rpc(
        "can_upload_document", {"p_min_role": min_role, "p_property_id": prop}
    ).execute().data
    if not allowed:
        if caller.role == "staff":
            msg = "Staff logins can read and search, but not upload. Ask a manager."
        elif prop is None:
            msg = "Only admins can add company-wide documents. Pick one of your properties."
        else:
            msg = "You can't add this document: pick a property you work on, readable by staff or managers."
        raise HTTPException(403, msg)

    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"Files can be up to {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    if not data:
        raise HTTPException(400, "That file is empty.")

    meta = DocumentMeta(
        doc_type=doc_type,
        audience=audience,
        title=title.strip() or None,
        property=prop,
        min_role=min_role,
        effective_date=when,
    )
    # The pipeline reads from a path, and uses the file name as the fallback
    # title, so keep the original name inside a private temporary folder.
    with tempfile.TemporaryDirectory(prefix="upload-") as tmp:
        path = Path(tmp) / name
        path.write_bytes(data)
        try:
            result = ingest_file(
                secret_client(), path, meta, embedder_for(caller), uploaded_by=caller.user_id
            )
        except ValueError as exc:  # e.g. "no text found in the file"
            raise HTTPException(400, str(exc).replace(tmp, "")) from None
        except EmbeddingError as exc:
            raise HTTPException(503, f"Couldn't embed the file: {exc}") from None
    return asdict(result)


@app.get("/api/search")
def search(
    caller: CallerDep,
    q: Annotated[str, Query(min_length=2, max_length=500)],
    property_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 8,
) -> dict:
    """Hybrid search (phase 3) over the documents this person may read.
    No results means "no strong match": the documents don't cover it."""
    try:
        result = run_search(
            caller.client, q.strip(), embedder_for(caller), property_id=property_id or None, match_count=limit
        )
    except EmbeddingError as exc:
        raise HTTPException(503, f"Search is unavailable: {exc}") from None
    return {
        "question": result.question,
        "strong": result.strong,
        "hits": [
            {
                "chunk_id": h.chunk_id,
                "source_id": f"S{h.chunk_id}",
                "citation": h.citation,
                "document_id": h.document_id,
                "document_title": h.document_title,
                "document_version": h.document_version,
                "effective_date": h.effective_date,
                "property_name": h.property_name,
                "section_path": h.section_path,
                "pages": h.pages,
                "content": h.content,
                "similarity": round(h.similarity, 3),
                "all_words_match": h.all_words_match,
            }
            for h in result.hits
        ],
    }


# Phase 8: the approval queue, n8n intake and digest, approval email links.
from backend.api.work_orders import router as work_orders_router  # noqa: E402

app.include_router(work_orders_router)
