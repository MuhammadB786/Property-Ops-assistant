"""Phase 8: the work-order tools for Claude Desktop.

    lookup_unit         a unit: its current tenant, lease dates, open work orders
    list_work_orders    work orders by property and status
    create_work_order   drafts one, ALWAYS as pending review

They run as the MCP login (like the document tools), so row-level security
decides which properties Claude can see, and drafting goes through the
database function public.create_work_order, which checks the login works
on that property and forces the status to pending review. Urgency comes
from the same rules as the tenant form (backend/intake/rules.py), so the
same request gets the same level whichever way it arrives. No tool can
approve: a person does that in the approval queue or from the email.
"""

from __future__ import annotations

from datetime import datetime, timezone

from postgrest.exceptions import APIError

from backend.intake.rules import classify
from backend.intake.service import (
    LOCAL_TZ,
    OPEN_STATUSES,
    WO_SELECT,
    IntakeError,
    current_tenants,
    find_property,
    find_unit,
    flatten,
    is_overdue,
    local_time,
    rule_source,
)

from .staff_login import StaffLogin

STATUSES = ("new", "pending_review", "approved", "assigned", "completed", "rejected")


def summary(row: dict, now: datetime) -> dict:
    """A work order the way Claude should read it."""
    return {
        "work_order": row["label"],
        "status": row["status"],
        "urgency": row["urgency"],
        "category": row["category"],
        "property": row["property_name"],
        "unit": row["unit_number"],
        "tenant": row["tenant_name"],
        "description": row["description"],
        "urgency_rule": row["matched_rule"],
        "rule_source_id": row["rule_source_id"],
        "reported": local_time(row["created_at"]),
        "respond_by": local_time(row["respond_by"]),
        "on_site_by": local_time(row["on_site_by"]),
        "overdue": is_overdue(row, now),
        "decision_note": row["decision_note"],
    }


class WorkOrderTools:
    def __init__(self, login: StaffLogin) -> None:
        self.login = login

    def lookup_unit(self, property_name: str, unit: str) -> dict:
        client = self.login.client()
        try:
            prop = find_property(client, property_name)
        except IntakeError as exc:
            return {"status": "not_found", "message": f"{exc} (Only properties this login works on are listed.)"}
        found = find_unit(client, prop["id"], unit)
        if not found:
            units = client.table("units").select("unit_number").eq("property_id", prop["id"]).order("unit_number").execute().data
            return {"status": "not_found", "message": f"No unit {unit!r} at {prop['name']}.",
                    "units_on_file": [u["unit_number"] for u in units]}
        tenants = current_tenants(client, [found["id"]])
        now = datetime.now(timezone.utc)
        rows = [flatten(r) for r in client.table("work_orders").select(WO_SELECT)
                .eq("unit_id", found["id"]).order("created_at", desc=True).limit(20).execute().data]
        return {
            "status": "found",
            "property": prop["name"],
            "unit": found["unit_number"],
            "tenants": [
                {"name": t["full_name"], "email": t["email"], "phone": t["phone"],
                 "lease_start": t["lease_start"], "lease_end": t["lease_end"]}
                for t in tenants
            ] or "no current tenant on file",
            "open_work_orders": [summary(r, now) for r in rows if r["status"] in OPEN_STATUSES],
            "closed_work_orders": [summary(r, now) for r in rows if r["status"] not in OPEN_STATUSES][:5],
        }

    def list_work_orders(self, property_name: str | None, status: str | None, limit: int = 20) -> dict:
        client = self.login.client()
        query = client.table("work_orders").select(WO_SELECT)
        prop = None
        if property_name:
            try:
                prop = find_property(client, property_name)
            except IntakeError as exc:
                return {"status": "not_found", "message": str(exc)}
            query = query.eq("property_id", prop["id"])
        status = (status or "open").strip().lower().replace(" ", "_")
        if status == "open":
            query = query.in_("status", list(OPEN_STATUSES))
        elif status in STATUSES:
            query = query.eq("status", status)
        elif status not in ("all", "overdue"):
            return {"status": "error", "message": f"status must be open, overdue, all or one of {', '.join(STATUSES)}."}
        if status == "overdue":
            query = query.in_("status", list(OPEN_STATUSES))
        rows = [flatten(r) for r in query.order("created_at", desc=True).limit(200).execute().data]
        now = datetime.now(timezone.utc)
        if status == "overdue":
            rows = [r for r in rows if is_overdue(r, now)]
        order = {"emergency": 0, "urgent": 1, "routine": 2}
        rows.sort(key=lambda r: (order[r["urgency"]], r["respond_by"]))
        limit = max(1, min(int(limit or 20), 50))
        return {
            "status": "found" if rows else "none",
            "filter": {"property": prop["name"] if prop else "all properties this login works on", "status": status},
            "count": len(rows),
            "work_orders": [summary(r, now) for r in rows[:limit]],
            "note": "Approving and rejecting happens in the web app's approval queue or the approval email, not here.",
        }

    def create_work_order(self, property_name: str, unit: str | None, description: str) -> dict:
        client = self.login.client()
        try:
            prop = find_property(client, property_name)
        except IntakeError as exc:
            return {"status": "error", "message": str(exc)}
        found = find_unit(client, prop["id"], unit) if unit else None
        if unit and not found:
            return {"status": "error", "message": f"No unit {unit!r} at {prop['name']}. Use lookup_unit to check."}
        tenants = current_tenants(client, [found["id"]]) if found else []
        today = datetime.now(timezone.utc).astimezone(LOCAL_TZ).date()
        c = classify(description, today)
        source = rule_source(client, c.rule_section)
        try:
            data = client.rpc("create_work_order", {
                "p_property_id": prop["id"],
                "p_description": description,
                "p_urgency": c.urgency,
                "p_unit_id": found["id"] if found else None,
                "p_tenant_id": tenants[0]["id"] if len(tenants) == 1 else None,
                "p_category": c.category,
                "p_matched_rule": c.matched_rule,
                "p_rule_section": c.rule_section,
                "p_rule_source_id": source["source_id"] if source else None,
                "p_source": "claude",
                "p_actor_label": f"Claude Desktop ({self.login.email})",
            }).execute().data
        except APIError as exc:
            return {"status": "error", "message": exc.message}
        row = data[0] if isinstance(data, list) else data
        full = flatten(client.table("work_orders").select(WO_SELECT).eq("id", row["id"]).execute().data[0])
        return {
            "status": "drafted",
            "work_order": summary(full, datetime.now(timezone.utc)),
            "also_matched": c.also_matched,
            "next_step": "It is PENDING REVIEW. A manager approves or rejects it in the approval queue "
                         "(web app) before any work is done. Tell the user that.",
        }
