"""Load the synthetic company facts fixture and select facts by filing date."""

import json
from pathlib import Path

from finresearch import facts_as_of, find_fact, load_companyfacts


def main():
    data = json.loads(
        (Path(__file__).parent / "companyfacts.json").read_text(encoding="utf-8")
    )
    facts = load_companyfacts(data)
    first = facts[0]
    print(f"loaded {len(facts)} facts for {first.entity_name} (CIK {first.cik})")

    for as_of in ("2023-03-01", "2023-06-01"):
        known = facts_as_of(facts, as_of)
        revenue = find_fact(
            known,
            "Revenues",
            "2022-12-31",
            start="2022-01-01",
        )
        print(
            f"{as_of}: {len(known)} facts, FY2022 revenue "
            f"{revenue.value:,.0f} ({revenue.form}, filed {revenue.filed})"
        )

    q1 = find_fact(
        facts,
        "Revenues",
        "2023-03-31",
        start="2023-01-01",
        as_of="2023-06-01",
    )
    print(f"Q1 2023 revenue: {q1.value:,.0f}")

    cash = find_fact(
        facts,
        "CashAndCashEquivalentsAtCarryingValue",
        "2022-12-31",
        start=None,
        as_of="2023-06-01",
    )
    print(f"cash at 2022-12-31: {cash.value:,.0f}")


if __name__ == "__main__":
    main()
