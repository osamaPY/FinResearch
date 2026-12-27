from pathlib import Path

import pytest

from finresearch import QuoteLocation, find_quote

FIXTURE = Path(__file__).parents[1] / "examples" / "filing_excerpt.txt"
TEXT = (FIXTURE).read_text(encoding="utf-8")


def test_finds_exact_quote():
    text = "alpha beta\ngamma\n"
    location = find_quote(text, "beta")
    assert location == QuoteLocation(start=6, end=10, line=1)
    assert text[location.start : location.end] == "beta"


def test_matches_across_line_wrap_and_extra_spaces():
    text = "Revenue for fiscal 2022 was restated\nfrom\t$950 million to $940 million.\n"
    quote = "Revenue for fiscal 2022 was restated from $950 million to $940 million."
    location = find_quote(
        text,
        "Revenue for fiscal 2022 was restated from\t$950   million to $940 million.",
    )
    assert location is not None
    assert text[location.start : location.end].split() == quote.split()
    assert (location.start, location.end, location.line) == (0, len(text) - 1, 1)


def test_ignores_leading_and_trailing_whitespace_in_quote():
    text = "one two three"
    assert find_quote(text, "  two \n") == QuoteLocation(start=4, end=7, line=1)


def test_returns_none_when_quote_is_missing():
    assert find_quote("alpha beta", "gamma") is None
    assert find_quote("alpha beta", "alpha gamma") is None


def test_case_and_punctuation_must_match():
    assert find_quote("Revenue was $940 million.", "revenue was $940 million.") is None
    assert find_quote("Revenue was $940 million.", "Revenue was $940 million,") is None


def test_returns_first_occurrence():
    text = "first match\nsecond match\n"
    assert find_quote(text, "match") == QuoteLocation(start=6, end=11, line=1)
    assert find_quote(text, "match\nsecond") == QuoteLocation(
        start=6, end=18, line=1
    )


def test_line_number_counts_previous_newlines():
    text = "line one\r\nline two\r\nline three\r\n"
    location = find_quote(text, "line three")
    assert location is not None
    assert location.line == 3
    assert text[location.start : location.end] == "line three"


def test_quote_at_end_of_text_and_whole_text():
    text = "start\nend"
    assert find_quote(text, "end") == QuoteLocation(start=6, end=9, line=2)
    assert find_quote("  only  ", "only") == QuoteLocation(start=2, end=6, line=1)


def test_non_breaking_space_counts_as_whitespace():
    text = "revenue\u00a0was\n$940"
    location = find_quote(text, "revenue was $940")
    assert location is not None
    assert (location.start, location.end, location.line) == (0, len(text), 1)


def test_finds_quote_in_demo_filing_excerpt():
    location = find_quote(
        TEXT,
        "The restatement corrects an error in the timing of revenue recognition "
        "for certain equipment sales.",
    )
    assert location is not None
    assert location.line == 8
    assert (
        TEXT[location.start : location.end]
        == "The restatement corrects an error in the timing of revenue recognition for\n"
        "certain equipment sales."
    )
    assert find_quote(TEXT, "Revenue for fiscal 2022 was $940 million.") is None


@pytest.mark.parametrize("text", ["", "   \n", None, 5])
def test_rejects_invalid_text(text):
    with pytest.raises(ValueError, match="text:"):
        find_quote(text, "quote")


@pytest.mark.parametrize("quote", ["", " \t\n", None, 5])
def test_rejects_invalid_quote(quote):
    with pytest.raises(ValueError, match="quote:"):
        find_quote("some filing text", quote)


def test_location_is_frozen():
    location = find_quote("alpha", "alpha")
    with pytest.raises(AttributeError):
        location.start = 1
