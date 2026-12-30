import json
from datetime import date, datetime
from pathlib import Path

import pytest

from finresearch import Fact, facts_as_of, find_fact, load_companyfacts

FIXTURE = Path(__file__).parents[1] / "examples" / "companyfacts.json"
_MISSING = object()


def entry(**overrides):
    base = {
        "start": "2022-01-01",
        "end": "2022-12-31",
        "val": 100,
        "accn": "0000000001-23-000001",
        "fy": 2022,
        "fp": "FY",
        "form": "10-K",
        "filed": "2023-02-15",
    }
    base.update(overrides)
    for key in [k for k, v in base.items() if v is _MISSING]:
        del base[key]
    return base


def company(*entries, concept="Revenues", unit="USD"):
    return {
        "cik": 1,
        "entityName": "Test Co",
        "facts": {
            "us-gaap": {
                concept: {
                    "label": concept,
                    "units": {unit: list(entries)},
                }
            }
        },
    }


def test_loads_demo_fixture():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    facts = load_companyfacts(data)
    assert len(facts) == 6
    assert facts[0].entity_name == "Example Manufacturing Inc."
    assert facts[0].cik == 9999999
    revenue = [
        f for f in facts if f.concept == "Revenues" and f.end == date(2022, 12, 31)
    ]
    assert [(f.value, f.form) for f in revenue] == [
        (950000000.0, "10-K"),
        (940000000.0, "10-K/A"),
    ]
    cash = find_fact(facts, "CashAndCashEquivalentsAtCarryingValue", "2022-12-31")
    assert cash is not None
    assert cash.start is None
    assert cash.value == 120000000.0
    assert cash.frame is None
    eps = find_fact(
        facts,
        "EarningsPerShareDiluted",
        "2022-12-31",
        start="2022-01-01",
        unit="USD/shares",
    )
    assert eps is not None
    assert eps.value == 2.1


def test_loads_empty_facts_object():
    assert load_companyfacts({"cik": 1, "entityName": "A", "facts": {}}) == []


def test_minimal_fact_optional_fields_default_to_none():
    facts = load_companyfacts(
        company(
            {
                "end": "2022-12-31",
                "val": 5,
                "accn": "a-1",
                "form": "10-K",
                "filed": "2023-02-15",
            }
        )
    )
    assert len(facts) == 1
    fact = facts[0]
    assert fact.value == 5.0
    assert isinstance(fact.value, float)
    assert fact.start is None
    assert fact.fiscal_year is None
    assert fact.fiscal_period is None
    assert fact.frame is None


@pytest.mark.parametrize(
    "data",
    [
        [],
        {},
        {"cik": True, "entityName": "A", "facts": {}},
        {"cik": 0, "entityName": "A", "facts": {}},
        {"cik": "1", "entityName": "A", "facts": {}},
        {"cik": 1, "entityName": "", "facts": {}},
        {"cik": 1, "entityName": "   ", "facts": {}},
        {"cik": 1, "facts": {}},
        {"cik": 1, "entityName": "A", "facts": []},
    ],
)
def test_rejects_bad_top_level(data):
    with pytest.raises(ValueError):
        load_companyfacts(data)


@pytest.mark.parametrize(
    "bad",
    [
        {"val": "100"},
        {"val": None},
        {"val": True},
        {"val": float("nan")},
        {"val": float("inf")},
        pytest.param({"val": 10**400}, id="oversized-int"),
        {"end": "2022-12-31T00:00:00"},
        {"end": "2022-02-30"},
        {"end": None},
        {"start": "20220101"},
        {"start": "2023-01-01", "end": "2022-12-31"},
        {"filed": "2023-2-15"},
        {"filed": None},
        {"form": ""},
        {"accn": ""},
        {"fy": True},
        {"fy": "2022"},
        {"fp": 1},
        {"frame": 1},
    ],
)
def test_rejects_bad_fact_fields(bad):
    with pytest.raises(ValueError):
        load_companyfacts(company(entry(**bad)))


def test_bad_field_error_names_the_path():
    data = company(entry(), entry(val="oops"))
    with pytest.raises(ValueError, match=r"facts\.us-gaap\.Revenues\.units\.USD\[1\]\.val"):
        load_companyfacts(data)


@pytest.mark.parametrize(
    "facts",
    [
        {"us-gaap": []},
        {"us-gaap": {"Revenues": []}},
        {"us-gaap": {"Revenues": {"units": []}}},
        {"us-gaap": {"Revenues": {"units": {"USD": {}}}}},
        {"us-gaap": {"Revenues": {"units": {"USD": ["x"]}}}},
        {"": {"Revenues": {"units": {"USD": []}}}},
        {"us-gaap": {"": {"units": {"USD": []}}}},
        {"us-gaap": {"Revenues": {"units": {"": []}}}},
    ],
)
def test_rejects_bad_nested_shapes(facts):
    with pytest.raises(ValueError):
        load_companyfacts({"cik": 1, "entityName": "A", "facts": facts})


def test_accepts_empty_unit_list():
    data = {"cik": 1, "entityName": "A", "facts": {"us-gaap": {"Revenues": {"units": {"USD": []}}}}}
    assert load_companyfacts(data) == []


def fixture_facts():
    return load_companyfacts(json.loads(FIXTURE.read_text(encoding="utf-8")))


def test_facts_as_of_drops_unfiled_facts():
    facts = fixture_facts()
    assert len(facts_as_of(facts, "2023-03-01")) == 4
    assert len(facts_as_of(facts, "2023-05-03")) == 4
    assert len(facts_as_of(facts, "2023-06-01")) == 5
    assert facts_as_of(facts, "2023-01-01") == []


