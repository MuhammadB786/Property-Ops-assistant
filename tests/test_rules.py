"""Urgency rules (phase 8): each example from the Maintenance and emergency
procedure's table, plus the tricky ones, lands on the right level."""

from datetime import date

import pytest

from backend.intake.rules import classify

WINTER = date(2026, 12, 7)
SUMMER = date(2026, 7, 15)

CASES = [
    # Emergency
    ("Water is leaking through my bathroom ceiling!", "emergency", "water leak"),
    ("A pipe burst under the sink and the kitchen is flooding", "emergency", "water leak"),
    ("I smell gas in the kitchen near the stove", "emergency", "gas smell"),
    ("There's a rotten egg smell in the hallway", "emergency", "gas smell"),
    ("Sewage is backing up into the bathtub", "emergency", "sewage backup"),
    ("The toilet is backing up and overflowing onto the floor", "emergency", "sewage backup"),
    ("We have no heat and it's 55 degrees in here", "emergency", "no heat"),
    ("The furnace stopped working last night", "emergency", "no heat"),
    ("No water at all in the unit since this morning", "emergency", "no water"),
    ("The outlet in the bedroom is sparking", "emergency", "electrical hazard"),
    ("Burning smell coming from the electrical panel", "emergency", "electrical hazard"),
    ("The smoke alarm is going off and won't stop, no smoke anywhere", "emergency", "alarm sounding"),
    ("My front door won't lock", "emergency", "door or window won't lock"),
    ("The deadbolt is broken", "emergency", "door or window won't lock"),
    # Urgent
    ("No hot water since yesterday", "urgent", "no hot water"),
    ("Our fridge stopped cooling, food is going bad", "urgent", "refrigerator not cooling"),
    ("The heat is on but the apartment is still cold, about 64 degrees", "urgent", "unit below 68°F with heat on"),
    ("Smoke detector keeps chirping", "urgent", "smoke or CO alarm chirping"),
    ("Our second toilet is clogged", "urgent", "toilet not working"),
    ("The AC is not working", "urgent", "AC out"),
    # Routine
    ("Kitchen faucet is dripping", "routine", "dripping faucet"),
    ("The bathroom faucet is leaking a little", "routine", "dripping faucet"),
    ("Toilet keeps running after flushing", "routine", "running toilet"),
    ("The living room blinds are broken", "routine", "broken blind"),
    ("Dishwasher makes a loud grinding noise", "routine", "appliance noise"),
    ("A cabinet door fell off its hinge", "routine", "cabinet door"),
    ("The hallway light is out", "routine", "light fixture out"),
]


@pytest.mark.parametrize("text, level, category", CASES)
def test_examples(text, level, category):
    result = classify(text, WINTER)
    assert (result.urgency, result.category) == (level, category), result.matched_rule


def test_no_heat_is_urgent_in_summer():
    result = classify("We have no heat", SUMMER)
    assert result.urgency == "urgent"
    assert "heating season" in result.matched_rule


def test_higher_level_wins():
    """'When unsure, choose the higher level': a dripping faucet and a gas
    smell in one request is an emergency."""
    result = classify("The faucet drips and I also smell gas in the hallway", WINTER)
    assert result.urgency == "emergency" and result.category == "gas smell"
    assert "routine: dripping faucet" in result.also_matched


def test_faucet_leak_through_ceiling_is_still_a_leak():
    result = classify("The upstairs faucet is leaking through our ceiling", WINTER)
    assert result.urgency == "emergency" and result.category == "water leak"


def test_no_rule_matched():
    result = classify("Can I get a second mailbox key?", WINTER)
    assert result.urgency == "routine" and result.category is None
    assert "check the level by hand" in result.matched_rule


def test_rule_points_at_its_section():
    assert classify("I smell gas", WINTER).rule_section.endswith("Emergencies > Gas smell")
    assert classify("Blinds broken", WINTER).rule_section.endswith("Urgency levels")
