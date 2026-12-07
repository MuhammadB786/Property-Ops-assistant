"""Load the fictional units, tenants and sample work orders (phase 8).

Reads seed/work_orders.yaml. Safe to run more than once: units and tenants
keep fixed ids, and a sample work order is only added if no work order with
the same description exists. Uses the SECRET key, so run it only on your
own machine.

    uv run scripts/seed_work_orders.py
"""

import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml
from supabase import create_client

from settings import require

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.intake.rules import classify  # noqa: E402
from backend.intake.service import rule_source  # noqa: E402

NAMESPACE = uuid.UUID("6f1d3c52-8e0a-4f5b-9a77-2b8c0d4e1a90")


def fixed_id(*parts: str) -> str:
    return str(uuid.uuid5(NAMESPACE, "/".join(parts)))


def main() -> None:
    db = create_client(require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY"))
    data = yaml.safe_load((ROOT / "seed" / "work_orders.yaml").read_text(encoding="utf-8"))
    properties = {p["name"]: p["id"] for p in db.table("properties").select("id, name").execute().data}

    units, tenants = [], []
    for prop_name, rows in data["units"].items():
        if prop_name not in properties:
            sys.exit(f"Property {prop_name!r} not found. Did supabase/seed.sql run?")
        for row in rows:
            unit_id = fixed_id(prop_name, str(row["unit"]))
            units.append({"id": unit_id, "property_id": properties[prop_name],
                          "unit_number": str(row["unit"]), "bedrooms": row.get("bedrooms")})
            if t := row.get("tenant"):
                tenants.append({"id": fixed_id(prop_name, str(row["unit"]), t["email"]), "unit_id": unit_id,
                                "full_name": t["name"], "email": t["email"], "phone": t.get("phone"),
                                "lease_start": str(t["lease_start"]), "lease_end": str(t["lease_end"]),
                                "is_current": True})
    db.table("units").upsert(units).execute()
    db.table("tenants").upsert(tenants).execute()
    print(f"units:   {len(units)}")
    print(f"tenants: {len(tenants)}")

    added = 0
    now = datetime.now(timezone.utc)
    for wo in data["work_orders"]:
        exists = db.table("work_orders").select("id").eq("description", wo["description"]).execute().data
        if exists:
            continue
        reported = now - timedelta(hours=wo["hours_ago"])
        unit_id = fixed_id(wo["property"], str(wo["unit"]))
        tenant = next((t for t in tenants if t["unit_id"] == unit_id), None)
        c = classify(wo["description"], reported.date())
        source = rule_source(db, c.rule_section)  # None until ingest_seed.py has run
        targets = db.rpc("response_targets", {"level": c.urgency, "start_at": reported.isoformat()}).execute().data
        targets = targets[0] if isinstance(targets, list) else targets
        row = db.table("work_orders").insert({
            "property_id": properties[wo["property"]], "unit_id": unit_id,
            "tenant_id": tenant["id"] if tenant else None, "source": wo["source"],
            "reporter_name": tenant["full_name"] if tenant else None,
            "reporter_email": tenant["email"] if tenant else None,
            "description": wo["description"], "category": c.category, "urgency": c.urgency,
            "matched_rule": c.matched_rule, "rule_section": c.rule_section,
            "rule_source_id": source["source_id"] if source else None,
            "status": wo["status"], "respond_by": targets["respond_by"], "on_site_by": targets["on_site_by"],
            "created_at": reported.isoformat(),
        }).execute().data[0]
        history = ["pending_review"] + {"pending_review": [], "approved": ["approved"],
                                        "completed": ["approved", "assigned", "completed"]}[wo["status"]]
        db.table("work_order_events").insert([
            {"work_order_id": row["id"], "from_status": prev, "to_status": status,
             "actor_label": "Sample data", "created_at": (reported + timedelta(hours=i)).isoformat(),
             "note": "Drafted; waiting for review" if i == 0 else None}
            for i, (prev, status) in enumerate(zip([None, *history], history))
        ]).execute()
        added += 1
    print(f"sample work orders added: {added}")


if __name__ == "__main__":
    main()