def test_amendment_replaces_original_once_filed():
    facts = fixture_facts()
    before = find_fact(
        facts, "Revenues", "2022-12-31", start="2022-01-01", as_of="2023-03-01"
    )
    after = find_fact(
        facts, "Revenues", "2022-12-31", start="2022-01-01", as_of="2023-05-01"
    )
    assert before.value == 950000000.0
    assert before.form == "10-K"
    assert after.value == 940000000.0
    assert after.form == "10-K/A"


def test_same_day_facts_break_ties_by_accession():
    facts = load_companyfacts(
        company(
            entry(val=1, filed="2023-02-15", accn="a-1"),
            entry(val=2, filed="2023-02-15", accn="a-2"),
        )
    )
    selected = facts_as_of(facts, "2023-03-01")
    assert [fact.value for fact in selected] == [2.0]


def test_conflicting_duplicate_facts_raise():
    facts = load_companyfacts(
        company(
            entry(val=1, filed="2023-02-15", accn="a-1"),
            entry(val=1, filed="2023-02-15", accn="a-1"),
        )
    )
    assert [fact.value for fact in facts_as_of(facts, "2023-03-01")] == [1.0]

    conflicting = load_companyfacts(
        company(
            entry(val=1, filed="2023-02-15", accn="a-1"),
            entry(val=2, filed="2023-02-15", accn="a-1"),
        )
    )
    with pytest.raises(ValueError, match="a-1"):
        facts_as_of(conflicting, "2023-03-01")


def test_different_periods_are_kept_separately():
    facts = load_companyfacts(
        company(
            entry(start="2022-01-01", end="2022-12-31", val=100),
            entry(start="2022-10-01", end="2022-12-31", val=30),
            entry(start=_MISSING, end="2022-12-31", val=40),
        )
    )
    selected = facts_as_of(facts, "2023-06-01")
    assert sorted(fact.value for fact in selected) == [30.0, 40.0, 100.0]


def test_facts_as_of_accepts_date_and_validates_inputs():
    facts = fixture_facts()
    assert facts_as_of(facts, date(2023, 3, 1)) == facts_as_of(facts, "2023-03-01")
    with pytest.raises(ValueError):
        facts_as_of(facts, "2023/03/01")
    with pytest.raises(ValueError):
        facts_as_of(facts, datetime(2023, 3, 1))
    with pytest.raises(TypeError):
        facts_as_of([object()], "2023-03-01")
    with pytest.raises(TypeError):
        facts_as_of(facts[0], "2023-03-01")


def test_facts_as_of_sorts_output():
    facts = load_companyfacts(
        company(
            entry(start=_MISSING, end="2022-12-31", val=2),
            entry(start=_MISSING, end="2021-12-31", val=1),
        )
    )
    assert [fact.value for fact in facts] == [1.0, 2.0]
    assert facts_as_of(list(reversed(facts)), "2023-03-01") == facts


def test_find_fact_selects_duration_and_instant():
    facts = fixture_facts()
    annual = find_fact(
        facts, "Revenues", "2022-12-31", start=date(2022, 1, 1), as_of="2023-06-01"
    )
    assert annual.value == 940000000.0
    cash = find_fact(
        facts,
        "CashAndCashEquivalentsAtCarryingValue",
        "2021-12-31",
        start=None,
        as_of="2023-06-01",
    )
    assert cash.value == 105000000.0
    assert (
        find_fact(
            facts,
            "CashAndCashEquivalentsAtCarryingValue",
            "2021-12-31",
            as_of="2023-06-01",
        )
        == cash
    )


def test_find_fact_without_start_is_ambiguous_for_different_durations():
    facts = load_companyfacts(
        company(
            entry(start="2022-01-01", end="2022-12-31", val=100),
            entry(start="2022-10-01", end="2022-12-31", val=30),
        )
    )
    with pytest.raises(ValueError, match="start="):
        find_fact(facts, "Revenues", "2022-12-31")
    annual = find_fact(facts, "Revenues", "2022-12-31", start="2022-01-01")
    q4 = find_fact(facts, "Revenues", "2022-12-31", start="2022-10-01")
    assert (annual.value, q4.value) == (100.0, 30.0)


def test_find_fact_returns_none_when_missing():
    facts = fixture_facts()
    assert find_fact(facts, "Missing", "2022-12-31") is None
    assert find_fact(facts, "Revenues", "2021-12-31") is None
    assert find_fact(facts, "Revenues", "2022-12-31", unit="EUR") is None
    assert find_fact(facts, "Revenues", "2022-12-31", taxonomy="dei") is None
    assert (
        find_fact(
            facts,
            "Revenues",
            "2022-12-31",
            start="2023-01-01",
        )
        is None
    )
    assert (
        find_fact(
            facts,
            "Revenues",
            "2023-03-31",
            start="2023-01-01",
            as_of="2023-05-04",
        )
        is None
    )


def test_find_fact_checks_input_types():
    facts = fixture_facts()
    with pytest.raises(ValueError):
        find_fact(facts, "", "2022-12-31")
    with pytest.raises(ValueError):
        find_fact(facts, "Revenues", "2022-12-31", unit=" ")
    with pytest.raises(ValueError):
        find_fact(facts, "Revenues", "2022-12-31", taxonomy="")
    with pytest.raises(ValueError):
        find_fact(facts, "Revenues", "31-12-2022")
    with pytest.raises(ValueError):
        find_fact(facts, "Revenues", "2022-12-31", start="2022-13-01")
    with pytest.raises(TypeError):
        find_fact([object()], "Revenues", "2022-12-31")


def test_fact_is_frozen():
    fact = fixture_facts()[0]
    with pytest.raises(AttributeError):
        fact.value = 0.0
