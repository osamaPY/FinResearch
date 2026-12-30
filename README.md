# FinResearch

Live demo: <https://osamapy.github.io/FinResearch/>

Small Python tools for grounding financial numbers in SEC filings. The package
reads SEC XBRL company facts JSON, selects facts as they were known on a given
date so a later amendment does not leak into an earlier snapshot, turns filing
HTML into plain text with Item sections, locates quoted citations in that text,
checks an extracted claim (a metric value plus its quote) against both, and
pulls claim candidates from sentences whose dollar amount matches a fact.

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
- `html_to_text(html)` converts filing HTML to plain text. Block tags become
  line breaks, `<br>` ends a line, table cells are space separated, script and
  style contents are dropped, and whitespace runs collapse to one space.
- `split_sections(text)` splits filing text into `Section(item, title, text)`
  records in document order. A heading is a line starting with `Item <number>`
  followed by `.` or `:` and a title on the same line.
- `find_quote(text, quote)` checks that a quote appears in filing text and
  returns a `QuoteLocation(start, end, line)` or `None`. Whitespace is
  collapsed, so line wraps and extra spaces do not break a match; case and
  punctuation must match. The first occurrence is returned.
- `verify_claim(facts, text, claim, as_of=...)` checks a `Claim` (concept,
  period, value, quote) against the point-in-time XBRL fact and the filing
  text. Use `start=None` for instant facts such as balance sheet balances.
  The result is a `ClaimCheck` with the matched `Fact`, the `QuoteLocation`,
  and a tuple of problems; `ok` is true when there are none.
- `extract_claims(facts, text, as_of=...)` finds sentences with dollar amounts
  (`$940 million`, `$1.2 billion`) that equal a reported USD fact and returns
  `Claim` records with the sentence as the quote. It uses the facts known on
  `as_of`, or the latest filing per period when `as_of` is omitted.

## Install

Python 3.10+, no runtime dependencies.

```powershell
pip install "finresearch @ git+https://github.com/osamaPY/FinResearch.git@v0.5.2"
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

from finresearch import (
    Claim,
    extract_claims,
    facts_as_of,
    find_fact,
    load_companyfacts,
    split_sections,
    verify_claim,
)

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

for section in split_sections(filing):
    print(section.item, section.title, len(section.text))
# 7 MANAGEMENT'S DISCUSSION AND ANALYSIS 237
# 1A RISK FACTORS 130

claims = extract_claims(facts, filing, as_of="2023-06-01")
print([(c.concept, c.value) for c in claims])
# [('Revenues', 940000000.0), ('CashAndCashEquivalentsAtCarryingValue', 120000000.0)]

claim = Claim(
    concept="Revenues",
    start="2022-01-01",
    end="2022-12-31",
    value=940_000_000,
    quote="Revenue for fiscal 2022 was restated from $950 million to $940 million.",
)
check = verify_claim(facts, filing, claim, as_of="2023-06-01")
print(check.ok, check.fact.form, check.quote_location.line)  # True 10-K/A 7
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
sections: Item 7 (MANAGEMENT'S DISCUSSION AND ANALYSIS), Item 1A (RISK FACTORS)
quote inside Item 7: True
extracted as of 2023-03-01: Revenues 950,000,000; CashAndCashEquivalentsAtCarryingValue 120,000,000
extracted as of 2023-06-01: Revenues 940,000,000; CashAndCashEquivalentsAtCarryingValue 120,000,000
claim grounded: True, quote on line 7
stale claim: False (value 950000000 does not match reported value 940000000.0)
```

## Evaluation set

`examples/eval_cases.json` has hand-written claim cases over the synthetic
fixtures: grounded claims, a stale pre-amendment value, a fact claimed before
its filing date, a wrong value, and a paraphrased quote. Run them with:

```powershell
python examples/evaluate.py
```

The script prints each case and exits non-zero if a verdict differs from
`expected_grounded`; all 7 cases match on the committed fixtures. Each case's
`as_of` date filters the XBRL facts, and every quote is checked against the
same filing excerpt.

## Demo page

`reports/build_report.py` runs the library over the synthetic fixtures and
writes a self-contained page to `docs/index.html`. It shows the point-in-time
facts before and after the amendment, extracted claims for both dates, the
evaluation case verdicts, and the filing sections.

```powershell
python reports/build_report.py
```

The page is plain HTML with no external assets. A test checks that the
committed `docs/index.html` matches the generator output.

## Rules

- Dates must be `YYYY-MM-DD`. A duration fact needs `start <= end`; an instant
  fact (for example cash on the balance sheet date) has no `start`.
- `facts_as_of` keeps the fact with the largest `(filed, accession)` for each
  period. Two facts with the same `filed` and `accession` but different values
  raise `ValueError`.
- `find_fact` returns `None` when nothing matches.
- `split_sections` ignores text before the first heading. A section with no
  body has `text=""`, and a line where an Item is referenced mid-sentence is
  not a heading. A table of contents that repeats headings on their own lines
  yields duplicate sections in document order.
- `find_quote` requires a non-empty text and quote. It does not normalize case,
  punctuation or curly quotes.
- `verify_claim` compares the claim value exactly with the reported float and
  lists every problem it finds. Without `as_of`, two filings reporting the same
  period raise the same ambiguity error as `find_fact`.
- `extract_claims` only matches exact USD fact values. Blank lines separate
  paragraphs and sentences split at `.`, `!` or `?` followed by whitespace, so
  abbreviations like `Inc.` split a sentence.

## Tests

```powershell
pytest
```

The suite covers parsing and validation of the companyfacts shape (including
error paths), date handling, period keys, filtering by filing date, amendment
override, same-day accession tie-breaking, conflicting duplicates, sorted
output, ambiguity when `start` is omitted, and input validation for
`find_fact`. Filing tests cover HTML block and inline tags, line breaks,
entities, script/style removal, table cells, section headings, bodies and
validation. Quote tests cover line wraps, tabs, CRLF endings, line numbers,
exact offsets, missing quotes, case and punctuation sensitivity, and input
validation. Claim tests cover grounded claims, point-in-time values, missing
facts and quotes, value mismatches, combined problems, validation, and the
evaluation cases. Extraction tests cover point-in-time selection, amount
formats, unit filtering, duplicate handling, wrapped lines, and validation.
Report tests cover snapshot selection, case verdicts, HTML escaping, the
self-contained page, and freshness of the committed page.

## Limitations

- The package does not download from SEC EDGAR. You pass a parsed
  `companyfacts` JSON object or filing HTML/text from a file you already have.
- `html_to_text` is a basic tag-to-text conversion, not a full HTML renderer:
  layout and table structure are lost beyond line breaks and cell spaces.
- Section splitting needs the Item title on the heading line; table-of-contents
  entries that look like headings can show up as sections.
- `extract_claims` is a rule-based matcher, not an LLM extractor. It only
  parses `$` amounts with full scale words (`thousand`, `million`, `billion`,
  `trillion`) and only matches them to USD facts with an identical value, so
  rounded prose figures and other units are missed. The evaluation set in
  `examples/eval_cases.json` is hand-written over the synthetic fixtures, not
  public filings.
- Values are stored as floats, not exact decimals, and claim values are
  compared without a tolerance.
