from pathlib import Path

import pytest

from finresearch import Section, find_quote, html_to_text, split_sections

FIXTURE = Path(__file__).parents[1] / "examples" / "filing_excerpt.txt"
TEXT = FIXTURE.read_text(encoding="utf-8")


def test_html_blocks_become_lines_and_inline_tags_merge():
    html = (
        "<html><body><div>EXAMPLE MANUFACTURING INC.</div>"
        "<p>Revenue was <b>$940</b> million.</p></body></html>"
    )
    assert html_to_text(html) == "EXAMPLE MANUFACTURING INC.\n\nRevenue was $940 million."


def test_html_br_breaks_a_line_without_a_blank_line():
    assert html_to_text("<p>one<br>two<br/>three</p>") == "one\ntwo\nthree"


def test_html_decodes_entities_and_collapses_whitespace():
    html = "<p>Cash&nbsp;&amp;&nbsp;equivalents   were\t&#36;120</p>"
    assert html_to_text(html) == "Cash & equivalents were $120"


def test_html_drops_script_and_style_content():
    html = (
        "<html><head><style>p { color: red; }</style></head>"
        "<body><p>keep</p><script>var x = 1 < 2;</script><p>this</p></body></html>"
    )
    assert html_to_text(html) == "keep\n\nthis"


def test_html_table_cells_are_space_separated():
    html = "<table><tr><th>Metric</th><th>2022</th></tr>"
    html += "<tr><td>Revenue</td><td>940</td></tr></table>"
    assert html_to_text(html) == "Metric 2022\n\nRevenue 940"


def test_html_keeps_inline_xbrl_text():
    html = (
        "<p>Revenues of "
        "<ix:nonFraction name='us-gaap:Revenues'>940</ix:nonFraction> million</p>"
    )
    assert html_to_text(html) == "Revenues of 940 million"


def test_html_ignores_comments_and_declarations():
    html = "<!DOCTYPE html><!-- note --><p>kept</p>"
    assert html_to_text(html) == "kept"


def test_html_handles_unclosed_tags():
    assert html_to_text("<p>first<p>second") == "first\nsecond"


def test_html_splits_into_sections_and_finds_quotes():
    html = (
        "<html><body>"
        "<p>ITEM 7. MANAGEMENT'S DISCUSSION AND ANALYSIS</p>"
        "<p>Revenue for fiscal 2022 was restated from $950 million to $940 "
        "million. Cash and cash equivalents were $120 million at "
        "December 31, 2022.</p>"
        "<p>ITEM 1A. RISK FACTORS</p>"
        "<p>Our results depend on a small number of industrial customers.</p>"
        "</body></html>"
    )
    sections = split_sections(html_to_text(html))
    assert [section.item for section in sections] == ["7", "1A"]
    mdna = sections[0]
    assert mdna.title == "MANAGEMENT'S DISCUSSION AND ANALYSIS"
    assert find_quote(
        mdna.text, "Cash and cash equivalents were $120 million at December 31, 2022."
    )
    assert find_quote(sections[1].text, "industrial customers")


def test_split_sections_on_demo_filing_excerpt():
    sections = split_sections(TEXT)
    assert sections == [
        Section(
            item="7",
            title="MANAGEMENT'S DISCUSSION AND ANALYSIS",
            text=(
                "Revenue for fiscal 2022 was restated from $950 million to $940 million.\n"
                "The restatement corrects an error in the timing of revenue recognition for\n"
                "certain equipment sales. Cash and cash equivalents were $120 million at\n"
                "December 31, 2022."
            ),
        ),
        Section(
            item="1A",
            title="RISK FACTORS",
            text=(
                "Our results depend on a small number of industrial customers, and losing\n"
                "one of them could reduce annual revenue by more than 10%."
            ),
        ),
    ]


def test_split_sections_accepts_heading_variants():
    text = (
        "Item 7:  Results   of Operations \nbody one\n"
        "Item 1a. risk factors\nbody two\n"
        "item 12.\tExhibits\nbody three\n"
    )
    sections = split_sections(text)
    assert [(s.item, s.title, s.text) for s in sections] == [
        ("7", "Results of Operations", "body one"),
        ("1A", "risk factors", "body two"),
        ("12", "Exhibits", "body three"),
    ]


def test_split_sections_ignores_text_before_first_heading():
    sections = split_sections("preamble\nItem 1. Business\nwe make things\n")
    assert sections == [Section(item="1", title="Business", text="we make things")]


def test_split_sections_allows_empty_body():
    sections = split_sections("Item 1. Business\nITEM 1A. RISK FACTORS\nrisk text\n")
    assert sections[0] == Section(item="1", title="Business", text="")
    assert sections[1].text == "risk text"


def test_split_sections_returns_empty_list_without_headings():
    assert split_sections("just filing text\nno headings here\n") == []


def test_split_sections_keeps_blank_lines_inside_body():
    text = "Item 7. Results\nfirst paragraph\n\nsecond paragraph\n"
    assert split_sections(text)[0].text == "first paragraph\n\nsecond paragraph"


def test_split_sections_ignores_inline_item_references():
    text = (
        "Item 1. Business\n"
        "See Item 1A. Risk Factors for details.\n"
        "Item 1A. Risk Factors\n"
        "risk body\n"
    )
    sections = split_sections(text)
    assert [(s.item, s.text) for s in sections] == [
        ("1", "See Item 1A. Risk Factors for details."),
        ("1A", "risk body"),
    ]


def test_split_sections_requires_title_on_heading_line():
    text = "Item 1A.\nRisk Factors\nsome body\n"
    assert split_sections(text) == []


def test_split_sections_returns_duplicate_headings_in_order():
    text = "Item 1. Business\n14\nItem 1A. Risk Factors\n22\nItem 1. Business\nreal body\n"
    sections = split_sections(text)
    assert [(s.item, s.text) for s in sections] == [
        ("1", "14"),
        ("1A", "22"),
        ("1", "real body"),
    ]


@pytest.mark.parametrize("html", ["", "   \n", None, 5])
def test_html_to_text_rejects_invalid_html(html):
    with pytest.raises(ValueError, match="html:"):
        html_to_text(html)


@pytest.mark.parametrize("text", ["", "   \n", None, 5])
def test_split_sections_rejects_invalid_text(text):
    with pytest.raises(ValueError, match="text:"):
        split_sections(text)


def test_section_is_frozen():
    section = Section(item="1", title="Business", text="body")
    with pytest.raises(AttributeError):
        section.item = "2"
