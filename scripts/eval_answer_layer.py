"""Phase 5 checks on the answer layer, no AI involved.

    uv run scripts/eval_answer_layer.py        summary
    uv run scripts/eval_answer_layer.py -v     every question

Runs the 55 questions in evals/questions.yaml through the MCP server's own
code (mcp_server/library.py), as each question's demo login, and reports:

1. Not-covered questions caught. The phase 4 search returns "no strong
   match" for 6 of 8. search_policies adds a coverage warning when a
   question word appears in no document at all ("Bitcoin", "vacation"),
   which catches near-topic questions the score floor lets through.
2. False alarms. Answerable questions that get a coverage warning anyway.
   Claude is told to weigh the warning, not obey it blindly, but fewer is
   better.
3. verify_answer on drafts built from each question's key facts: the
   correct draft (fact + the source that holds it) must pass, and the same
   draft with its number changed must fail. The script fails if either
   goes wrong even once (GitHub Actions runs it on every push).
"""

import argparse
import os
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.ingest.embedding import Embedder  # noqa: E402
from mcp_server.library import Library  # noqa: E402
from mcp_server.staff_login import StaffLogin  # noqa: E402

ANSWERABLE = {"lookup", "two_doc", "property", "outdated"}


def library_for(email: str, embedder: Embedder, cache: dict) -> Library:
    if email not in cache:
        os.environ["MCP_LOGIN_EMAIL"] = email
        os.environ["MCP_LOGIN_PASSWORD"] = ""  # demo logins use DEMO_USER_PASSWORD
        cache[email] = Library(StaffLogin(), embedder)
    return cache[email]


def bump(number: str) -> str:
    """'$50' -> '$57': a wrong number that keeps the same shape."""
    m = re.search(r"\d[\d,]*", number)
    value = int(m.group().replace(",", "")) + 7
    new = f"{value:,}" if "," in m.group() else str(value)
    return number[: m.start()] + new + number[m.end():]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    questions = yaml.safe_load((ROOT / "evals" / "questions.yaml").read_text(encoding="utf-8"))["questions"]
    embedder, cache = Embedder(), {}
    caught = uncovered = false_alarms = answerable = 0
    good_pass = good_total = bad_fail = bad_total = 0
    failures = []

    for q in questions:
        lib = library_for(q.get("as", "admin@example.com"), embedder, cache)
        res = lib.search_policies(q["q"], q.get("property"), 5)
        warned = res.get("words_not_in_any_document") or []
        label = res["status"] + (f", warning: {', '.join(warned)}" if warned else "")

        if q["type"] == "unanswerable":
            uncovered += 1
            ok = res["status"] == "no_strong_match" or bool(warned)
            caught += ok
            if not ok:
                failures.append(f"not caught: {q['id']} ({q['q']})")
        elif q["type"] in ANSWERABLE:
            answerable += 1
            if warned:
                false_alarms += 1
                failures.append(f"false alarm: {q['id']} ({q['q']}) -> {', '.join(warned)}")

        # verify_answer on drafts made from the key facts that carry a number.
        for fact in q.get("key_facts", []):
            if not re.search(r"\d", fact):
                continue
            holder = next((r for r in res.get("results", []) if fact.lower() in r["text"].lower()), None)
            if holder is None:
                continue
            draft = f"Per our documents, the answer is {fact} [{holder['source_id']}]."
            good_total += 1
            good = lib.verify_answer(draft, [holder["source_id"]])
            good_pass += good["ok"]
            if not good["ok"]:
                failures.append(f"verify rejected a correct draft: {q['id']}: {good['problems']}")
            wrong = re.sub(r"\$?\d[\d,]*(?:\.\d+)?", lambda m: bump(m.group()), draft.split("[")[0], count=1)
            wrong = wrong + f"[{holder['source_id']}]."
            bad_total += 1
            bad = lib.verify_answer(wrong, [holder["source_id"]])
            bad_fail += not bad["ok"]
            if bad["ok"]:
                failures.append(f"verify passed a wrong number: {q['id']}: {wrong}")

        if args.verbose:
            print(f"{q['id']:28} {q['type']:13} {label}")

    print(f"\nNot-covered questions caught (no strong match or coverage warning): {caught}/{uncovered}")
    print(f"Answerable questions with a coverage warning (false alarms):        {false_alarms}/{answerable}")
    print(f"verify_answer passed correct drafts:                                {good_pass}/{good_total}")
    print(f"verify_answer rejected drafts with a changed number:                {bad_fail}/{bad_total}")
    if failures:
        print("\nDetails:")
        for f in failures:
            print("  " + f)
    # verify_answer is plain code, so it must be right every time.
    if good_pass < good_total or bad_fail < bad_total:
        sys.exit("verify_answer got a draft wrong (see Details).")


if __name__ == "__main__":
    main()
