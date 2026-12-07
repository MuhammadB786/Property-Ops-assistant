"""Phase 8: work-order endpoints.

For the web app (as the logged-in person, so row-level security applies):
    GET  /api/work-orders                  the approval queue, with history
    POST /api/work-orders/{id}/status      approve, reject, assign, complete
                                           (managers and admins; the database
                                           function checks the rules)

For n8n (header X-Intake-Key: INTAKE_API_KEY from .env):
    POST /api/intake      a tenant request becomes a pending-review work
                          order; returns the approval email for n8n to send
    GET  /api/digest      the morning digest email

For the approval email's buttons (signed link, no login):
    GET  /api/review?t=...    a page showing the work order and a confirm button
    POST /api/review          does it, if the work order is still pending review
"""

from __future__ import annotations

import hmac
import html
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Form, Header, HTTPException, Query
from fastapi.responses import HTMLResponse
from postgrest.exceptions import APIError
from pydantic import BaseModel, Field

from backend.api.app import CallerDep, secret_client, setting
from backend.intake import links
from backend.intake.service import (
    OPEN_STATUSES,
    WO_SELECT,
    IntakeError,
    IntakeRequest,
    approval_email,
    digest,
    flatten,
    intake,
    is_overdue,
    local_time,
)

router = APIRouter()

STATUSES = ("new", "pending_review", "approved", "assigned", "completed", "rejected")


def api_url() -> str:
    return setting("API_PUBLIC_URL", "http://localhost:8000").rstrip("/")


def queue_url() -> str:
    return setting("WEB_PUBLIC_URL", "http://localhost:3000").rstrip("/") + "/approvals/"


def need(name: str) -> str:
    value = setting(name)
    if not value:
        raise HTTPException(503, f"Set {name} in .env, then restart the API. See docs/work-orders.md.")
    return value


def sender() -> str:
    """The From address: EMAIL_FROM, else the SMTP login (Gmail requires that)."""
    return setting("EMAIL_FROM") or setting("SMTP_USER") or need("APPROVER_EMAIL")


def check_intake_key(key: str | None) -> None:
    expected = need("INTAKE_API_KEY")
    if not key or not hmac.compare_digest(key.encode(), expected.encode()):
        raise HTTPException(401, "Wrong or missing X-Intake-Key.")


# ---------------------------------------------------------------------------
# Web app: the approval queue
# ---------------------------------------------------------------------------
@router.get("/api/work-orders")
def list_work_orders(
    caller: CallerDep,
    status: str = "pending_review",
    property_id: str | None = None,
) -> dict:
    """Work orders on the properties this person works on. status is one
    of the statuses, "open" (not completed or rejected) or "all"."""
    if status not in (*STATUSES, "open", "all"):
        raise HTTPException(400, f"status must be one of {', '.join(STATUSES)}, open or all.")
    query = caller.client.table("work_orders").select(
        WO_SELECT + ", work_order_events(from_status, to_status, actor_label, note, created_at)"
    )
    if status == "open":
        query = query.in_("status", list(OPEN_STATUSES))
    elif status != "all":
        query = query.eq("status", status)
    if property_id:
        query = query.eq("property_id", property_id)
    rows = query.order("created_at", desc=True).limit(200).execute().data

    now = datetime.now(timezone.utc)
    order = {"emergency": 0, "urgent": 1, "routine": 2}
    out = []
    for r in rows:
        events = sorted(r.pop("work_order_events", None) or [], key=lambda e: e["created_at"])
        r = flatten(r)
        r["events"] = events
        r["overdue_reason"] = is_overdue(r, now)
        out.append(r)
    # Most urgent first, then the oldest, as a reviewer works through them.
    if status in ("pending_review", "open", "new", "approved", "assigned"):
        out.sort(key=lambda r: (order[r["urgency"]], r["respond_by"]))

    all_rows = caller.client.table("work_orders").select("status").execute().data
    counts = {s: 0 for s in STATUSES}
    for r in all_rows:
        counts[r["status"]] += 1
    return {
        "available": True,
        "status": status,
        "can_decide": caller.role in ("manager", "admin"),
        "counts": counts,
        "work_orders": out,
    }


class StatusChange(BaseModel):
    status: Literal["approved", "rejected", "assigned", "completed"]
    note: str | None = Field(default=None, max_length=1000)


