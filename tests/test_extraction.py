import json
from datetime import date
from pathlib import Path

import pytest

from finresearch import (
    Claim,
    Fact,
    extract_claims,
    load_companyfacts,
    verify_claim,
)

EXAMPLES = Path(__file__).parents[1] / "examples"
FACTS = load_companyfacts(
    json.loads((EXAMPLES / "companyfacts.json").read_text(encoding="utf-8"))
)
TEXT = (EXAMPLES / "filing_excerpt.txt").read_text(encoding="utf-8")
REVENUE_QUOTE = (
    "Revenue for fiscal 2022 was restated from $950 million to $940 million."
)
CASH_QUOTE = "Cash and cash equivalents were $120 million at December 31, 2022."


def make_fact(
    value,
    concept="Revenues",
    unit="USD",
    start=date(2022, 1, 1),
    end=date(2022, 12, 31),
    accession="0000000001-23-000001",
    filed=date(2023, 2, 15),
):
    return Fact(
        cik=1,
        entity_name="Test Co",
        taxonomy="us-gaap",
        concept=concept,
        unit=unit,
        value=float(value),
        start=start,
        end=end,
        fiscal_year=2022,
        fiscal_period="FY",
        form="10-K",
        filed=filed,
        accession=accession,
        frame=None,
    )


def test_extracts_grounded_claims_from_fixture_text():
    claims = extract_claims(FACTS, TEXT, as_of="2023-06-01")
    assert claims == [
        Claim(
            concept="Revenues",
            start=date(2022, 1, 1),
            end=date(2022, 12, 31),
            value=940_000_000.0,
            quote=REVENUE_QUOTE,
        ),
        Claim(
            concept="CashAndCashEquivalentsAtCarryingValue",
            start=None,
            end=date(2022, 12, 31),
            value=120_000_000.0,
            quote=CASH_QUOTE,
        ),
    ]
    for claim in claims:
        assert verify_claim(FACTS, TEXT, claim, as_of="2023-06-01").ok


def test_as_of_selects_the_reported_value_at_that_date():
    claims = extract_claims(FACTS, TEXT, as_of="2023-03-01")
    assert [(claim.concept, claim.value) for claim in claims] == [
        ("Revenues", 950_000_000.0),
        ("CashAndCashEquivalentsAtCarryingValue", 120_000_000.0),
    ]
    for claim in claims:
        assert verify_claim(FACTS, TEXT, claim, as_of="2023-03-01").ok


def test_without_as_of_uses_the_latest_filing():
    claims = extract_claims(FACTS, TEXT)
    assert [(claim.concept, claim.value) for claim in claims] == [
        ("Revenues", 940_000_000.0),
        ("CashAndCashEquivalentsAtCarryingValue", 120_000_000.0),
    ]


@pytest.mark.parametrize(
    "sentence",
    [
        "Sales were $1.2 billion.",
        "Sales were $1,200,000,000.",
        "Sales were $1200 million.",
        "Sales were $1.2 Billion.",
    ],
)
def test_parses_scale_words_commas_and_case(sentence):
    facts = [make_fact(1_200_000_000)]
    claims = extract_claims(facts, sentence)
    assert len(claims) == 1
    assert claims[0].value == 1_200_000_000.0
    assert claims[0].quote == sentence


def test_parses_decimal_amounts_exactly():
    facts = [make_fact(1_100_000.0)]
    claims = extract_claims(facts, "Sales were $1.1 million.")
    assert len(claims) == 1
    assert claims[0].value == 1_100_000.0


def test_ignores_amounts_without_a_matching_usd_fact():
    facts = [
        make_fact(2.1, concept="EarningsPerShareDiluted", unit="USD/shares"),
        make_fact(120_000_000, concept="Cash"),
    ]
    claims = extract_claims(facts, "EPS was $2.10 and cash was $999 million.")
    assert claims == []


def test_emits_one_claim_per_matching_fact_in_document_order():
    facts = [
        make_fact(100, concept="Assets"),
        make_fact(100, concept="Liabilities"),
    ]
    claims = extract_claims(
        facts, "Total assets were $100. Liabilities were also $100."
    )
    assert [(claim.concept, claim.quote) for claim in claims] == [
        ("Assets", "Total assets were $100."),
        ("Liabilities", "Total assets were $100."),
        ("Assets", "Liabilities were also $100."),
        ("Liabilities", "Liabilities were also $100."),
    ]


def test_duplicate_amount_in_one_sentence_produces_one_claim():
    facts = [make_fact(120_000_000)]
    claims = extract_claims(
        facts,
        "Cash was $120 million at the start and $120 million at the end.",
    )
    assert len(claims) == 1
    assert claims[0].value == 120_000_000.0


def test_collapses_wrapped_whitespace_in_quote():
    facts = [make_fact(120_000_000)]
    text = "Cash was $120\nmillion at year\rend."
    claims = extract_claims(facts, text)
    assert len(claims) == 1
    assert claims[0].quote == "Cash was $120 million at year end."
    assert verify_claim(facts, text, claims[0]).ok


def test_extracts_tail_without_final_punctuation():
    facts = [make_fact(120_000_000)]
    claims = extract_claims(facts, "Cash was $120 million")
    assert len(claims) == 1
    assert claims[0].quote == "Cash was $120 million"


def test_ignores_amounts_inside_words():
    facts = [make_fact(120.0)]
    claims = extract_claims(facts, "It cost $120 because of the rate.")
    assert len(claims) == 1
    claims = extract_claims(facts, "It cost $120millionaire.")
    assert claims == []


def test_ignores_malformed_comma_groups():
    facts = [make_fact(1.0)]
    assert extract_claims(facts, "It cost $1,2,3,4.") == []


def test_skips_non_finite_parsed_amounts():
    facts = [make_fact(1_000_000)]
    huge = "$" + "9" * 400 + " trillion."
    assert extract_claims(facts, huge) == []


@pytest.mark.parametrize("text", ["", "   ", None, 123])
def test_rejects_bad_text(text):
    with pytest.raises(ValueError, match="text:"):
        extract_claims(FACTS, text)


@pytest.mark.parametrize("as_of", ["2023-13-01", 20230601, True])
def test_rejects_bad_as_of(as_of):
    with pytest.raises(ValueError, match="as_of:"):
        extract_claims(FACTS, TEXT, as_of=as_of)


def test_rejects_bad_facts():
    with pytest.raises(TypeError, match="expected a list of Fact"):
        extract_claims("not facts", TEXT)
    with pytest.raises(TypeError, match="expected a Fact"):
        extract_claims([{"concept": "Revenues"}], TEXT)
