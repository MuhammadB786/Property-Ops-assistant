"""Phase 8: work orders. The work behind the intake endpoint (n8n), the
email approval links, the morning digest and the Claude Desktop tools.

Shared by backend/api/work_orders.py and mcp_server/, so a request gets the
same urgency, the same rule and the same citation whichever way it arrives.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .rules import Classification, classify

LOCAL_TZ = ZoneInfo("America/Chicago")  # Northstar is in the Twin Cities
OPEN_STATUSES = ("new", "pending_review", "approved", "assigned")
STATUS_WORDS = {
    "new": "New", "pending_review": "Pending review", "approved": "Approved",
    "assigned": "Assigned", "completed": "Completed", "rejected": "Rejected",
}
SOURCE_WORDS = {
    "web_form": "Tenant web form", "email": "Email", "phone": "Phone",
    "claude": "Claude Desktop", "staff": "Staff",
}
# What the tenant sees right after sending the form, for emergencies where
# the procedure says what the caller must do first.
TENANT_SAFETY = {
    "gas smell": "Leave the building now, without using light switches or phones inside, "
                 "and call 911 and CenterPoint Energy from outside.",
    "electrical hazard": "If it is safe, switch off the breaker. If there is smoke, call 911.",
    "water leak": "If you can, shut off the water at the fixture or the unit's shut-off valve, "
                  "and move belongings and electronics away from the water.",
    "sewage backup": "Please don't run water or flush until a plumber has been.",
}
WO_SELECT = (
    "id, number, status, urgency, category, description, source, matched_rule, rule_section,"
    " rule_source_id, respond_by, on_site_by, decision_note, decided_at, created_at, unit_text,"
    " reporter_name, reporter_email, reporter_phone, property_id,"
    " properties(name), units(unit_number), tenants(full_name, email, phone)"
)


class IntakeError(ValueError):
    """Something wrong with the request itself; the message says what."""


# ---------------------------------------------------------------- helpers

def wo_label(number: int) -> str:
    return f"WO-{number}"


def local_time(value: str | datetime | None) -> str:
    """'Mon Dec 7, 9:15 AM' in Minneapolis time."""
    if not value:
        return ""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    t = value.astimezone(LOCAL_TZ)
    return f"{t:%a %b} {t.day}, {t.strftime('%I:%M %p').lstrip('0')}"


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def unit_key(text: str | None) -> str:
    """'Apt #204', 'unit 204', '204 ' -> '204'."""
    text = (text or "").strip().upper()
    text = re.sub(r"^(UNIT|APT\.?|APARTMENT|SUITE|STE\.?|NO\.?|#)\s*", "", text)
    text = text.lstrip("#").strip()
    return re.sub(r"\s+", "", text)


def flatten(row: dict) -> dict:
    """Turn the joined columns into plain fields for the web app and email."""
    prop = row.pop("properties", None) or {}
    unit = row.pop("units", None) or {}
    tenant = row.pop("tenants", None) or {}
    row["label"] = wo_label(row["number"])
    row["property_name"] = prop.get("name")
    row["unit_number"] = unit.get("unit_number") or row.get("unit_text")
    row["tenant_name"] = tenant.get("full_name") or row.get("reporter_name")
    row["contact_email"] = tenant.get("email") or row.get("reporter_email")
    row["contact_phone"] = tenant.get("phone") or row.get("reporter_phone")
    return row


def is_overdue(row: dict, now: datetime) -> str | None:
    """Why the work order is overdue, or None. The lifecycle document: a
    work order is overdue when it misses the response or completion
    target for its urgency level."""
    if row["status"] not in OPEN_STATUSES:
        return None
    if row["status"] in ("new", "pending_review") and parse_time(row["respond_by"]) < now:
        return f"no response yet; due {local_time(row['respond_by'])}"
    if parse_time(row["on_site_by"]) < now:
        return f"not on site yet; due {local_time(row['on_site_by'])}"
    return None


def rule_source(client, section: str) -> dict | None:
    """The procedure section a rule comes from, as the reader may see it:
    {'source_id': 'S32', 'content': ...}. None if it isn't loaded."""
    rows = (
        client.table("chunks")
        .select("id, content, documents!inner(is_current, status)")
        .eq("section_path", section)
        .eq("documents.is_current", True)
        .eq("documents.status", "ready")
        .order("chunk_index")
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        return None
    return {"source_id": f"S{rows[0]['id']}", "content": rows[0]["content"]}


def find_property(client, value: str) -> dict:
    value = (value or "").strip()
    if not value:
        raise IntakeError("Which property? Give its name, e.g. Maple Court Apartments.")
    rows = client.table("properties").select("id, name").execute().data
    exact = [p for p in rows if value.lower() in (p["id"], p["name"].lower())]
    near = exact or [p for p in rows if value.lower() in p["name"].lower()]
    if len(near) != 1:
        names = ", ".join(sorted(p["name"] for p in rows))
        raise IntakeError(f"Unknown property {value!r}. Choose one of: {names}.")
    return near[0]


def find_unit(client, property_id: str, unit: str | None) -> dict | None:
    key = unit_key(unit)
    if not key:
        return None
    units = client.table("units").select("id, unit_number").eq("property_id", property_id).execute().data
    return next((u for u in units if unit_key(u["unit_number"]) == key), None)


def current_tenants(client, unit_ids: list[str]) -> list[dict]:
    if not unit_ids:
        return []
    return (
        client.table("tenants")
        .select("id, unit_id, full_name, email, phone, lease_start, lease_end")
        .in_("unit_id", unit_ids)
        .eq("is_current", True)
        .execute()
        .data
    )


def response_targets(client, urgency: str, start: datetime) -> dict:
    data = client.rpc("response_targets", {"level": urgency, "start_at": start.isoformat()}).execute().data
    return data[0] if isinstance(data, list) else data


# ---------------------------------------------------------------- intake

@dataclass
class IntakeRequest:
    property: str
    description: str
    unit: str | None = None
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    source: str = "web_form"


def intake(db, req: IntakeRequest, now: datetime | None = None) -> dict:
    """A tenant request (from n8n) becomes a pending-review work order.

    `db` is a secret-key client: tenants don't log in. Returns the work
    order plus what staff need to check, for the approval email."""
    now = now or datetime.now(timezone.utc)
    description = (req.description or "").strip()
    if len(description) < 3:
        raise IntakeError("Describe the problem.")
    if len(description) > 4000:
        raise IntakeError("Please keep the description under 4,000 characters.")
    if req.source not in ("web_form", "email"):
        raise IntakeError("source must be web_form or email.")

    prop = find_property(db, req.property)
    checks: list[str] = []

    # Match the unit and the tenant on file. Anything that doesn't match is
    # kept as typed and flagged for the reviewer, never guessed.
    unit = find_unit(db, prop["id"], req.unit)
    email = (req.email or "").strip().lower() or None
    tenant = None
    if unit:
        on_file = current_tenants(db, [unit["id"]])
        tenant = next((t for t in on_file if email and (t["email"] or "").lower() == email), None)
        if tenant is None and req.name:
            tenant = next((t for t in on_file if t["full_name"].lower() == req.name.strip().lower()), None)
        if tenant is None:
            checks.append(
                f"{req.name or 'The reporter'} is not the tenant on file for unit {unit['unit_number']}"
                if on_file else f"Unit {unit['unit_number']} has no tenant on file"
            )
    elif email:
        all_units = db.table("units").select("id, unit_number").eq("property_id", prop["id"]).execute().data
        by_id = {u["id"]: u for u in all_units}
        tenant = next((t for t in current_tenants(db, list(by_id)) if (t["email"] or "").lower() == email), None)
        if tenant:
            unit = by_id[tenant["unit_id"]]
            if req.unit:
                checks.append(f"Unit {req.unit!r} not found; used {unit['unit_number']}, the tenant's unit on file")
    if unit is None:
        checks.append(f"Unit {req.unit!r} not found at {prop['name']}" if req.unit
                      else "No unit given")

    c = classify(description, now.astimezone(LOCAL_TZ).date())
    if c.category is None:
        checks.append("No urgency rule matched: set the level by hand")
    source = rule_source(db, c.rule_section)
    targets = response_targets(db, c.urgency, now)

    row = (
        db.table("work_orders")
        .insert({
            "property_id": prop["id"],
            "unit_id": unit["id"] if unit else None,
            "tenant_id": tenant["id"] if tenant else None,
            "source": req.source,
            "reporter_name": (req.name or "").strip() or None,
            "reporter_email": email,
            "reporter_phone": (req.phone or "").strip() or None,
            "unit_text": None if unit else ((req.unit or "").strip() or None),
            "description": description,
            "category": c.category,
            "urgency": c.urgency,
            "matched_rule": c.matched_rule,
            "rule_section": c.rule_section,
            "rule_source_id": source["source_id"] if source else None,
            "status": "pending_review",
            "respond_by": targets["respond_by"],
            "on_site_by": targets["on_site_by"],
            "created_at": now.isoformat(),
        })
        .execute()
        .data[0]
    )
    actor = f"{SOURCE_WORDS[req.source]} (n8n)"
    db.table("work_order_events").insert([
        {"work_order_id": row["id"], "from_status": None, "to_status": "new", "actor_label": actor,
         "note": "Request received", "created_at": now.isoformat()},
        {"work_order_id": row["id"], "from_status": "new", "to_status": "pending_review", "actor_label": actor,
         "note": f"Urgency rule matched: {c.matched_rule}", "created_at": now.isoformat()},
    ]).execute()

    wo = flatten(db.table("work_orders").select(WO_SELECT).eq("id", row["id"]).execute().data[0])
    return {
        "work_order": wo,
        "classification": c.as_dict(),
        "rule_text": source["content"] if source else None,
        "checks": checks,
        "tenant_message": tenant_message(wo, c),
    }


def tenant_message(wo: dict, c: Classification) -> str:
    msg = (f"Thanks, we have your request. Your reference number is {wo['label']}. "
           "A member of our team will review it and contact you.")
    if c.urgency == "emergency":
        msg = (f"We have your request ({wo['label']}) and are treating it as an emergency: "
               "we aim to respond within 1 hour. ")
        msg += TENANT_SAFETY.get(c.category or "", "")
    return msg.strip()


# ---------------------------------------------------------------- email

URGENCY_COLOURS = {"emergency": "#be123c", "urgent": "#b45309", "routine": "#475569"}


def approval_email(result: dict, to: str, review_url: str, queue_url: str) -> dict:
    """The email n8n sends to the approver: subject, plain text and HTML."""
    wo = result["work_order"]
    urgent = wo["urgency"] == "emergency"
    where = f"{wo['property_name']}" + (f", unit {wo['unit_number']}" if wo["unit_number"] else "")
    subject = f"{'[EMERGENCY] ' if urgent else ''}Approve {wo['label']}: {wo['category'] or 'maintenance request'} at {where}"
    lines = [
        f"{wo['label']} is waiting for your review.",
        "",
        f"Where: {where}",
        f"Tenant: {wo['tenant_name'] or 'unknown'} {wo['contact_email'] or ''} {wo['contact_phone'] or ''}".rstrip(),
        f"Request: {wo['description']}",
        f"Urgency: {wo['urgency']} ({wo['matched_rule']})",
        f"Rule: {wo['rule_section']}" + (f" [{wo['rule_source_id']}]" if wo["rule_source_id"] else ""),
        f"Respond by: {local_time(wo['respond_by'])}   On site by: {local_time(wo['on_site_by'])}",
    ]
    if result["checks"]:
        lines += ["", "Check before approving:"] + [f"- {c}" for c in result["checks"]]
    if urgent and result.get("rule_text"):
        lines += ["", "First steps from the procedure:", result["rule_text"]]
    lines += ["", f"Approve or reject: {review_url}", f"Approval queue: {queue_url}"]
    text = "\n".join(lines)

    e = html.escape
    colour = URGENCY_COLOURS[wo["urgency"]]
    rows = [
        ("Where", e(where)),
        ("Tenant", e(" · ".join(x for x in [wo["tenant_name"], wo["contact_email"], wo["contact_phone"]] if x) or "unknown")),
        ("Request", e(wo["description"])),
        ("Urgency", f'<b style="color:{colour}">{e(wo["urgency"].upper())}</b> · {e(wo["matched_rule"])}'),
        ("Rule", e(wo["rule_section"]) + (f' <code>[{e(wo["rule_source_id"])}]</code>' if wo["rule_source_id"] else "")),
        ("Respond by", e(local_time(wo["respond_by"]))),
        ("On site by", e(local_time(wo["on_site_by"]))),
    ]
    table = "".join(
        f'<tr><td style="padding:6px 12px 6px 0;color:#64748b;vertical-align:top;white-space:nowrap">{k}</td>'
        f'<td style="padding:6px 0;color:#0f172a">{v}</td></tr>' for k, v in rows
    )
    checks = ""
    if result["checks"]:
        items = "".join(f"<li>{e(c)}</li>" for c in result["checks"])
        checks = (f'<div style="margin:16px 0;padding:12px 16px;background:#fffbeb;border-radius:8px;color:#92400e">'
                  f"<b>Check before approving</b><ul style=\"margin:6px 0 0 18px;padding:0\">{items}</ul></div>")
    steps = ""
    if urgent and result.get("rule_text"):
        steps = (f'<div style="margin:16px 0;padding:12px 16px;background:#fff1f2;border-radius:8px;color:#881337">'
                 f"<b>First steps from the procedure</b><div style=\"white-space:pre-wrap;margin-top:6px\">"
                 f"{e(result['rule_text'])}</div></div>")
    button = ('display:inline-block;padding:10px 18px;border-radius:8px;text-decoration:none;'
              'font-weight:600;margin-right:8px;')
    body = f"""<div style="font-family:Segoe UI,Arial,sans-serif;max-width:600px;color:#0f172a">
<p style="margin:0 0 4px;color:{colour};font-weight:600">{'Emergency work order' if urgent else 'New work order'}</p>
<h2 style="margin:0 0 16px;font-size:20px">{e(wo['label'])} is waiting for your review</h2>
<table style="border-collapse:collapse;font-size:14px">{table}</table>
{checks}{steps}
<p style="margin:20px 0">
<a href="{e(review_url)}&amp;action=approve" style="{button}background:#0f766e;color:#fff">Approve</a>
<a href="{e(review_url)}&amp;action=reject" style="{button}background:#f1f5f9;color:#0f172a">Reject</a>
</p>
<p style="font-size:12px;color:#64748b">Each button opens a page where you confirm. The link works for 7 days and only while
the work order is still pending review. Or use the <a href="{e(queue_url)}">approval queue</a>.
Drafted automatically from a tenant request: a person decides.</p>
</div>"""
    return {"to": to, "subject": subject, "text": text, "html": body}


# ---------------------------------------------------------------- digest

def digest(db, now: datetime | None = None, queue_url: str = "") -> dict:
    """The morning digest: open emergencies, overdue work orders, and how
    many wait for review. Sent by n8n each weekday at 7:00 a.m."""
    now = now or datetime.now(timezone.utc)
    rows = [flatten(r) for r in
            db.table("work_orders").select(WO_SELECT).in_("status", list(OPEN_STATUSES))
            .order("respond_by").execute().data]
    emergencies = [r for r in rows if r["urgency"] == "emergency"]
    overdue = []
    for r in rows:
        why = is_overdue(r, now)
        if why:
            overdue.append({**r, "overdue_reason": why})
    pending = [r for r in rows if r["status"] in ("new", "pending_review")]

    day = now.astimezone(LOCAL_TZ)
    subject = (f"Morning digest {day:%a %b} {day.day}: "
               f"{len(emergencies)} open {'emergency' if len(emergencies) == 1 else 'emergencies'}, "
               f"{len(overdue)} overdue, {len(pending)} waiting for review")

    def line(r: dict, extra: str = "") -> str:
        where = r["property_name"] + (f" {r['unit_number']}" if r["unit_number"] else "")
        return f"{r['label']} · {where} · {r['urgency']} · {STATUS_WORDS[r['status']]} · {r['description']}{extra}"

    text_parts = [subject, ""]
    for title, items, extra in [
        ("Open emergencies", emergencies, lambda r: ""),
        ("Overdue", overdue, lambda r: f" ({r['overdue_reason']})"),
        ("Waiting for review", pending, lambda r: f" (respond by {local_time(r['respond_by'])})"),
    ]:
        text_parts.append(f"{title}: {len(items)}")
        text_parts += [f"- {line(r, extra(r))}" for r in items] or ["- none"]
        text_parts.append("")
    if queue_url:
        text_parts.append(f"Approval queue: {queue_url}")

    e = html.escape

    def section(title: str, items: list[dict], extra) -> str:
        if not items:
            body = '<p style="color:#64748b;margin:4px 0 0">None.</p>'
        else:
            lis = "".join(
                f'<li style="margin:6px 0"><b>{e(r["label"])}</b> · {e(r["property_name"])}'
                f'{" " + e(r["unit_number"]) if r["unit_number"] else ""} · '
                f'<span style="color:{URGENCY_COLOURS[r["urgency"]]}">{e(r["urgency"])}</span> · '
                f'{e(STATUS_WORDS[r["status"]])}<br><span style="color:#334155">{e(r["description"])}</span>'
                f'{"<br><span style=color:#be123c>" + e(extra(r)) + "</span>" if extra(r) else ""}</li>'
                for r in items
            )
            body = f'<ul style="margin:4px 0 0 18px;padding:0">{lis}</ul>'
        return f'<h3 style="margin:20px 0 0;font-size:16px">{e(title)} ({len(items)})</h3>{body}'

    html_body = (
        '<div style="font-family:Segoe UI,Arial,sans-serif;max-width:640px;color:#0f172a">'
        f'<h2 style="margin:0;font-size:20px">Morning digest</h2>'
        f'<p style="margin:4px 0 0;color:#64748b">{e(now.astimezone(LOCAL_TZ).strftime("%A %B %d"))}</p>'
        + section("Open emergencies", emergencies, lambda r: "")
        + section("Overdue", overdue, lambda r: r["overdue_reason"])
        + section("Waiting for review", pending, lambda r: f"respond by {local_time(r['respond_by'])}")
        + (f'<p style="margin-top:24px"><a href="{e(queue_url)}">Open the approval queue</a></p>' if queue_url else "")
        + "</div>"
    )
    return {
        "counts": {"open_emergencies": len(emergencies), "overdue": len(overdue), "pending_review": len(pending)},
        "subject": subject,
        "text": "\n".join(text_parts),
        "html": html_body,
    }