def rpc_error(exc: APIError) -> HTTPException:
    code = {"42501": 403, "P0002": 404, "22023": 400}.get(exc.code or "", 400)
    return HTTPException(code, exc.message or "The database refused that change.")


@router.post("/api/work-orders/{work_order_id}/status")
def change_status(work_order_id: str, change: StatusChange, caller: CallerDep) -> dict:
    """Move a work order to its next status, as this person. The database
    function checks the role, the property and the allowed steps."""
    try:
        caller.client.rpc(
            "set_work_order_status",
            {"p_work_order_id": work_order_id, "p_status": change.status, "p_note": change.note},
        ).execute()
    except APIError as exc:
        raise rpc_error(exc) from None
    row = caller.client.table("work_orders").select(WO_SELECT).eq("id", work_order_id).execute().data
    return {"work_order": flatten(row[0])}


# ---------------------------------------------------------------------------
# n8n: intake and digest
# ---------------------------------------------------------------------------
class IntakeBody(BaseModel):
    property: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=3, max_length=4000)
    unit: str | None = Field(default=None, max_length=50)
    name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    source: Literal["web_form", "email"] = "web_form"


@router.post("/api/intake", status_code=201)
def intake_request(
    body: IntakeBody,
    x_intake_key: Annotated[str | None, Header()] = None,
) -> dict:
    """A tenant request from n8n becomes a pending-review work order.
    Returns the work order, the tenant's confirmation message and the
    approval email (to, subject, text, html) for n8n to send."""
    check_intake_key(x_intake_key)
    secret = need("APPROVAL_LINK_SECRET")
    approver = need("APPROVER_EMAIL")
    try:
        result = intake(secret_client(), IntakeRequest(**body.model_dump()))
    except IntakeError as exc:
        raise HTTPException(400, str(exc)) from None
    wo = result["work_order"]
    review = f"{api_url()}/api/review?t={links.make_token(secret, wo['id'], approver)}"
    result["review_url"] = review
    result["email"] = approval_email(result, approver, review, queue_url())
    result["email"]["from"] = sender()
    return result


@router.get("/api/digest")
def morning_digest(x_intake_key: Annotated[str | None, Header()] = None) -> dict:
    """The morning digest email for n8n to send (to, subject, text, html)."""
    check_intake_key(x_intake_key)
    out = digest(secret_client(), queue_url=queue_url())
    out["to"] = need("APPROVER_EMAIL")
    out["from"] = sender()
    return out


# ---------------------------------------------------------------------------
# The approval email's buttons
# ---------------------------------------------------------------------------
def page(title: str, body: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(
        f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:32px 16px}}
