"""Phase 4 retrieval score: does the search bring back the right sections?

    uv run scripts/eval_retrieval.py              score the real search (database defaults)
    uv run scripts/eval_retrieval.py -v           also list every question
    uv run scripts/eval_retrieval.py --compare    meaning-only vs keywords-only vs hybrid
                                                  at several keyword weights (the README table)
    uv run scripts/eval_retrieval.py --keyword-weight 0.25 --floor 0.85
                                                  try other settings without changing the database

No AI involved: it embeds each question with gte-small, calls match_chunks
logged in as the demo users, and checks the results against
evals/questions.yaml. GitHub Actions runs it on every push.

A question passes when:
  answerable (lookup, two_doc, property, outdated)
      an expected section is in the top 5 (two_doc: one from each list),
      and no retired-version text (wrong_facts) is in the top 5
  unanswerable   the search says "no strong match" (returns nothing)
  forbid         a forbidden document never appears, even with the floor off

The score is the share of questions that pass. Also reported, not part of
the score: right section FIRST, mean reciprocal rank (1 for first place,
1/2 for second ...), and key facts found in the top 5 chunks' text.
"""

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field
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
TYPES = ["lookup", "two_doc", "property", "outdated", "unanswerable", "access"]
TYPE_NAMES = {
    "lookup": "Direct lookups",
    "two_doc": "Two-document answers",
    "property": "Property-specific rules",
    "outdated": "Outdated-version traps",
    "unanswerable": "Not covered (no strong match)",
    "access": "Role checks",
}


@dataclass
class Config:
    """One way of running the search. None = the database default."""
    name: str
    keyword_weight: float | None = None
    semantic_weight: float | None = None
    floor: float | None = None
    keywords_only: bool = False

    def tuning(self) -> dict:
        t = {}
        if self.keyword_weight is not None:
            t["keyword_weight"] = self.keyword_weight
        if self.semantic_weight is not None:
            t["semantic_weight"] = self.semantic_weight
        return t


@dataclass
class Outcome:
    case: dict
    passed: bool
    problems: list[str] = field(default_factory=list)
    rank: int | None = None          # position of the first expected section (1 = first)
    facts_found: int = 0
    facts_total: int = 0
    best_similarity: float = 0.0
    top: list[str] = field(default_factory=list)


def position(hits, sections: list[str]) -> int | None:
    """1-based position of the first hit whose section starts with one of `sections`."""
    for i, h in enumerate(hits, 1):
        if any(h.section_path.startswith(s) for s in sections):
            return i
    return None


class Runner:
    def __init__(self, cases: list[dict]):
        self.cases = cases
        self.url = require("SUPABASE_URL")
        self.key = require("SUPABASE_PUBLISHABLE_KEY")
        self.password = require("DEMO_USER_PASSWORD")
        self.clients: dict[str, object] = {}
        self.property_ids: dict[tuple[str, str], str | None] = {}
        self.embedder = get_embedder()
        self.vectors = self.embedder.embed([c["q"] for c in cases])

    def client_for(self, email: str):
        if email not in self.clients:
            c = create_client(self.url, self.key)
            c.auth.sign_in_with_password({"email": email, "password": self.password})
            self.clients[email] = c
        return self.clients[email]

    def property_id(self, client, email: str, name: str | None):
        if not name:
            return None
        if (email, name) not in self.property_ids:
            pid = find_property_id(client, name)
            if pid is None:
                sys.exit(f"Property {name!r} not found for {email}. Did scripts/seed_users.py run?")
            self.property_ids[(email, name)] = pid
        return self.property_ids[(email, name)]

    def run(self, config: Config) -> list[Outcome]:
        return [self.check(case, vector, config) for case, vector in zip(self.cases, self.vectors)]

    def check(self, case: dict, vector, config: Config) -> Outcome:
        email = case.get("as", "admin@example.com")
        client = self.client_for(email)
        prop = self.property_id(client, email, case.get("property"))
        tuning = config.tuning()

        # Floor off and up to 50 rows: for forbidden documents and scores.
        everything = search(client, case["q"], self.embedder, property_id=prop, match_count=50,
                            min_similarity=0, vector=vector, tuning=tuning).hits
        # The real search, as the assistant will call it.
        real = search(client, case["q"], self.embedder, property_id=prop,
                      match_count=50 if config.keywords_only else TOP,
                      min_similarity=config.floor, vector=vector, tuning=tuning)
        hits = real.hits
        if config.keywords_only:
            hits = [h for h in hits if h.keyword_rank is not None]
        hits = hits[:TOP]

        out = Outcome(case=case, passed=True,
                      best_similarity=max((h.similarity for h in everything), default=0.0),
                      top=[h.section_path for h in hits])

        forbidden = sorted({h.document_title for h in everything} & set(case.get("forbid", [])))
        if forbidden:
            out.problems.append(f"saw forbidden document {forbidden[0]!r}")

        if case["type"] == "unanswerable":
            if real.strong:
                out.problems.append(f"should be 'no strong match' but returned {hits[0].section_path if hits else '?'}")
        elif "expect" in case:
            if not real.strong:
                out.problems.append("said 'no strong match'")
            out.rank = position(hits, case["expect"])
            if out.rank is None:
                out.problems.append("expected section not in top 5")
            if "expect_also" in case:
                also = position(hits, case["expect_also"])
                if also is None:
                    out.problems.append("second document's section not in top 5")
                elif out.rank is not None:
                    out.rank = min(out.rank, also)
            text = "\n".join(h.content for h in hits).lower()
            for wrong in case.get("wrong_facts", []):
                if wrong.lower() in text:
                    out.problems.append(f"retired text in top 5: {wrong!r}")
            facts = case.get("key_facts", [])
            out.facts_total = len(facts)
            out.facts_found = sum(f.lower() in text for f in facts)

        out.passed = not out.problems
        return out


