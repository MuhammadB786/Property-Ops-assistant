"""verify_answer's checks. Plain Python, no database, no AI.

Claude sends its draft answer. For every source id the draft cites ([S26]),
this checks that the id really came back from search_policies or
get_document in this session, and that every number in the draft (fees,
days, hours, dates, percentages) appears in the text of the source the
sentence cites. A number Claude remembered, rounded or made up fails.

It can't judge meaning: "$50 late fee" passes if the cited text says "$50",
even if the text says it's a deposit. The Project instructions and the
by-hand answer check (evals/answer_check.md) cover that part.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# "[S26]", "[S26, S31]", "[S26, p. 1]" and bare "S26" all count as citations.
SOURCE_ID = re.compile(r"\bS(\d{1,10})\b")
BRACKET = re.compile(r"\[[^\]\n]*\bS\d+[^\]\n]*\]")
# Page and version labels next to a citation are about the source, not claims.
LABELS = re.compile(r"\b(?:pp?\.|pages?|version|v)\s*\d+(?:\s*[-–]\s*\d+)?", re.IGNORECASE)
LIST_MARKER = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+", re.MULTILINE)

# $1,200.50 | 11:59 | 5th | 30% | 2026. Signs and units are dropped; values
# are compared, so "$50.00" in the draft matches "$50" in the source.
NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?(?::\d{2})?(?:st|nd|rd|th)?")

WORD_NUMBERS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "hundred": 100,
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
    "once": 1, "twice": 2, "single": 1, "double": 2, "half": 0.5,
}
WORD_NUMBER = re.compile(r"\b(" + "|".join(WORD_NUMBERS) + r")\b", re.IGNORECASE)

NOT_COVERED = re.compile(
    r"(not covered|don'?t cover|do not cover|doesn'?t cover|does not cover|"
    r"no (?:strong )?match|couldn'?t find|could not find|not in (?:our|the) documents)",
    re.IGNORECASE,
)


def normalize(token: str) -> str:
    """'$1,200.00' -> '1200', '5th' -> '5', '11:59' -> '11:59', '8:00' -> '8'."""
    t = re.sub(r"(st|nd|rd|th)$", "", token.lower()).replace(",", "")
    if ":" in t:
        hours, minutes = t.split(":")
        return str(int(hours)) if minutes == "00" else f"{int(hours)}:{minutes}"
    value = float(t)
    return str(int(value)) if value == int(value) else repr(value)


def numbers_in(text: str, *, include_words: bool = False) -> set[str]:
    found = {normalize(m.group()) for m in NUMBER.finditer(text)}
    if include_words:
        for m in WORD_NUMBER.finditer(text):
            v = WORD_NUMBERS[m.group(1).lower()]
            found.add(str(int(v)) if v == int(v) else repr(v))
    return found


def amounts_in(text: str) -> set[str]:
    """Only money and percentages: '$50', '5%'."""
    out = set()
    for m in NUMBER.finditer(text):
        before = text[max(0, m.start() - 1):m.start()]
        after = text[m.end():m.end() + 1]
        if before == "$" or after == "%":
            out.add(normalize(m.group()))
    return out


def source_ids(text: str) -> list[str]:
    seen: dict[str, None] = {}
    for m in SOURCE_ID.finditer(text):
        seen[f"S{m.group(1)}"] = None
    return list(seen)


def split_sentences(draft: str) -> list[tuple[int, str]]:
    """(paragraph number, sentence) pairs. Lines and list items are
    paragraphs; sentences split at '. ' before a capital letter, so a
    citation after a full stop ("... $50. [S26]") stays with its sentence."""
    out = []
    for p, block in enumerate(re.split(r"\n\s*\n", draft)):
        for line in block.split("\n"):
            line = line.strip()
            if line:
                out.extend((p, part) for part in re.split(r"(?<=[.!?])\s+(?=[A-Z*_\"(])", line))
    return out


@dataclass
class Source:
    """What verify_answer knows about one retrieved chunk."""
    source_id: str
    citation: str
    text: str  # chunk text plus its title, section, pages, version and date
    is_current: bool = True

    @property
    def numbers(self) -> set[str]:
        return numbers_in(self.text, include_words=True)


@dataclass
class Report:
    ok: bool
    cited: list[str]
    numbers_checked: int
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    calculated: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        if self.ok:
            next_step = "Passed. Send the answer as drafted."
        else:
            next_step = (
                "Fix every problem, then call verify_answer again. Change the citation to the "
                "source that holds the number, quote the number exactly as the source has it, "
                "or remove the claim. Never cite an id you didn't get from search_policies or "
                "get_document."
            )
        return {
            "ok": self.ok,
            "cited_sources": self.cited,
            "numbers_checked": self.numbers_checked,
            "problems": self.problems,
            "warnings": self.warnings,
            "calculated_numbers": self.calculated,
            "next_step": next_step,
        }


def verify(draft: str, cited_ids: list[str] | None, retrieved: dict[str, Source],
           question: str | None = None) -> Report:
    """Check a draft against the sources retrieved in this session.

    retrieved maps 'S26' -> Source for every chunk search_policies or
    get_document returned. Numbers in the user's question (their rent, how
    many days late) may appear in the draft without a source."""
    draft = draft or ""
    from_question = numbers_in(question or "")
    in_draft = source_ids(draft)
    listed = [f"S{m}" for i in (cited_ids or []) for m in re.findall(r"\d+", str(i))]
    cited = list(dict.fromkeys(in_draft + listed))
    problems: list[str] = []
    warnings: list[str] = []
    calculated: list[str] = []

    # 1. Every cited id was really retrieved, and is the current version.
    for sid in cited:
        src = retrieved.get(sid)
        if src is None:
            problems.append(
                f"{sid} was not returned by search_policies or get_document in this session. "
                "Search again and cite only ids from the results."
            )
        elif not src.is_current:
            problems.append(f"{sid} is from a retired version of its document. Cite the current version.")
    for sid in listed:
        if sid not in in_draft:
            warnings.append(f"{sid} is in cited_ids but not cited anywhere in the draft text.")

    if not cited:
        if NOT_COVERED.search(draft) or not numbers_in(_strip_labels(draft)):
            if not NOT_COVERED.search(draft):
                warnings.append("The draft cites no sources. Every claim from the documents needs a [S##] citation.")
            return Report(ok=not problems, cited=[], numbers_checked=0, problems=problems,
                          warnings=warnings)
        problems.append("The draft states facts but cites no sources. Add [S##] after each claim.")

    known = {sid: retrieved[sid] for sid in cited if sid in retrieved}

    # 2. Numbers, sentence by sentence.
    checked = 0
    sentences = split_sentences(draft)
    for i, (_, sentence) in enumerate(sentences):
        own = source_ids(sentence)
        # A sentence with no citation borrows the next citation in its
        # paragraph ("... is $50. After that $10 a day. [S26]").
        scope = own or _next_citation(sentences, i)
        body = _strip_labels(sentence)
        calc_part = ""
        if "=" in body:
            body, calc_part = body.rsplit("=", 1)
        nums = sorted(numbers_in(body), key=_sort_key)
        calc_nums = sorted(numbers_in(calc_part), key=_sort_key)
        if not nums and not calc_nums:
            continue
        if not own and not scope:
            warnings.append(f"No citation for: \"{_short(sentence)}\"")
        sources = [known[s] for s in scope if s in known] or list(known.values())
        allowed = set().union(*(s.numbers for s in sources)) if sources else set()
        is_calc = bool(calc_part)
        money = amounts_in(body)
        for n in nums:
            checked += 1
            if n in allowed or n in from_question:
                continue
            where = [sid for sid, src in retrieved.items() if n in src.numbers]
            if is_calc and n not in money:
                # "3 days late" in a calculation usually comes from the question.
                warnings.append(f"\"{n}\" in the calculation \"{_short(sentence)}\" isn't in the cited source; "
                                "fine if it comes from the user's question.")
            elif where:
                problems.append(
                    f"\"{n}\" in \"{_short(sentence)}\" is not in {', '.join(scope) or 'its cited source'}; "
                    f"it does appear in {', '.join(where[:3])}. If that's where it comes from, cite that; "
                    "otherwise quote the cited source's own number."
                )
            else:
                problems.append(
                    f"\"{n}\" in \"{_short(sentence)}\" does not appear in any cited source. "
                    "Quote the number the document gives, or remove it."
                )
        for n in calc_nums:
            checked += 1
            if n not in allowed:
                calculated.append(
                    f"{n} (your calculation in \"{_short(sentence)}\"; the numbers it's built from were checked)"
                )

    return Report(ok=not problems, cited=cited, numbers_checked=checked, problems=problems,
                  warnings=warnings, calculated=calculated)


def _strip_labels(text: str) -> str:
    text = BRACKET.sub(" ", text)
    text = SOURCE_ID.sub(" ", text)
    text = LABELS.sub(" ", text)
    return LIST_MARKER.sub("", text)


def _next_citation(sentences: list[tuple[int, str]], i: int) -> list[str]:
    paragraph = sentences[i][0]
    for p, s in sentences[i + 1:]:
        if p != paragraph:
            break
        ids = source_ids(s)
        if ids:
            return ids
    return []


def _sort_key(n: str):
    try:
        return (0, float(n.replace(":", ".")))
    except ValueError:
        return (1, 0.0)


def _short(text: str, limit: int = 90) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"
