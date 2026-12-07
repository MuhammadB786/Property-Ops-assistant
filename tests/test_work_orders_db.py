"""Work orders (phase 8) against a real Supabase: the n8n intake endpoint,
the approval email's links, the approval queue and the morning digest.

Like test_api_db.py it writes rows, so it only runs when asked, against a
LOCAL Supabase with the demo logins (scripts/seed_users.py):

    $env:RUN_DB_TESTS = "1"; uv run pytest tests/test_work_orders_db.py   (PowerShell)
    RUN_DB_TESTS=1 uv run pytest tests/test_work_orders_db.py             (bash)

It loads the fictional units and tenants itself (scripts/seed_work_orders.py).
"""

import os
import sys
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("RUN_DB_TESTS") != "1", reason="set RUN_DB_TESTS=1")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KEY = "test-intake-key-" + uuid.uuid4().hex[:8]
SETTINGS = {
    "INTAKE_API_KEY": KEY,
    "APPROVAL_LINK_SECRET": "test-link-secret-" + uuid.uuid4().hex,
    "APPROVER_EMAIL": "manager.maple@example.com",
    "SMTP_USER": "northstar.ops@example.com",
}


@pytest.fixture(scope="module")
def api():
    os.environ["API_SKIP_MODEL_WARMUP"] = "1"
    saved = {k: os.environ.get(k) for k in SETTINGS}
    os.environ.update(SETTINGS)
    import seed_work_orders
    from fastapi.testclient import TestClient

    from backend.api import app as app_module

    seed_work_orders.main()
    with TestClient(app_module.app) as client:
        yield client
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


@pytest.fixture(scope="module")
def tokens():
    from settings import require
    from supabase import create_client

    out = {}
    for email in ["manager.maple@example.com", "staff.maple@example.com", "staff.riverside@example.com"]:
        client = create_client(require("SUPABASE_URL"), require("SUPABASE_PUBLISHABLE_KEY"))
        session = client.auth.sign_in_with_password(
            {"email": email, "password": require("DEMO_USER_PASSWORD")}
        ).session
        out[email.split("@")[0]] = {"Authorization": f"Bearer {session.access_token}"}
    return out


@pytest.fixture
def tag():
    """A made-up word in each test's descriptions; deletes those work orders afterwards."""
    word = "zq" + uuid.uuid4().hex[:8]
    yield word
    from settings import require
    from supabase import create_client

    admin = create_client(require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY"))
    admin.table("work_orders").delete().ilike("description", f"%{word}%").execute()


def send(api, description, key=KEY, **fields):
    body = {"property": "Maple Court Apartments", "unit": "305", "name": "Elena Rodriguez",
            "email": "elena.rodriguez@example.com", "description": description, **fields}
    return api.post("/api/intake", json=body, headers={"X-Intake-Key": key} if key else {})


def test_intake_needs_the_key(api, tag):
    assert send(api, f"Light out {tag}", key=None).status_code == 401
    assert send(api, f"Light out {tag}", key="wrong").status_code == 401
    assert api.get("/api/digest").status_code == 401


def test_tenant_form_becomes_pending_work_order_and_approval_email(api, tag):
    """Phase 8 is done when a tenant form submission becomes a pending work
    order and an approval email."""
    r = send(api, f"I smell gas in the kitchen {tag}", unit="Apt #305", email="ELENA.RODRIGUEZ@example.com")
    assert r.status_code == 201, r.text
    out = r.json()
    wo = out["work_order"]
    assert wo["status"] == "pending_review" and wo["urgency"] == "emergency"
    assert wo["category"] == "gas smell" and wo["unit_number"] == "305"
    assert wo["tenant_name"] == "Elena Rodriguez"  # matched the tenant on file
    assert wo["rule_section"].endswith("Emergencies > Gas smell")
    assert out["checks"] == []
    assert "911" in out["tenant_message"]
    email = out["email"]
    assert email["to"] == "manager.maple@example.com" and email["from"] == "northstar.ops@example.com"
    assert email["subject"].startswith(f"[EMERGENCY] Approve {wo['label']}")
    assert "/api/review?t=" in email["html"] and "Approve" in email["html"]


def test_unknown_unit_is_flagged_not_guessed(api, tag):
    out = send(api, f"Cabinet door broken {tag}", unit="999", email="someone@example.com", name="Someone").json()
    assert out["work_order"]["unit_number"] == "999"  # kept as typed
    assert any("not found" in c for c in out["checks"])
    assert out["work_order"]["urgency"] == "routine"


def test_unknown_property(api, tag):
    r = send(api, f"Leak {tag}", property="Nowhere Towers")
    assert r.status_code == 400 and "Maple Court" in r.json()["detail"]


def test_email_link_approves_once(api, tag):
    out = send(api, f"The deadbolt is broken {tag}").json()
    token = parse_qs(urlparse(out["review_url"]).query)["t"][0]

    page = api.get("/api/review", params={"t": token, "action": "reject"})
    assert page.status_code == 200 and "Reject" in page.text
    # Opening the link changes nothing (mail scanners open links).
    assert api.get("/api/review", params={"t": token}).status_code == 200

    no_reason = api.post("/api/review", data={"t": token, "decision": "rejected", "note": ""})
    assert no_reason.status_code == 400
    done = api.post("/api/review", data={"t": token, "decision": "approved", "note": "Locksmith booked"})
    assert "approved" in done.text
    again = api.post("/api/review", data={"t": token, "decision": "rejected", "note": "changed my mind"})
    assert "already approved" in again.text

    forged = api.get("/api/review", params={"t": token[:-3] + "abc"})
    assert forged.status_code == 400


def test_queue_follows_the_rules(api, tokens, tag):
    wo = send(api, f"No hot water since this morning {tag}").json()["work_order"]

    maple = api.get("/api/work-orders", headers=tokens["staff.maple"]).json()
    mine = [w for w in maple["work_orders"] if w["id"] == wo["id"]]
    assert maple["can_decide"] is False and len(mine) == 1
    assert [e["to_status"] for e in mine[0]["events"]] == ["new", "pending_review"]

    riverside = api.get("/api/work-orders?status=all", headers=tokens["staff.riverside"]).json()
    assert not any(w["id"] == wo["id"] for w in riverside["work_orders"])

    path = f"/api/work-orders/{wo['id']}/status"
    assert api.post(path, json={"status": "approved"}, headers=tokens["staff.maple"]).status_code == 403
    assert api.post(path, json={"status": "approved"}, headers=tokens["staff.riverside"]).status_code == 404
    assert api.post(path, json={"status": "completed"}, headers=tokens["manager.maple"]).status_code == 400
    assert api.post(path, json={"status": "rejected"}, headers=tokens["manager.maple"]).status_code == 400

    ok = api.post(path, json={"status": "approved", "note": "Plumber at 2 PM"}, headers=tokens["manager.maple"])
    assert ok.status_code == 200 and ok.json()["work_order"]["status"] == "approved"
    approved = api.get("/api/work-orders?status=approved", headers=tokens["manager.maple"]).json()
    assert any(w["id"] == wo["id"] for w in approved["work_orders"])


def test_morning_digest(api, tag):
    send(api, f"Water leaking through the ceiling {tag}")
    out = api.get("/api/digest", headers={"X-Intake-Key": KEY}).json()
    assert out["to"] == "manager.maple@example.com"
    assert out["counts"]["open_emergencies"] >= 1
    assert out["subject"].startswith("Morning digest")
    assert tag in out["text"] and tag in out["html"]
    # The sample data has an overdue faucet repair (reported 100 hours ago).
    assert out["counts"]["overdue"] >= 1
