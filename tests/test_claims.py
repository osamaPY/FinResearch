import json
from datetime import date
from pathlib import Path

import pytest

from finresearch import Claim, ClaimCheck, load_companyfacts, verify_claim

EXAMPLES = Path(__file__).parents[1] / "examples"
FACTS = load_companyfacts(
    json.loads((EXAMPLES / "companyfacts.json").read_text(encoding="utf-8"))
)
TEXT = (EXAMPLES / "filing_excerpt.txt").read_text(encoding="utf-8")
REVENUE_QUOTE = (
    "Revenue for fiscal 2022 was restated from $950 million to $940 million."
)
CASH_QUOTE = "Cash and cash equivalents were $120 million at December 31, 2022."


def revenue_claim(value=940_000_000, quote=REVENUE_QUOTE):
    return Claim(
        concept="Revenues",
        start="2022-01-01",
        end="2022-12-31",
        value=value,
        quote=quote,
    )


def cash_claim(value=120_000_000, quote=CASH_QUOTE):
    return Claim(
        concept="CashAndCashEquivalentsAtCarryingValue",
        start=None,
        end="2022-12-31",
        value=value,
        quote=quote,
    )


def test_grounded_claim_returns_fact_and_quote_location():
    check = verify_claim(FACTS, TEXT, revenue_claim(), as_of="2023-06-01")
    assert check.ok
    assert isinstance(check, ClaimCheck)
    assert check.problems == ()
    assert check.fact is not None
    assert check.fact.value == 940000000.0
    assert check.fact.form == "10-K/A"
    assert check.quote_location is not None
    assert check.quote_location.line == 7


def test_as_of_picks_the_fact_known_on_that_date():
    before = verify_claim(
        FACTS, TEXT, revenue_claim(value=950_000_000), as_of="2023-03-01"
    )
    assert before.ok
    assert before.fact.value == 950000000.0
    assert before.fact.form == "10-K"

    after_with_old_value = verify_claim(
        FACTS, TEXT, revenue_claim(value=950_000_000), as_of="2023-06-01"
    )
    assert not after_with_old_value.ok
    assert after_with_old_value.fact.value == 940000000.0
    assert after_with_old_value.problems == (
        "value 950000000 does not match reported value 940000000.0",
    )


def test_missing_fact_before_filing_date():
    check = verify_claim(
        FACTS, TEXT, revenue_claim(value=950_000_000), as_of="2023-02-01"
    )
    assert not check.ok
    assert check.fact is None
    assert check.quote_location is not None
    assert check.problems == (
        (
            "no us-gaap:Revenues USD fact for 2022-01-01..2022-12-31 "
            "as of 2023-02-01"
        ),
    )


def test_instant_claim_requires_start_none():
    check = verify_claim(FACTS, TEXT, cash_claim(), as_of="2023-06-01")
    assert check.ok
    assert check.fact.start is None
    assert check.quote_location.line == 9

    wrong_period = Claim(
        concept="CashAndCashEquivalentsAtCarryingValue",
        start="2022-01-01",
        end="2022-12-31",
        value=120_000_000,
        quote=CASH_QUOTE,
    )
    check = verify_claim(FACTS, TEXT, wrong_period, as_of="2023-06-01")
    assert not check.ok
    assert check.fact is None
    assert check.problems == (
        (
            "no us-gaap:CashAndCashEquivalentsAtCarryingValue USD fact for "
            "2022-01-01..2022-12-31 as of 2023-06-01"
        ),
    )


def test_value_mismatch_keeps_fact_and_quote():
    check = verify_claim(
        FACTS, TEXT, cash_claim(value=105_000_000), as_of="2023-06-01"
    )
    assert not check.ok
    assert check.fact.value == 120000000.0
    assert check.quote_location is not None
    assert check.problems == (
        "value 105000000 does not match reported value 120000000.0",
    )


def test_missing_quote_keeps_fact():
    check = verify_claim(
        FACTS,
        TEXT,
        cash_claim(quote="Cash and cash equivalents were $120 million at year end."),
        as_of="2023-06-01",
    )
    assert not check.ok
    assert check.fact is not None
    assert check.quote_location is None
    assert check.problems == ("quote not found in filing text",)


def test_reports_fact_and_quote_problems_together():
    check = verify_claim(
        FACTS,
        TEXT,
        revenue_claim(quote="Revenue for fiscal 2022 was $940 million."),
        as_of="2023-02-01",
    )
    assert not check.ok
    assert check.fact is None
    assert check.quote_location is None
    assert check.problems == (
        (
            "no us-gaap:Revenues USD fact for 2022-01-01..2022-12-31 "
            "as of 2023-02-01"
        ),
        "quote not found in filing text",
    )


def test_accepts_date_objects():
    claim = Claim(
        concept="Revenues",
        start=date(2022, 1, 1),
        end=date(2022, 12, 31),
        value=940_000_000,
        quote=REVENUE_QUOTE,
    )
    check = verify_claim(FACTS, TEXT, claim, as_of=date(2023, 6, 1))
    assert check.ok
    assert check.fact.value == 940000000.0


def test_fact_problems_raise_when_filings_disagree_and_as_of_is_missing():
    claim = Claim(
        concept="Revenues",
        start="2022-01-01",
        end="2022-12-31",
        value=940_000_000,
        quote=REVENUE_QUOTE,
    )
    with pytest.raises(ValueError, match="multiple facts"):
        verify_claim(FACTS, TEXT, claim)


@pytest.mark.parametrize(
    "value", [True, float("nan"), float("inf"), 10**400, "1", None]
)
def test_rejects_bad_claim_value(value):
    claim = Claim(
        concept="Revenues",
        start="2022-01-01",
        end="2022-12-31",
        value=value,
        quote=REVENUE_QUOTE,
    )
    with pytest.raises(ValueError, match="value:"):
        verify_claim(FACTS, TEXT, claim)


def test_rejects_non_claim():
    with pytest.raises(TypeError, match="claim:"):
        verify_claim(FACTS, TEXT, {"concept": "Revenues"})


def test_invalid_fields_raise_from_shared_validation():
    bad_concept = Claim(
        concept="",
        start=None,
        end="2022-12-31",
        value=1,
        quote=REVENUE_QUOTE,
    )
    with pytest.raises(ValueError, match="concept:"):
        verify_claim(FACTS, TEXT, bad_concept)
    with pytest.raises(ValueError, match="quote:"):
        verify_claim(FACTS, TEXT, revenue_claim(quote="  "), as_of="2023-06-01")
    with pytest.raises(ValueError, match="text:"):
        verify_claim(FACTS, None, revenue_claim(), as_of="2023-06-01")


def test_claim_and_check_are_frozen():
    claim = revenue_claim()
    with pytest.raises(AttributeError):
        claim.value = 1
    check = ClaimCheck(fact=None, quote_location=None, problems=())
    with pytest.raises(AttributeError):
        check.problems = ("bad",)


def test_eval_cases_match_expected_verdicts():
    data = json.loads((EXAMPLES / "eval_cases.json").read_text(encoding="utf-8"))
    cases = data["cases"]
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))
    assert any(case["expected_grounded"] for case in cases)
    assert any(not case["expected_grounded"] for case in cases)
    for case in cases:
        claim = Claim(
            concept=case["concept"],
            start=case["start"],
            end=case["end"],
            value=case["value"],
            quote=case["quote"],
            unit=case.get("unit", "USD"),
            taxonomy=case.get("taxonomy", "us-gaap"),
        )
        check = verify_claim(FACTS, TEXT, claim, as_of=case["as_of"])
        assert check.ok == case["expected_grounded"], case["id"]