@dataclass
class Summary:
    config: Config
    outcomes: list[Outcome]

    @property
    def passed(self) -> int:
        return sum(o.passed for o in self.outcomes)

    @property
    def total(self) -> int:
        return len(self.outcomes)

    @property
    def score(self) -> float:
        return self.passed / self.total

    def answerable(self) -> list[Outcome]:
        return [o for o in self.outcomes if "expect" in o.case]

    def top5(self) -> int:
        return sum(o.rank is not None for o in self.answerable())

    def first(self) -> int:
        return sum(o.rank == 1 for o in self.answerable())

    def mrr(self) -> float:
        a = self.answerable()
        return sum(1 / o.rank for o in a if o.rank) / len(a)

    def facts(self) -> tuple[int, int]:
        a = self.answerable()
        return sum(o.facts_found for o in a), sum(o.facts_total for o in a)

    def by_type(self) -> dict[str, tuple[int, int]]:
        d = defaultdict(lambda: [0, 0])
        for o in self.outcomes:
            d[o.case["type"]][0] += o.passed
            d[o.case["type"]][1] += 1
        return {t: tuple(d[t]) for t in TYPES if t in d}


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({a / b:.0%})" if b else "-"


def report(s: Summary, verbose: bool) -> str:
    lines = []
    for o in s.outcomes:
        if verbose or not o.passed:
            tag = "PASS" if o.passed else "FAIL"
            where = f" #{o.rank}" if o.rank else ""
            lines.append(f"{tag}  {o.case['id']:<28} best {o.best_similarity:.3f}{where}  {o.case['q']}")
            for p in o.problems:
                lines.append(f"        {p}")
            if not o.passed:
                for i, t in enumerate(o.top[:3], 1):
                    lines.append(f"        {i}. {t}")
    found, total = s.facts()
    n = len(s.answerable())
    lines += [
        "",
        f"Retrieval score ({s.config.name}): {s.passed} of {s.total} questions pass = {s.score:.0%}",
        "",
    ]
    for t, (a, b) in s.by_type().items():
        lines.append(f"  {TYPE_NAMES[t]:<32} {pct(a, b)}")
    lines += [
        "",
        f"  Answerable questions: right section in top 5 {pct(s.top5(), n)}, "
        f"first {pct(s.first(), n)}, MRR {s.mrr():.2f}",
        f"  Key facts present in the top 5 chunks: {pct(found, total)}",
    ]
    ans = [o.best_similarity for o in s.answerable()]
    un = [o.best_similarity for o in s.outcomes if o.case["type"] == "unanswerable"]
    if ans and un:
        lines.append(f"  Best meaning score: answerable lowest {min(ans):.3f}, "
                     f"not-covered highest {max(un):.3f} (when these overlap, the floor alone can't separate them)")
    return "\n".join(lines)


