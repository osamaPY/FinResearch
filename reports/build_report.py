"""Build the self-contained FinResearch demo page.

Run from the repo root after installing the package:

    python reports/build_report.py

The page runs the library over the synthetic fixtures in ``examples/`` and
writes ``docs/index.html``.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from pathlib import Path

from finresearch import (
    Claim,
    extract_claims,
    facts_as_of,
    find_fact,
    load_companyfacts,
    split_sections,
    verify_claim,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = REPO_ROOT / "docs" / "index.html"
FIXTURES = REPO_ROOT / "examples"
SNAPSHOT_DATES = ("2023-03-01", "2023-06-01")
REVENUE_CONCEPT = "Revenues"
REVENUE_START = "2022-01-01"
REVENUE_END = "2022-12-31"


@dataclass(frozen=True)
class Snapshot:
    as_of: str
    fact_count: int
    revenue_value: float
    revenue_form: str
    revenue_filed: str


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    as_of: str
    concept: str
    value: float
    grounded: bool
    expected: bool
    problems: tuple[str, ...]
    quote_line: int | None


def load_fixtures(directory=FIXTURES):
    base = Path(directory)
    data = json.loads((base / "companyfacts.json").read_text(encoding="utf-8"))
    facts = load_companyfacts(data)
    text = (base / "filing_excerpt.txt").read_text(encoding="utf-8")
    cases = json.loads(
        (base / "eval_cases.json").read_text(encoding="utf-8")
    )["cases"]
    return facts, text, cases


def collect_snapshots(facts):
    snapshots = []
    for as_of in SNAPSHOT_DATES:
        known = facts_as_of(facts, as_of)
        revenue = find_fact(
            known,
            REVENUE_CONCEPT,
            REVENUE_END,
            start=REVENUE_START,
        )
        if revenue is None:
            raise ValueError(f"fixture has no FY2022 revenue as of {as_of}")
        snapshots.append(
            Snapshot(
                as_of=as_of,
                fact_count=len(known),
                revenue_value=revenue.value,
                revenue_form=revenue.form,
                revenue_filed=revenue.filed.isoformat(),
            )
        )
    return snapshots


def run_cases(facts, text, cases):
    results = []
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
        results.append(
            CaseResult(
                case_id=case["id"],
                as_of=case["as_of"],
                concept=case["concept"],
                value=case["value"],
                grounded=check.ok,
                expected=bool(case["expected_grounded"]),
                problems=check.problems,
                quote_line=(
                    check.quote_location.line
                    if check.quote_location is not None
                    else None
                ),
            )
        )
    return results


def _money(value):
    return f"{value:,.0f}"


def _period(start, end):
    if start is None:
        return str(end)
    return f"{start}..{end}"


def _table(headers, rows):
    head = "".join(f"<th>{html.escape(cell)}</th>" for cell in headers)
    body = "\n".join(
        "<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return (
        f"<table>\n<thead><tr>{head}</tr></thead>\n<tbody>\n{body}\n</tbody>\n"
        "</table>"
    )


def render_report(fixtures=FIXTURES):
    facts, text, cases = load_fixtures(fixtures)
    snapshots = collect_snapshots(facts)
    results = run_cases(facts, text, cases)
    sections = split_sections(text)

    snapshot_rows = [
        (
            snapshot.as_of,
            str(snapshot.fact_count),
            _money(snapshot.revenue_value),
            snapshot.revenue_form,
            snapshot.revenue_filed,
        )
        for snapshot in snapshots
    ]
    extraction_rows = []
    for as_of in SNAPSHOT_DATES:
        for claim in extract_claims(facts, text, as_of=as_of):
            extraction_rows.append(
                (
                    as_of,
                    claim.concept,
                    _period(claim.start, claim.end),
                    _money(claim.value),
                    claim.quote,
                )
            )
    case_rows = [
        (
            result.case_id,
            result.as_of,
            result.concept,
            _money(result.value),
            "grounded" if result.grounded else "; ".join(result.problems),
            str(result.quote_line) if result.quote_line is not None else "not found",
        )
        for result in results
    ]
    section_rows = [
        (section.item, section.title, str(len(section.text)))
        for section in sections
    ]

    matched = sum(1 for result in results if result.grounded == result.expected)
    grounded = sum(1 for result in results if result.grounded)
    rejected = len(results) - grounded
    first = facts[0]
    entity = html.escape(f"{first.entity_name} (CIK {first.cik})")

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FinResearch demo</title>
<style>
body {{ max-width: 760px; margin: 2rem auto; padding: 0 1rem;
  font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
  line-height: 1.5; color: #111; background: #fff; }}
h1 {{ font-size: 1.6rem; font-weight: 600; }}
h2 {{ font-size: 1.2rem; font-weight: 600; margin-top: 2rem; }}
table {{ border-collapse: collapse; margin: 1rem 0; font-size: 0.9rem; }}
th, td {{ border: 1px solid #bbb; padding: 0.3rem 0.6rem;
  text-align: left; vertical-align: top; }}
code {{ font-family: ui-monospace, Consolas, monospace; font-size: 0.9em; }}
</style>
</head>
<body>
<h1>FinResearch demo</h1>
<p>This page runs the library over the synthetic fixtures in
<code>examples/</code>: a made-up company, {entity}, with a 2022 10-K, a
2023 10-K/A that restates 2022 revenue, a Q1 2023 10-Q, and a short filing
excerpt. The data is not from a real filing. Regenerate the page with
<code>python reports/build_report.py</code>.</p>

<h2>Point-in-time facts</h2>
<p>Selecting facts as of a date drops anything filed later, so an amendment
cannot leak into an earlier snapshot. The same lookup sees
{_money(snapshots[0].revenue_value)} before the 10-K/A and
{_money(snapshots[1].revenue_value)} after it.</p>
{_table(("as of", "facts known", "FY2022 revenue", "form", "filed"), snapshot_rows)}

<h2>Extracted claims</h2>
<p>Rule-based extraction matches dollar amounts in the filing text to reported
USD facts known on the same date. The excerpt sentence mentions both figures,
so the extracted value depends on the as-of date.</p>
{_table(("as of", "metric", "period", "value", "quote"), extraction_rows)}

<h2>Claim checks</h2>
<p>Each hand-written evaluation case checks a claimed value and quote against
the facts and filing text. {matched}/{len(results)} cases matched their
expected verdict: {grounded} grounded and {rejected} rejected.</p>
{_table(("case", "as of", "metric", "claimed value", "verdict", "quote line"), case_rows)}

<h2>Filing sections</h2>
<p>The excerpt splits into Item sections by heading lines.</p>
{_table(("item", "title", "characters"), section_rows)}

<h2>Notes</h2>
<ul>
<li>The fixtures are synthetic and committed to the repo; nothing is downloaded
from SEC EDGAR.</li>
<li>Extraction is rule-based: it only matches exact USD fact values for
<code>$</code> amounts with full scale words, so rounded prose figures are
missed.</li>
<li>Claim values are compared exactly with the reported float, without a
tolerance.</li>
</ul>
</body>
</html>
"""
    return page


def build_report(output=DEFAULT_OUTPUT, fixtures=FIXTURES):
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report(fixtures), encoding="utf-8", newline="\n")
    return path


def main():
    path = build_report()
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
