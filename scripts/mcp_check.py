"""Check the MCP server works before connecting Claude Desktop.

    uv run scripts/mcp_check.py
    uv run scripts/mcp_check.py "Can I keep a 60 pound dog?" --property "Maple Court"

Starts mcp_server/server.py the same way Claude Desktop does (a child
process talking MCP over stdin/stdout), lists its tools, then calls each
one: a search, a whole document, and verify_answer on a correct draft and
on a draft with a made-up number and a made-up source. Then the work-order
tools (phase 8): a unit lookup and the open work orders. No AI involved.

    uv run scripts/mcp_check.py --draft-work-order

also drafts one work order (pending review) to prove create_work_order works.
It stays in the queue, so reject it there afterwards.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "mcp_server" / "server.py"


def payload(result) -> dict:
    data = getattr(result, "structured_content", None) or getattr(result, "structuredContent", None)
    if isinstance(data, dict) and set(data) == {"result"}:
        data = data["result"]
    if data is None:
        text = "".join(getattr(c, "text", "") for c in result.content)
        try:
            data = json.loads(text)
        except ValueError:
            data = {"text": text}
    if getattr(result, "is_error", False) or getattr(result, "isError", False):
        sys.exit(f"Tool error: {data}")
    return data


async def run(question: str, prop: str | None, draft: bool = False) -> None:
    env = {**os.environ, "HF_HUB_OFFLINE": os.environ.get("HF_HUB_OFFLINE", "1")}
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)], env=env)
    async with Client(params, read_timeout_seconds=180) as client:
        tools = await client.list_tools()
        print("Tools:", ", ".join(t.name for t in tools.tools), "\n")

        args = {"question": question, **({"property": prop} if prop else {})}
        found = payload(await client.call_tool("search_policies", args))
        print(f"search_policies: {question!r} -> {found['status']}")
        for r in found.get("results", []):
            print(f"  [{r['source_id']}] {r['section']}  {r['pages'] or ''}  (v{r['version']}, "
                  f"{r['applies_to']}, match {r['match_strength']})")
        if found.get("coverage_warning"):
            print("  coverage warning:", found["coverage_warning"])
        if found["status"] != "found":
            return
        top = found["results"][0]

        doc = payload(await client.call_tool("get_document", {"source_id": top["source_id"]}))
        print(f"\nget_document {top['source_id']}: {doc['document']} v{doc['version']}, "
              f"{len(doc['sections'])} sections, current={doc['is_current']}")

        # A correct draft: quote a sentence of the top result with its citation.
        sentence = next((s for s in top["text"].split(". ") if any(ch.isdigit() for ch in s)),
                        top["text"].split(". ")[0])
        good = f"{sentence.strip().rstrip('.')}. [{top['source_id']}]"
        ok = payload(await client.call_tool("verify_answer", {"draft": good, "cited_ids": [top["source_id"]]}))
        print(f"\nverify_answer, correct draft -> ok={ok['ok']}, numbers checked {ok['numbers_checked']}")
        for p in ok["problems"]:
            print("  problem:", p)

        bad = f"The fee is $9,999 and it is due within 77 days [{top['source_id']}]. See also [S999999]."
        nok = payload(await client.call_tool("verify_answer", {"draft": bad}))
        print(f"verify_answer, made-up draft -> ok={nok['ok']} (should be False)")
        for p in nok["problems"]:
            print("  problem:", p)

        if not (ok["ok"] and not nok["ok"]):
            sys.exit("\nSomething is off: the checks above didn't come out as expected.")

        # Phase 8: work orders. Needs scripts/seed_work_orders.py to have run.
        names = {t.name for t in tools.tools}
        if {"lookup_unit", "list_work_orders", "create_work_order"} - names:
            sys.exit("\nThe work-order tools are missing.")
        unit = payload(await client.call_tool("lookup_unit", {"property": "Maple Court", "unit": "204"}))
        print(f"\nlookup_unit Maple Court 204 -> {unit['status']}", end="")
        if unit["status"] == "found":
            tenants = unit["tenants"] if isinstance(unit["tenants"], list) else []
            print(f": {', '.join(t['name'] for t in tenants) or 'no tenant'}, "
                  f"{len(unit['open_work_orders'])} open work orders")
        else:
            print(f" ({unit.get('message')})")
        listed = payload(await client.call_tool("list_work_orders", {"status": "open"}))
        print(f"list_work_orders open -> {listed.get('count', 0)}")
        for w in listed.get("work_orders", [])[:5]:
            print(f"  {w['work_order']} {w['urgency']:<9} {w['status']:<14} {w['property']} {w['unit'] or ''}: "
                  f"{w['description'][:50]}")
        if draft:
            made = payload(await client.call_tool("create_work_order", {
                "property": "Maple Court", "unit": "204",
                "description": "Check from mcp_check.py: the bathroom light fixture is out"}))
            if made.get("status") != "drafted" or made["work_order"]["status"] != "pending_review":
                sys.exit(f"create_work_order failed: {made}")
            print(f"create_work_order -> {made['work_order']['work_order']}, {made['work_order']['urgency']}, "
                  f"{made['work_order']['status']} ({made['work_order']['urgency_rule']})")
        if unit["status"] != "found":
            sys.exit("\nlookup_unit found nothing. Did you run scripts/seed_work_orders.py?")
        print("\nAll good. Connect Claude Desktop next (docs/mcp.md, step 4).")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", nargs="?", default="A tenant clogged the kitchen drain with grease. Who pays?")
    parser.add_argument("--property")
    parser.add_argument("--draft-work-order", action="store_true",
                        help="also draft one work order (pending review) with create_work_order")
    args = parser.parse_args()
    asyncio.run(run(args.question, args.property, args.draft_work_order))


if __name__ == "__main__":
    main()
