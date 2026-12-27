"""Run the claim evaluation cases against the synthetic fixtures."""

import json
import sys
from pathlib import Path

from finresearch import Claim, load_companyfacts, verify_claim


def main() -> int:
    base = Path(__file__).parent
    data = json.loads((base / "companyfacts.json").read_text(encoding="utf-8"))
    facts = load_companyfacts(data)
    text = (base / "filing_excerpt.txt").read_text(encoding="utf-8")
    cases = json.loads(
        (base / "eval_cases.json").read_text(encoding="utf-8")
    )["cases"]

    mismatches = 0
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
        check = verify_claim(facts, text, claim, as_of=case["as_of"])
        expected = case["expected_grounded"]
        matched = check.ok == expected
        if not matched:
            mismatches += 1
        verdict = "grounded" if check.ok else "; ".join(check.problems)
        status = "ok" if matched else "MISMATCH"
        print(f"{status} {case['id']}: {verdict}")

    passed = len(cases) - mismatches
    print(f"{passed}/{len(cases)} cases matched expected verdicts")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
