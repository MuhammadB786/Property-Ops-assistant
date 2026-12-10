"""Phase 3 'done' check: run the hand-tested questions in
evals/hand_tests.yaml and show whether the right section comes up.

    uv run scripts/hand_test.py               all questions, summary at the end
    uv run scripts/hand_test.py -v            also print the top 3 for each
    uv run scripts/hand_test.py --floor 0.85  try a different score floor

Logs in as the demo users (DEMO_USER_PASSWORD from .env), so role and
property rules are tested for real.

It also prints, for comparison, how meaning-only and keyword-only search
would have done on the same questions, and the "best meaning score" of
questions the documents do and don't answer, which is how the score floor
was chosen.
"""

import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root

from supabase import create_client  # noqa: E402

from backend.ingest.embedding import get_embedder  # noqa: E402
from backend.search import find_property_id, search  # noqa: E402
from settings import require  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TOP = 5


def finds(hits, case, top: int = TOP) -> bool:
    """True when one of the expected sections is among the first `top` hits."""
    for h in hits[:top]:
        if any(h.section_path.startswith(e) for e in case["expect"]):
            if "text" not in case or case["text"] in h.content:
                return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", default=str(ROOT / "evals" / "hand_tests.yaml"))
    parser.add_argument("--floor", type=float, help="override the score floor (min_similarity)")
    parser.add_argument("--keyword-weight", type=float, help="override keyword_weight (database default 0.25)")
    parser.add_argument("--rrf-k", type=int, help="override rrf_k (default 60)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    cases = yaml.safe_load(Path(args.file).read_text(encoding="utf-8"))["questions"]
    url, key, password = require("SUPABASE_URL"), require("SUPABASE_PUBLISHABLE_KEY"), require("DEMO_USER_PASSWORD")
    clients: dict[str, object] = {}

    def client_for(email: str):
        if email not in clients:
            c = create_client(url, key)
            c.auth.sign_in_with_password({"email": email, "password": password})
            clients[email] = c
        return clients[email]

    tuning = {}
    if args.keyword_weight is not None:
        tuning["keyword_weight"] = args.keyword_weight
    if args.rrf_k is not None:
        tuning["rrf_k"] = args.rrf_k

    embedder = get_embedder()
    vectors = embedder.embed([c["q"] for c in cases])

    passed = 0
    methods = ("hybrid", "meaning only", "keywords only")
    top5 = dict.fromkeys(methods, 0)
    top1 = dict.fromkeys(methods, 0)
    answerable_best, unanswerable_best = [], []
    failures = []

    for case, vector in zip(cases, vectors):
        email = case.get("as", "admin@example.com")
        client = client_for(email)
        prop_id = find_property_id(client, case["property"]) if case.get("property") else None

        # The real thing: default floor, top 5.
        real = search(client, case["q"], embedder, property_id=prop_id, match_count=TOP,
                      min_similarity=args.floor, vector=vector, tuning=tuning)
        # Floor off and every candidate, to compare search methods and see scores.
        everything = search(client, case["q"], embedder, property_id=prop_id, match_count=50,
                            min_similarity=0, vector=vector, tuning=tuning).hits
        best = max((h.similarity for h in everything), default=0.0)

        problems = []
        forbidden = [h.document_title for h in everything if h.document_title in case.get("forbid", [])]
        if forbidden:
            problems.append(f"saw forbidden document {forbidden[0]!r}")

        if "expect" in case:
            answerable_best.append(best)
            if not real.strong:
                problems.append("said 'no strong match'")
            elif not finds(real.hits, case):
                problems.append("right section not in top 5")
            orders = {
                "hybrid": everything,
                "meaning only": sorted(everything, key=lambda h: h.vector_rank),
                "keywords only": sorted((h for h in everything if h.keyword_rank), key=lambda h: h.keyword_rank),
            }
            for name, hits in orders.items():
                top5[name] += finds(hits, case)
                top1[name] += finds(hits, case, top=1)
        elif "forbid" not in case:
            unanswerable_best.append(best)
            if real.strong:
                problems.append(f"should be 'no strong match' but returned {real.hits[0].citation}")

        ok = not problems
        passed += ok
        tag = "PASS" if ok else "FAIL"
        extra = f" [{case['property']}]" if case.get("property") else ""
        print(f"{tag}  best {best:.3f}  {case['q']}{extra}  (as {email.split('@')[0]})")
        if not ok:
            failures.append(case["q"])
            for p in problems:
                print(f"      {p}")
        if args.verbose or not ok:
            for h in real.hits[:3]:
                print(f"      {h.similarity:.3f}  {h.citation}")

    n_answerable = len(answerable_best)
    print(f"\n{passed} of {len(cases)} checks pass.")
    print(f"\nRight section found, out of {n_answerable} answerable questions (score floor off):")
    print(f"  {'':<14} {'top 5':>10} {'first':>10}")
    for name in methods:
        a, b = top5[name], top1[name]
        print(f"  {name:<14} {a:>3} ({a / n_answerable:>4.0%}) {b:>3} ({b / n_answerable:>4.0%})")
    if answerable_best and unanswerable_best:
        print("\nBest meaning score (helps pick the score floor):")
        print(f"  answerable questions:      lowest {min(answerable_best):.3f}")
        print(f"  questions not covered:     highest {max(unanswerable_best):.3f}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
