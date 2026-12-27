# FinResearch

Small Python tools for grounding financial numbers in SEC filings. The package
reads SEC XBRL company facts JSON, selects facts as they were known on a given
date so a later amendment does not leak into an earlier snapshot, and locates
quoted citations in filing text.

## What it does

- `load_companyfacts(data)` validates a parsed SEC `companyfacts` JSON object
  and returns sorted `Fact` records. Bad fields raise `ValueError` with the
  path to the entry.
- `facts_as_of(facts, as_of)` drops facts filed after `as_of` and keeps one
  fact per `(taxonomy, concept, unit, start, end)`. The latest
  `(filed, accession)` wins, so a `10-K/A` replaces the restated `10-K` numbers.
- `find_fact(facts, concept, end, start=..., unit=..., taxonomy=..., as_of=...)`
  looks up one fact. Pass `start` to choose a duration period or `start=None`
  for instant facts. If several start dates match and `start` is omitted, it
  raises `ValueError` instead of guessing.
- `find_quote(text, quote)` checks that a quote appears in filing text and
  returns a `QuoteLocation(start, end, line)` or `None`. Whitespace is
  collapsed, so line wraps and extra spaces do not break a match; case and
  punctuation must match. The first occurrence is returned.

## Install

Python 3.10+, no runtime dependencies.

```powershell
pip install "finresearch @ git+https://github.com/osamaPY/FinResearch.git@v0.1.0"
```

For development:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python examples/demo.py
```

## Example

`examples/companyfacts.json` is made-up data for a fictional company. It has a
2022 `10-K`, a 2023 `10-K/A` that restates 2022 revenue, and a Q1 2023 `10-Q`.

```python
import json
from pathlib import Path

from finresearch import facts_as_of, find_fact, load_companyfacts

data = json.loads(Path("examples/companyfacts.json").read_text(encoding="utf-8"))
facts = load_companyfacts(data)

before = find_fact(
    facts, "Revenues", "2022-12-31", start="2022-01-01", as_of="2023-03-01"
)
after = find_fact(
    facts, "Revenues", "2022-12-31", start="2022-01-01", as_of="2023-06-01"
)
print(before.value, before.form)  # 950000000.0 10-K
print(after.value, after.form)    # 940000000.0 10-K/A
print(len(facts_as_of(facts, "2023-06-01")))  # 5

filing = Path("examples/filing_excerpt.txt").read_text(encoding="utf-8")
found = find_quote(
    filing,
    "Cash and cash equivalents were $120 million at December 31, 2022.",
)
print(found.line, found.start, found.end)  # 9 320 385
```

`python examples/demo.py` prints:

```text
loaded 6 facts for Example Manufacturing Inc. (CIK 9999999)
2023-03-01: 4 facts, FY2022 revenue 950,000,000 (10-K, filed 2023-02-15)
2023-06-01: 5 facts, FY2022 revenue 940,000,000 (10-K/A, filed 2023-05-01)
Q1 2023 revenue: 240,000,000
cash at 2022-12-31: 120,000,000
quote found on line 9 at offset 320
paraphrased quote: None
```

## Rules

- Dates must be `YYYY-MM-DD`. A duration fact needs `start <= end`; an instant
  fact (for example cash on the balance sheet date) has no `start`.
- `facts_as_of` keeps the fact with the largest `(filed, accession)` for each
  period. Two facts with the same `filed` and `accession` but different values
  raise `ValueError`.
- `find_fact` returns `None` when nothing matches.
- `find_quote` requires a non-empty text and quote. It does not normalize case,
  punctuation or curly quotes.

## Tests

```powershell
pytest
```

The suite covers parsing and validation of the companyfacts shape (including
error paths), date handling, period keys, filtering by filing date, amendment
override, same-day accession tie-breaking, conflicting duplicates, sorted
output, ambiguity when `start` is omitted, and input validation for
`find_fact`. Quote tests cover line wraps, tabs, CRLF endings, line numbers,
exact offsets, missing quotes, case and punctuation sensitivity, and input
validation.

## Limitations

- The package does not download from SEC EDGAR. You pass a parsed
  `companyfacts` JSON object from a file you already have.
- Only XBRL company facts are handled. Filing text, section extraction,
  section extraction, LLM extraction and an evaluation dataset are not built
  yet. Quote lookup expects plain text; the package does not convert filing
  HTML to text.
- Values are stored as floats, not exact decimals.
