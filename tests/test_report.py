import json
import shutil
from pathlib import Path

from reports.build_report import (
    FIXTURES,
    _table,
    build_report,
    collect_snapshots,
    load_fixtures,
    render_report,
    run_cases,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_snapshots_pick_up_the_amendment():
    facts, _, _ = load_fixtures()
    before, after = collect_snapshots(facts)

    assert (before.as_of, before.fact_count) == ("2023-03-01", 4)
    assert before.revenue_value == 950_000_000.0
    assert before.revenue_form == "10-K"
    assert (after.as_of, after.fact_count) == ("2023-06-01", 5)
    assert after.revenue_value == 940_000_000.0
    assert after.revenue_form == "10-K/A"


def test_cases_match_expected_verdicts():
    facts, text, cases = load_fixtures()
    results = run_cases(facts, text, cases)

    assert len(results) == 7
    assert all(r.grounded == r.expected for r in results)
    by_id = {r.case_id: r for r in results}
    assert by_id["revenue_stale_value_after_amendment"].problems == (
        "value 950000000 does not match reported value 940000000.0",
    )
    assert by_id["cash_paraphrased_quote"].problems == (
        "quote not found in filing text",
    )
    assert by_id["cash_paraphrased_quote"].quote_line is None
    assert by_id["cash_fy2022"].quote_line == 9


def test_table_escapes_cell_text():
    rendered = _table(("h<1>",), [("<script>x</script>",)])

    assert "<script>" not in rendered
    assert "&lt;script&gt;x&lt;/script&gt;" in rendered
    assert "<th>h&lt;1&gt;</th>" in rendered


def test_build_report_writes_self_contained_page(tmp_path):
    path = build_report(tmp_path / "index.html")
    page = path.read_text(encoding="utf-8")

    assert page.startswith("<!doctype html>")
    assert "FinResearch demo" in page
    for heading in (
        "Point-in-time facts",
        "Extracted claims",
        "Claim checks",
        "Filing sections",
        "Notes",
    ):
        assert f"<h2>{heading}</h2>" in page
    assert page.count("<table>") == 4
    assert "7/7 cases matched their" in page
    assert "3 grounded and 4 rejected" in page
    for case_id in (
        "revenue_fy2022_before_amendment",
        "cash_paraphrased_quote",
    ):
        assert case_id in page
    for marker in ("<script", "<link", " src=", " href="):
        assert marker not in page


def test_report_counts_a_mismatched_verdict(tmp_path):
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    shutil.copy(FIXTURES / "companyfacts.json", fixtures)
    shutil.copy(FIXTURES / "filing_excerpt.txt", fixtures)
    cases = json.loads(
        (FIXTURES / "eval_cases.json").read_text(encoding="utf-8")
    )
    cases["cases"][0]["expected_grounded"] = False
    (fixtures / "eval_cases.json").write_text(
        json.dumps(cases), encoding="utf-8"
    )

    page = render_report(fixtures)

    assert "6/7 cases matched their" in page


def test_committed_report_matches_generated():
    committed = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")

    assert committed == render_report()
