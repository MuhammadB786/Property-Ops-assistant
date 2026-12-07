"""The exported n8n workflows (phase 8) are wired the way the API expects.

They were tested end to end in n8n 2.49 (form -> work order -> approval
email; scheduled digest). These checks keep later edits from breaking the
wiring without opening n8n."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import n8n as setup_script  # noqa: E402

FILES = sorted((ROOT / "n8n").glob("*.json"))


def load(name: str) -> dict:
    return json.loads((ROOT / "n8n" / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", FILES, ids=[p.name for p in FILES])
def test_connections_point_at_real_nodes(path):
    workflow = json.loads(path.read_text(encoding="utf-8"))
    names = {n["name"] for n in workflow["nodes"]}
    assert workflow["id"] in setup_script.WORKFLOW_IDS
    assert workflow["settings"]["timezone"] == "America/Chicago"
    for source, outputs in workflow["connections"].items():
        assert source in names
        for branch in outputs["main"]:
            for link in branch:
                assert link["node"] in names
    for node in workflow["nodes"]:
        for cred in node.get("credentials", {}).values():
            assert cred["id"] in (setup_script.INTAKE_CREDENTIAL_ID, setup_script.SMTP_CREDENTIAL_ID)


def test_intake_form_sends_what_the_api_reads():
    from dataclasses import fields as dataclass_fields

    from backend.intake.service import IntakeRequest

    workflow = load("tenant-maintenance-request.json")
    nodes = {n["name"]: n for n in workflow["nodes"]}
    form = nodes["Tenant request form"]["parameters"]
    fields = {f["fieldName"] for f in form["formFields"]["values"]}
    assert fields <= {f.name for f in dataclass_fields(IntakeRequest)}
    assert {"property", "description"} <= fields
    assert form["options"]["path"] == "maintenance-request"
    props = [o["option"] for o in form["formFields"]["values"][0]["fieldOptions"]["values"]]
    seed = (ROOT / "supabase" / "seed.sql").read_text(encoding="utf-8")
    assert all(p in seed for p in props)
    http = nodes["Create work order"]["parameters"]
    assert http["url"].endswith("/api/intake") and http["method"] == "POST"
    email = nodes["Email the approver"]["parameters"]
    assert "$json.email.html" in email["html"] and "$json.email.to" in email["toEmail"]


def test_digest_runs_weekdays_at_7():
    workflow = load("morning-digest.json")
    nodes = {n["name"]: n for n in workflow["nodes"]}
    rule = nodes["Weekdays 7 AM"]["parameters"]["rule"]["interval"][0]
    assert rule["expression"] == "0 7 * * 1-5"
    assert nodes["Build the digest"]["parameters"]["url"].endswith("/api/digest")