def markdown(summaries: list[Summary], title: str) -> str:
    """GitHub-flavoured table for the Actions summary page and the README."""
    main = summaries[0]
    out = [f"## {title}", ""]
    if len(summaries) == 1:
        out += [f"**{main.passed} of {main.total} questions pass ({main.score:.0%})**", "",
                "| Question type | Pass |", "|---|---|"]
        for t, (a, b) in main.by_type().items():
            out.append(f"| {TYPE_NAMES[t]} | {pct(a, b)} |")
        n = len(main.answerable())
        found, total = main.facts()
        out += ["", f"Answerable questions: right section in top 5 {pct(main.top5(), n)}, "
                f"first {pct(main.first(), n)}, MRR {main.mrr():.2f}. "
                f"Key facts in the top 5 chunks: {pct(found, total)}."]
        failed = [o for o in main.outcomes if not o.passed]
        if failed:
            out += ["", "<details><summary>Failing questions</summary>", ""]
            for o in failed:
                out.append(f"- `{o.case['id']}` {o.case['q']}: {'; '.join(o.problems)}")
            out += ["", "</details>"]
    else:
        n = len(main.answerable())
        out += ["| Search | Score (all questions) | Right section in top 5 | Right section first | MRR |",
                "|---|---|---|---|---|"]
        for s in summaries:
            out.append(f"| {s.config.name} | {pct(s.passed, s.total)} | {pct(s.top5(), n)} | "
                       f"{pct(s.first(), n)} | {s.mrr():.2f} |")
    return "\n".join(out) + "\n"


def compare_configs(floor: float | None) -> list[Config]:
    configs = [
        Config("Meaning only (vector)", keyword_weight=0, floor=floor),
        Config("Keywords only", semantic_weight=0, floor=floor, keywords_only=True),
    ]
    for w in (0.25, 0.5, 0.75, 1.0):
        configs.append(Config(f"Hybrid, keyword weight {w}", keyword_weight=w, floor=floor))
    return configs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", default=str(ROOT / "evals" / "questions.yaml"))
    parser.add_argument("--compare", action="store_true", help="compare search methods and keyword weights")
    parser.add_argument("--keyword-weight", type=float, help="override keyword_weight")
    parser.add_argument("--floor", type=float, help="override the score floor (min_similarity)")
    parser.add_argument("--min-score", type=float, default=0.0,
                        help="exit with an error when the score is below this (0 to 1); CI uses it")
    parser.add_argument("--summary", help="append a Markdown summary to this file (GitHub Actions)")
    parser.add_argument("--json", help="write per-question results to this file")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    cases = yaml.safe_load(Path(args.file).read_text(encoding="utf-8"))["questions"]
    runner = Runner(cases)

    real = Config("database defaults" if args.keyword_weight is None and args.floor is None else "custom",
                  keyword_weight=args.keyword_weight, floor=args.floor)
    main_summary = Summary(real, runner.run(real))
    print(report(main_summary, args.verbose))
    md = markdown([main_summary], "Retrieval score")

    if args.compare:
        summaries = [Summary(c, runner.run(c)) for c in compare_configs(args.floor)]
        table = markdown(summaries, "Meaning vs keywords vs hybrid (same questions, same floor)")
        print("\n" + table)
        md += "\n" + table

    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as f:
            f.write(md + "\n")
    if args.json:
        Path(args.json).write_text(json.dumps({
            "score": main_summary.score, "passed": main_summary.passed, "total": main_summary.total,
            "questions": [{"id": o.case["id"], "type": o.case["type"], "passed": o.passed,
                           "rank": o.rank, "problems": o.problems,
                           "best_similarity": round(o.best_similarity, 4), "top": o.top}
                          for o in main_summary.outcomes],
        }, indent=2), encoding="utf-8")

    if main_summary.score < args.min_score:
        print(f"\nScore {main_summary.score:.0%} is below the minimum {args.min_score:.0%}.")
        sys.exit(1)


if __name__ == "__main__":
    main()