.card{{max-width:560px;margin:0 auto;background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:24px}}
h1{{font-size:20px;margin:0 0 16px}} td{{padding:5px 12px 5px 0;vertical-align:top;font-size:14px}}
td:first-child{{color:#64748b;white-space:nowrap}} textarea{{width:100%;box-sizing:border-box;border:1px solid #cbd5e1;
border-radius:8px;padding:8px;font:inherit;min-height:70px}} button{{border:0;border-radius:8px;padding:10px 18px;
font-weight:600;font-size:14px;cursor:pointer;margin:12px 8px 0 0}} .ok{{background:#0f766e;color:#fff}}
.no{{background:#be123c;color:#fff}} .muted{{color:#64748b;font-size:13px}} label{{font-size:14px;font-weight:600}}
</style></head><body><div class="card">{body}</div></body></html>""",
        status_code=status,
    )


def load_for_link(token: str) -> tuple[dict, str]:
    secret = need("APPROVAL_LINK_SECRET")
    work_order_id, approver = links.read_token(secret, token)
    rows = secret_client().table("work_orders").select(WO_SELECT).eq("id", work_order_id).execute().data
    if not rows:
        raise links.BadLink("That work order no longer exists.")
    return flatten(rows[0]), approver


def already_decided(wo: dict) -> HTMLResponse:
    when = f" on {local_time(wo['decided_at'])}" if wo.get("decided_at") else ""
    note = f"<p>Reason: {html.escape(wo['decision_note'])}</p>" if wo.get("decision_note") else ""
    return page(f"{wo['label']}", f"<h1>{wo['label']} is already {wo['status'].replace('_', ' ')}</h1>"
                f"<p>It was decided{when}, so this link does nothing now.</p>{note}"
                f'<p><a href="{html.escape(queue_url())}">Open the approval queue</a></p>')


@router.get("/api/review", response_class=HTMLResponse)
def review_page(t: Annotated[str, Query()], action: str = "approve") -> HTMLResponse:
    try:
        wo, approver = load_for_link(t)
    except links.BadLink as exc:
        return page("Link problem", f"<h1>{html.escape(str(exc))}</h1>"
                    f'<p><a href="{html.escape(queue_url())}">Approval queue</a></p>', 400)
    if wo["status"] != "pending_review":
        return already_decided(wo)
    e = html.escape
    where = e(wo["property_name"] + (f", unit {wo['unit_number']}" if wo["unit_number"] else ""))
    reject = action == "reject"
    rows = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in [
        ("Where", where),
        ("Tenant", e(" · ".join(x for x in [wo["tenant_name"], wo["contact_email"], wo["contact_phone"]] if x) or "unknown")),
        ("Request", e(wo["description"])),
        ("Urgency", f"<b>{e(wo['urgency'])}</b> · {e(wo['matched_rule'] or '')}"),
        ("Rule", e(wo["rule_section"] or "") + (f" [{e(wo['rule_source_id'])}]" if wo["rule_source_id"] else "")),
        ("Respond by", e(local_time(wo["respond_by"]))),
    ])
    form = f"""<form method="post" action="/api/review">
<input type="hidden" name="t" value="{e(t)}">
<label for="note">{'Reason for rejecting (the tenant is told it)' if reject else 'Note (optional)'}</label>
<textarea id="note" name="note" {'required minlength="3"' if reject else ''}></textarea>
{'<button class="no" name="decision" value="rejected">Reject ' + e(wo['label']) + '</button>' if reject else
 '<button class="ok" name="decision" value="approved">Approve ' + e(wo['label']) + '</button>'}
</form>
<p class="muted">Signed in by link as {e(approver)}. {'<a href="?t=' + e(t) + '&action=approve">Approve instead</a>' if reject
 else '<a href="?t=' + e(t) + '&action=reject">Reject instead</a>'}</p>"""
    return page(wo["label"], f"<h1>{'Reject' if reject else 'Approve'} {e(wo['label'])}?</h1>"
                f"<table>{rows}</table>{form}")


@router.post("/api/review", response_class=HTMLResponse)
def review_decide(
    t: Annotated[str, Form()],
    decision: Annotated[Literal["approved", "rejected"], Form()],
    note: Annotated[str, Form(max_length=1000)] = "",
) -> HTMLResponse:
    try:
        wo, approver = load_for_link(t)
    except links.BadLink as exc:
        return page("Link problem", f"<h1>{html.escape(str(exc))}</h1>", 400)
    if wo["status"] != "pending_review":
        return already_decided(wo)
    note = note.strip()
    if decision == "rejected" and len(note) < 3:
        return page("Reason needed", "<h1>Give a reason for rejecting it</h1>"
                    f'<p>The tenant is told the reason. <a href="/api/review?t={html.escape(t)}&action=reject">Back</a></p>', 400)

    db = secret_client()
    person = db.table("profiles").select("id").ilike("email", approver).execute().data
    now = datetime.now(timezone.utc).isoformat()
    # Only changes it if it is STILL pending review (two clicks, two people).
    changed = (
        db.table("work_orders")
        .update({"status": decision, "decision_note": note or None, "decided_at": now,
                 "decided_by": person[0]["id"] if person else None})
        .eq("id", wo["id"])
        .eq("status", "pending_review")
        .execute()
        .data
    )
    if not changed:
        wo, _ = load_for_link(t)
        return already_decided(wo)
    db.table("work_order_events").insert({
        "work_order_id": wo["id"], "from_status": "pending_review", "to_status": decision,
        "actor_id": person[0]["id"] if person else None, "actor_label": f"Email link ({approver})",
        "note": note or None,
    }).execute()
    word = "approved" if decision == "approved" else "rejected"
    return page(f"{wo['label']} {word}", f"<h1>{html.escape(wo['label'])} {word}</h1>"
                f"<p>{'Next: assign a technician or vendor.' if word == 'approved' else 'The reason is saved on the work order.'}</p>"
                f'<p><a href="{html.escape(queue_url())}">Open the approval queue</a></p>')
