"""Check that a quoted citation appears in filing text."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class QuoteLocation:
    """Where a quote appears in the source text.

    ``start`` and ``end`` are Python string offsets into the original text
    (``end`` is exclusive), and ``line`` is 1-based.
    """

    start: int
    end: int
    line: int


def _collapse_spaces(text: str) -> tuple[str, list[int]]:
    """Collapse each whitespace run to one space, keeping original offsets."""
    chars: list[str] = []
    offsets: list[int] = []
    in_space = False
    for index, char in enumerate(text):
        if char.isspace():
            if not in_space:
                chars.append(" ")
                offsets.append(index)
                in_space = True
        else:
            chars.append(char)
            offsets.append(index)
            in_space = False
    return "".join(chars), offsets


def find_quote(text: str, quote: str) -> QuoteLocation | None:
    """Find ``quote`` in ``text`` and return its location, or ``None``.

    Matching is exact apart from whitespace: any run of whitespace in the
    text or quote (line wraps, tabs, multiple spaces) counts as one space,
    and leading/trailing whitespace in the quote is ignored. Case and
    punctuation must match. When the quote appears more than once, the first
    occurrence is returned.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text: expected a non-empty string")
    if not isinstance(quote, str) or not quote.strip():
        raise ValueError("quote: expected a non-empty string")

    collapsed_text, offsets = _collapse_spaces(text)
    needle = " ".join(quote.split())
    position = collapsed_text.find(needle)
    if position == -1:
        return None
    start = offsets[position]
    end = offsets[position + len(needle) - 1] + 1
    line = text.count("\n", 0, start) + 1
    return QuoteLocation(start=start, end=end, line=line)
