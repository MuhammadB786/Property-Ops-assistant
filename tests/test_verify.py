"""verify_answer's checks (mcp_server/verify.py). No database needed."""

from mcp_server.library import property_in_question, words_not_in
from mcp_server.verify import Source, normalize, numbers_in, verify

LATE = Source(
    "S26", "S26: Rent and late fee policy > Late fees, p. 1",
    "Rent and late fee policy > Late fees A late fee of $50 is charged on the 6th day of the month. "
    "An additional $10 per day is charged from the 7th day until rent is paid in full, up to a "
    "maximum of $150 in late fees for any one month. version 2 p. 1",
)
RETURNED = Source(
    "S27", "S27: Rent and late fee policy > Returned payments, p. 1",
    "A returned check is charged a $35 fee. After two returned payments in 12 months, the tenant "
    "must pay by money order for the next 6 months.",
)
OFFICE = Source("S5", "S5: Tenant handbook > Office", "The office is open 8:30 a.m. to 5:00 p.m., Monday to Friday.")
OLD = Source("S9", "S9: Rent and late fee policy (2024) > Late fees", "A late fee of $75 is charged.", is_current=False)
RETRIEVED = {s.source_id: s for s in (LATE, RETURNED, OFFICE, OLD)}


def test_normalize():
    assert normalize("$1,200.00".lstrip("$")) == "1200"
    assert normalize("6th") == "6"
    assert normalize("8:00") == "8"
    assert normalize("8:30") == "8:30"
    assert numbers_in("two returned payments", include_words=True) == {"2"}


def test_correct_answer_passes():
    draft = ("The late fee is $50, charged on the 6th [S26]. After that it's $10 a day, up to $150 a month [S26].\n\n"
             "A returned check costs $35 [S27].")
    report = verify(draft, ["S26", "S27"], RETRIEVED)
    assert report.ok, report.problems
    assert report.numbers_checked == 5


def test_formatting_differences_pass():
    draft = "The fee is $50.00 [S26]. Two bounced checks in twelve months means money orders for 6 months [S27]."
    assert verify(draft, None, RETRIEVED).ok


def test_citation_at_end_of_paragraph_covers_earlier_sentences():
    draft = "A late fee of $50 is charged on the 6th. It goes up $10 a day to a $150 cap. [S26]"
    assert verify(draft, None, RETRIEVED).ok


def test_made_up_number_fails():
    report = verify("The late fee is $75 [S26].", None, RETRIEVED)
    assert not report.ok
    assert "75" in report.problems[0]


def test_number_from_the_wrong_source_fails_and_says_where_it_is():
    report = verify("A returned check costs $35 [S26].", None, RETRIEVED)
    assert not report.ok
    assert "S27" in report.problems[0]


def test_unknown_source_fails():
    report = verify("The late fee is $50 [S999].", None, RETRIEVED)
    assert not report.ok
    assert "S999" in report.problems[0]


def test_retired_version_fails():
    report = verify("The late fee is $75 [S9].", None, RETRIEVED)
    assert not report.ok
    assert "retired" in report.problems[0]


def test_times_and_page_labels():
    assert verify("The office opens at 8:30 a.m. and closes at 5 p.m. [S5, p. 1].", None, RETRIEVED).ok
    assert not verify("The office opens at 9:00 a.m. [S5].", None, RETRIEVED).ok


def test_numbered_list_markers_are_not_claims():
    draft = "1. Charge the $50 late fee [S26].\n2. Add $10 a day [S26]."
    assert verify(draft, None, RETRIEVED).ok


def test_shown_calculation_is_allowed():
    draft = "Paid on the 9th: $50 + 3 × $10 = $80 [S26]."
    report = verify(draft, None, RETRIEVED)
    assert report.ok, report.problems
    assert report.calculated and report.calculated[0].startswith("80")


def test_calculation_from_wrong_numbers_still_fails():
    assert not verify("$60 + 3 × $10 = $90 [S26].", None, RETRIEVED).ok


def test_not_covered_answer_passes_without_citations():
    assert verify("Our documents don't cover paying rent in Bitcoin.", None, RETRIEVED).ok


def test_uncited_facts_fail():
    assert not verify("The late fee is $50 and the cap is $150.", None, RETRIEVED).ok


def test_words_not_in_results():
    texts = ["Rent can be paid by personal check, money order, or online through the tenant portal."]
    assert words_not_in("Can tenants pay rent in Bitcoin?", texts) == ["bitcoin"]
    assert words_not_in("Can a tenant pay by money order?", texts) == []


def test_numbers_from_the_question_are_allowed():
    draft = "8% of $1,500 = $120 [S26]."
    pct = Source("S26", "S26", "one late fee of 8% of the overdue rent is charged on the 6th day")
    assert not verify(draft, None, {"S26": pct}).ok
    assert verify(draft, None, {"S26": pct}, question="Rent of $1,500 is overdue. What's the fee?").ok


def test_property_named_in_question():
    props = [{"id": 1, "name": "Maple Court Apartments"}, {"id": 2, "name": "Riverside Townhomes"}]
    assert property_in_question("A Maple Court tenant wants a 30 pound dog", props)["id"] == 1
    assert property_in_question("guest parking at riverside townhomes?", props)["id"] == 2
    assert property_in_question("What is the late fee?", props) is None
    assert property_in_question("Maple Court vs Riverside rules?", props) is None
