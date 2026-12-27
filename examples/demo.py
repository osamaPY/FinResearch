"""Load the synthetic company facts fixture and select facts by filing date."""

import json
from pathlib import Path

from finresearch import (
    facts_as_of,
    find_fact,
    find_quote,
    load_companyfacts,
    split_sections,
)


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

    filing = (Path(__file__).parent / "filing_excerpt.txt").read_text(
        encoding="utf-8"
    )
    quote = (
        "Cash and cash equivalents were $120 million at December 31, 2022."
    )
    found = find_quote(filing, quote)
    print(f"quote found on line {found.line} at offset {found.start}")
    missing = find_quote(filing, "Revenue for fiscal 2022 was $940 million.")
    print(f"paraphrased quote: {missing}")

    sections = split_sections(filing)
    summary = ", ".join(f"Item {s.item} ({s.title})" for s in sections)
    print(f"sections: {summary}")
    mdna = next(s for s in sections if s.item == "7")
    print(f"quote inside Item 7: {find_quote(mdna.text, quote) is not None}")


if __name__ == "__main__":
    main()
