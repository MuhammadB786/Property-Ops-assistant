"""Urgency rules: which level a maintenance request gets, and why.

Taken from the "Maintenance and emergency procedure" (seed/source/
maintenance-and-emergency-procedure.md), section "Urgency levels":

    Emergency  water leak, no heat (Oct 1 - Apr 30), gas smell, sewage backup,
               no water, electrical hazard, alarm sounding, door or window
               won't lock                     respond 1 hour, on site 4 hours
    Urgent     no hot water, refrigerator not cooling, heat working but unit
               below 68°F, smoke or CO alarm chirping, one of two toilets not
               working, AC out above 85°F     respond 4 hours, on site 24 hours
    Routine    dripping faucet, running toilet, broken blind, appliance noise,
               cabinet door, light fixture out
                                              1 business day, 5 business days

"When unsure, choose the higher level", so every rule that matches is
checked and the highest level wins. Plain word patterns, not AI: the same
request always gets the same answer, each answer names the rule it used,
and a person confirms it before anything is approved.

Each rule also names the section of the procedure it comes from, so the
work order can cite it (S##) and the approval email can show the first
steps for an emergency.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

DOCUMENT = "Maintenance and emergency procedure"
URGENCY_SECTION = f"{DOCUMENT} > Urgency levels"
LEVELS = ("routine", "urgent", "emergency")  # low to high


@dataclass(frozen=True)
class Rule:
    level: str
    category: str
    patterns: tuple[str, ...]
    # Words that mean it's really a smaller problem, e.g. a "leaking faucet"
    # is a dripping faucet (routine), not a water leak (emergency)...
    unless: tuple[str, ...] = ()
    # ...unless these words are there too ("faucet leaking through the ceiling").
    unless_overridden_by: tuple[str, ...] = ()
    section: str = URGENCY_SECTION

    def match(self, text: str) -> str | None:
        """The words that matched, or None."""
        for pattern in self.patterns:
            found = re.search(pattern, text)
            if found:
                if any(re.search(u, text) for u in self.unless) and not any(
                    re.search(o, text) for o in self.unless_overridden_by
                ):
                    return None
                return found.group(0)
        return None


EMERGENCIES = f"{DOCUMENT} > Emergencies"
NOT = r"(?:not|n't|nt|won'?t|isn'?t|doesn'?t|stopped|quit|no longer)"

RULES: tuple[Rule, ...] = (
    # ---- Emergency ------------------------------------------------------
    Rule("emergency", "gas smell",
         (r"\bgas\b[^.!?]{0,40}\b(smell|odou?r|leak)", r"\b(smell|odou?r)\w*\b[^.!?]{0,40}\bgas\b",
          r"rotten eggs?"),
         section=f"{EMERGENCIES} > Gas smell"),
    Rule("emergency", "water leak",
         (r"\bleak\w*", r"\bflood\w*", r"burst\w*\s+(?:water\s+)?pipe", r"pipe\w*\s+(?:has\s+|have\s+)?burst",
          r"water[^.!?]{0,40}\b(ceiling|coming (in|through|out)|pouring|everywhere|on the floor)",
          r"frozen pipe"),
         unless=(r"\b(faucet|tap|spigot)\b",),
         unless_overridden_by=(r"ceiling", r"flood", r"everywhere", r"pouring", r"burst", r"floor", r"pipe"),
         section=f"{EMERGENCIES} > Water leaks"),
    Rule("emergency", "sewage backup",
         (r"\bsewage\b", r"\bsewer\b", r"back(?:ing|ed)?[\s-]?up[^.!?]{0,30}\b(toilet|drain|tub|shower|floor)",
          r"\b(toilet|drain|tub|shower)\w*\b[^.!?]{0,30}\bback(?:ing|ed)?[\s-]?up"),
         section=f"{EMERGENCIES} > Sewage backup"),
    Rule("emergency", "no heat",
         (r"\bno heat\b", r"\bheat(?:ing|er)?\b[^.!?]{0,25}\b" + NOT + r"\b[^.!?]{0,15}\b(work|on|come|turn)",
          r"\bheat(?:ing|er)?\s+(?:is\s+)?(?:out|off|broken|dead)\b",
          r"\bfurnace\b[^.!?]{0,30}\b(" + NOT + r"|out|broken|dead|died|off)\b", r"\bboiler\b[^.!?]{0,30}\b(out|broken|died|off)\b"),
         unless=(r"\bheat\w*\b[^.!?]{0,30}\b(is |are )?(working|on|running)\b[^.!?]{0,40}\b(cold|below|68)",),
         section=f"{EMERGENCIES} > No heat"),
    Rule("emergency", "no water",
         (r"\bno (running )?water\b", r"\bwater (?:is |has been )?(?:off|shut off|cut off)\b",
          r"\bno water pressure\b"),
         unless=(r"\bno hot water\b",),
         unless_overridden_by=(r"\bno (cold|running) water\b", r"\bno water at all\b"),
         section=URGENCY_SECTION),
    Rule("emergency", "electrical hazard",
         (r"\bspark\w*", r"\bburning smell\b", r"\bsmell\w* (of )?burning\b",
          r"\b(outlet|socket|panel|breaker|switch|wire|wiring)\w*\b[^.!?]{0,30}\b(smok\w*|hot|melt\w*|scorch\w*|buzz\w*)",
          r"\bsmoke\b[^.!?]{0,30}\b(outlet|socket|panel|breaker)", r"\bexposed wir\w*", r"\belectric(al)? shock\w*"),
         section=f"{EMERGENCIES} > Electrical hazards"),
    Rule("emergency", "alarm sounding",
         (r"\b(smoke|fire|co|carbon monoxide)\s+(alarm|detector)s?\b[^.!?]{0,30}\b(going off|sounding|won'?t stop|blaring|keeps? going off)",
          r"\balarm\b[^.!?]{0,20}\b(going off|sounding|won'?t stop|blaring)"),
         unless=(r"\bchirp\w*",),
         section=URGENCY_SECTION),
    Rule("emergency", "door or window won't lock",
         (r"\b(door|window|lock|deadbolt)\w*\b[^.!?]{0,30}\b(won'?t|will not|doesn'?t|does not|can'?t|cannot|can not)\s+(lock|close|latch)",
          r"\b(lock|deadbolt)\s+(is\s+)?(broken|busted|jammed)", r"\bbroken (lock|deadbolt)\b",
          r"\b(front|back|entry|patio)\s+door\b[^.!?]{0,20}\bbroken\b"),
         section=URGENCY_SECTION),
    # ---- Urgent ---------------------------------------------------------
    Rule("urgent", "no hot water",
         (r"\bno hot water\b", r"\bhot water\b[^.!?]{0,30}\b(" + NOT + r"|out|cold|gone)\b",
          r"\bwater heater\b[^.!?]{0,30}\b(" + NOT + r"|out|broken|leak\w*)\b"),
         section=URGENCY_SECTION),
    Rule("urgent", "refrigerator not cooling",
         (r"\b(fridge|refrigerator|freezer)\b[^.!?]{0,30}\b(" + NOT + r"|warm|not (cold|cooling)|broken|dead|died)\b",),
         section=URGENCY_SECTION),
    Rule("urgent", "unit below 68°F with heat on",
         (r"\bbelow 6[0-8]\b", r"\b(5\d|6[0-7])\s*(°|degrees|deg)",
          r"\bheat\w*\b[^.!?]{0,30}\b(is |are )?(working|on|running)\b[^.!?]{0,40}\b(cold|below|68)",
          r"\b(apartment|unit|place|house|townhome)\b[^.!?]{0,20}\b(is |still )?(too |really |very )?(cold|freezing)\b"),
         section=URGENCY_SECTION),
    Rule("urgent", "smoke or CO alarm chirping",
         (r"\bchirp\w*", r"\b(smoke|co|carbon monoxide)\s+(alarm|detector)\b[^.!?]{0,30}\bbeep\w*"),
         section=URGENCY_SECTION),
    Rule("urgent", "toilet not working",
         (r"\btoilet\b[^.!?]{0,30}\b(" + NOT + r"|clogged|broken|won'?t flush|overflow\w*)\b",),
         unless=(r"\b(keeps? running|running toilet|toilet (keeps |is )?running|runs constantly)\b",),
         section=URGENCY_SECTION),
    Rule("urgent", "AC out",
         (r"\b(ac|a/c|air[\s-]?condition\w*)\b[^.!?]{0,30}\b(" + NOT + r"|out|broken|dead|died|warm air)\b",
          r"\bno (ac|a/c|air[\s-]?condition\w*)\b"),
         section=URGENCY_SECTION),
    # ---- Routine --------------------------------------------------------
    Rule("routine", "dripping faucet",
         (r"\b(faucet|tap|spigot)\b[^.!?]{0,30}\b(drip\w*|leak\w*)", r"\bdrip\w*[^.!?]{0,30}\b(faucet|tap|spigot)\b"),
         section=URGENCY_SECTION),
    Rule("routine", "running toilet",
         (r"\b(keeps? running|running toilet|toilet (keeps |is )?running|runs constantly)\b",),
         section=URGENCY_SECTION),
    Rule("routine", "broken blind",
         (r"\bblinds?\b", r"\bshades?\b[^.!?]{0,20}\bbroken\b"),
         section=URGENCY_SECTION),
    Rule("routine", "appliance noise",
         (r"\b(dishwasher|dryer|washer|washing machine|fridge|refrigerator|microwave|fan|furnace|disposal)\b[^.!?]{0,40}\b(nois\w*|loud|rattl\w*|squeak\w*|grind\w*|bang\w*)",
          r"\b(nois\w*|loud|rattl\w*|squeak\w*|grind\w*)\b[^.!?]{0,40}\b(dishwasher|dryer|washer|fridge|refrigerator|microwave|fan|disposal)\b"),
         section=URGENCY_SECTION),
    Rule("routine", "cabinet door",
         (r"\bcabinet\w*", r"\bdrawer\w*"),
         section=URGENCY_SECTION),
    Rule("routine", "light fixture out",
         (r"\blight\w*\b[^.!?]{0,30}\b(out|" + NOT + r"|broken|flicker\w*|burn(ed|t) out)\b", r"\b(bulb|fixture)\w*\b"),
         section=URGENCY_SECTION),
)


@dataclass
class Classification:
    urgency: str             # emergency | urgent | routine
    category: str | None     # e.g. "water leak"; None when no rule matched
    matched_rule: str        # in words, for staff and the email
    rule_section: str        # the section of the procedure it comes from
    matched_words: str | None
    also_matched: list[str]  # lower-level rules that matched too

    def as_dict(self) -> dict:
        return {
            "urgency": self.urgency,
            "category": self.category,
            "matched_rule": self.matched_rule,
            "rule_section": self.rule_section,
            "matched_words": self.matched_words,
            "also_matched": self.also_matched,
        }


def heating_season(day: date) -> bool:
    """Oct 1 to Apr 30: no heat is an emergency."""
    return day.month >= 10 or day.month <= 4


def normalise(text: str) -> str:
    text = text.lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", text)


def classify(text: str, today: date | None = None) -> Classification:
    """The urgency for a request, and the rule that decided it."""
    today = today or date.today()
    clean = normalise(text)
    matches: list[tuple[Rule, str, str]] = []  # rule, level, words
    for rule in RULES:
        words = rule.match(clean)
        if not words:
            continue
        level = rule.level
        if rule.category == "no heat" and not heating_season(today):
            level = "urgent"  # outside the heating season; still the higher choice
        matches.append((rule, level, words))

    if not matches:
        return Classification(
            urgency="routine",
            category=None,
            matched_rule="No urgency rule matched: check the level by hand (routine by default)",
            rule_section=URGENCY_SECTION,
            matched_words=None,
            also_matched=[],
        )

    # Highest level wins; within a level, the first rule in the list.
    best_rank = max(LEVELS.index(level) for _, level, _ in matches)
    rule, level, words = next(m for m in matches if LEVELS.index(m[1]) == best_rank)
    if rule.category == "no heat" and level == "urgent":
        described = 'no heat, outside the heating season (Oct 1 - Apr 30): urgent, not emergency'
    else:
        described = f'{level.capitalize()}: {rule.category}'
    others = [f"{lvl}: {r.category}" for r, lvl, _ in matches if r is not rule]
    return Classification(
        urgency=level,
        category=rule.category,
        matched_rule=described,
        rule_section=rule.section,
        matched_words=words,
        also_matched=others,
    )
