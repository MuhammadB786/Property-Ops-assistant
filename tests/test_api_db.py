"""The web app's API (phase 6) against a real Supabase: log in as the demo
logins, upload a file, find it by search, and check who may do what.

Writes test documents, so like test_ingest_db.py it only runs when asked,
against a LOCAL Supabase with the demo logins (scripts/seed_users.py):

    $env:RUN_DB_TESTS = "1"; uv run pytest tests/test_api_db.py   (PowerShell)
    RUN_DB_TESTS=1 uv run pytest tests/test_api_db.py             (bash)

Uses a small stand-in for gte-small (no 70 MB model): each word is hashed
into one of 384 slots, so texts that share words get similar vectors. Crude,
but it ranks a question next to the section that uses its words, which is
all these tests need.
"""

import hashlib
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

MAPLE = "11111111-1111-1111-1111-111111111111"


@pytest.fixture(scope="module")
def api(fake_embedder_module):
    os.environ["API_SKIP_MODEL_WARMUP"] = "1"
    from fastapi.testclient import TestClient

    from backend.api import app as app_module

    app_module.embedder = fake_embedder_module  # LockedEmbedder wraps this
    with TestClient(app_module.app) as client:
        yield client


class WordHashEmbedder:
    def count_tokens(self, text: str) -> int:
        return int(len(text.split()) * 1.3) + 2

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vector = [0.0] * 384
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                slot = int.from_bytes(hashlib.sha256(word.rstrip("s").encode()).digest()[:4], "big") % 384
                vector[slot] += 1.0
            norm = sum(x * x for x in vector) ** 0.5 or 1.0
            out.append([round(x / norm, 6) for x in vector])
        return out


@pytest.fixture(scope="module")
def fake_embedder_module():
    return WordHashEmbedder()


@pytest.fixture(scope="module")
def tokens():
    from settings import require
    from supabase import create_client

    out = {}
    for email in [
        "admin@example.com",
        "manager.maple@example.com",
        "staff.maple@example.com",
        "staff.riverside@example.com",
    ]:
        client = create_client(require("SUPABASE_URL"), require("SUPABASE_PUBLISHABLE_KEY"))
        session = client.auth.sign_in_with_password(
            {"email": email, "password": require("DEMO_USER_PASSWORD")}
        ).session
        out[email.split("@")[0]] = {"Authorization": f"Bearer {session.access_token}"}
    return out


@pytest.fixture
def word():
    """A made-up word only the test document contains; cleans up afterwards."""
    w = "zq" + uuid.uuid4().hex[:8]
    yield w
    from settings import require
    from supabase import create_client

    admin = create_client(require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY"))
    rows = admin.table("documents").select("id, storage_path").ilike("title", f"%{w}%").execute().data
    if rows:
        admin.storage.from_("documents").remove([r["storage_path"] for r in rows if r["storage_path"]])
        admin.table("documents").delete().in_("id", [r["id"] for r in rows]).execute()


def upload(api, headers, word, property_id=MAPLE, **extra):
    text = (
        f"# Bike room rules {word}\n\n## Storage\n\n"
        f"Residents may keep two bicycles in the {word} bike room. "
        "Bikes left over 30 days without a tag are removed.\n"
    )
    data = {"doc_type": "policy", "audience": "tenant", "property_id": property_id, **extra}
    files = {"file": (f"bike-room-{word}.md", text.encode(), "text/markdown")}
    return api.post("/api/documents", headers=headers, data=data, files=files)


def test_needs_login(api):
    assert api.get("/api/me").status_code == 401
    assert api.get("/api/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_me_says_who_may_upload(api, tokens):
    staff = api.get("/api/me", headers=tokens["staff.maple"]).json()
    assert staff["role"] == "staff" and staff["can_upload"] is False
    manager = api.get("/api/me", headers=tokens["manager.maple"]).json()
    assert manager["can_upload"] is True and manager["can_upload_company_wide"] is False
    assert [p["name"] for p in manager["properties"]] == ["Maple Court Apartments"]


def test_staff_cannot_upload(api, tokens, word):
    r = upload(api, tokens["staff.maple"], word)
    assert r.status_code == 403
    assert "Staff" in r.json()["detail"]


def test_manager_cannot_upload_company_wide(api, tokens, word):
    r = upload(api, tokens["manager.maple"], word, property_id="")
    assert r.status_code == 403


def test_bad_file_type(api, tokens):
    r = api.post(
        "/api/documents",
        headers=tokens["admin"],
        data={"doc_type": "policy", "audience": "staff"},
        files={"file": ("photo.png", b"\x89PNG", "image/png")},
    )
    assert r.status_code == 400


def test_upload_then_find_by_search(api, tokens, word):
    """Phase 6 is done when staff can upload a file and find it by search."""
    r = upload(api, tokens["manager.maple"], word, effective_date="2026-12-01")
    assert r.status_code == 201, r.text
    saved = r.json()
    assert saved["status"] == "added" and saved["version"] == 1 and saved["chunks"] >= 1

    # The same file again is caught as a duplicate.
    again = upload(api, tokens["manager.maple"], word, effective_date="2026-12-01")
    assert again.json()["status"] == "duplicate"

    # In the library, with its details and the uploader's property.
    docs = api.get("/api/documents", headers=tokens["staff.maple"]).json()["documents"]
    mine = [d for d in docs if word in d["title"]]
    assert len(mine) == 1
    assert mine[0]["property_name"] == "Maple Court Apartments"
    assert mine[0]["effective_date"] == "2026-12-01"
    assert mine[0]["chunk_count"] >= 1

    # Staff at Maple find it by search, best match first, with a citation.
    found = api.get("/api/search", params={"q": f"{word} bike room"}, headers=tokens["staff.maple"]).json()
    assert found["strong"]
    hit = found["hits"][0]
    assert word in hit["document_title"]
    assert hit["citation"].startswith("S") and "bicycles" in hit["content"]

    # Staff at Riverside can't see Maple's document at all.
    other = api.get("/api/search", params={"q": f"{word} bike room"}, headers=tokens["staff.riverside"]).json()
    assert not any(word in h["document_title"] for h in other["hits"])
    docs = api.get("/api/documents", headers=tokens["staff.riverside"]).json()["documents"]
    assert not any(word in d["title"] for d in docs)

    # And the original file can be downloaded by someone allowed to read it.
    link = api.get(f"/api/documents/{saved['document_id']}/file", headers=tokens["staff.maple"])
    assert link.status_code == 200 and link.json()["url"]
    hidden = api.get(f"/api/documents/{saved['document_id']}/file", headers=tokens["staff.riverside"])
    assert hidden.status_code == 404


def test_admin_uploads_company_wide(api, tokens, word):
    r = upload(api, tokens["admin"], word, property_id="", title=f"Company bike rules {word}")
    assert r.status_code == 201, r.text
    found = api.get("/api/search", params={"q": f"{word} bicycles"}, headers=tokens["staff.riverside"]).json()
    assert any(word in h["document_title"] for h in found["hits"])


def test_work_order_queue_is_live(api, tokens):
    """Phase 8 replaced the placeholder: the queue answers for real."""
    r = api.get("/api/work-orders", headers=tokens["manager.maple"]).json()
    assert r["available"] is True and r["status"] == "pending_review" and r["can_decide"] is True
