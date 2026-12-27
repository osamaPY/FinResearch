"""Check an extracted metric and its quote against facts and filing text."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from .citations import QuoteLocation, find_quote
from .xbrl import Fact, find_fact


@dataclass(frozen=True)
class Claim:
    """An extracted metric and the quote that is supposed to support it.

    ``start`` is the period start for duration facts and ``None`` for instant
    facts such as balance sheet balances. ``value`` is compared exactly with
    the reported XBRL value.
    """

    concept: str
    start: date | str | None
    end: date | str
    value: float
    quote: str
    unit: str = "USD"
    taxonomy: str = "us-gaap"


@dataclass(frozen=True)
class ClaimCheck:
    """Result of verifying a claim against facts and filing text."""

    fact: Fact | None
    quote_location: QuoteLocation | None
    problems: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.problems


def _iso(value: date | str) -> str:
    return value.isoformat() if isinstance(value, date) else value


def verify_claim(
    facts: list[Fact],
    text: str,
    claim: Claim,
    *,
    as_of: date | str | None = None,
) -> ClaimCheck:
    """Check a claim's value against the XBRL fact and its quote against text.

    ``facts`` and ``as_of`` follow :func:`finresearch.find_fact`. Every
    mismatch is collected in ``problems`` so callers see all of them at once.
    """
    if not isinstance(claim, Claim):
        raise TypeError("claim: expected a Claim")
    value = claim.value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("value: expected a finite number")
    try:
        finite = math.isfinite(float(value))
    except OverflowError:
        finite = False
    if not finite:
        raise ValueError("value: expected a finite number")

    fact = find_fact(
        facts,
        claim.concept,
        claim.end,
        start=claim.start,
        unit=claim.unit,
        taxonomy=claim.taxonomy,
        as_of=as_of,
    )
    quote_location = find_quote(text, claim.quote)

    problems: list[str] = []
    if fact is None:
        period = _iso(claim.end)
        if claim.start is not None:
            period = f"{_iso(claim.start)}..{period}"
        if as_of is not None:
            period = f"{period} as of {_iso(as_of)}"
        problems.append(
            f"no {claim.taxonomy}:{claim.concept} {claim.unit} fact for {period}"
        )
    elif value != fact.value:
        problems.append(
            f"value {value!r} does not match reported value {fact.value!r}"
        )
    if quote_location is None:
        problems.append("quote not found in filing text")
    return ClaimCheck(
        fact=fact, quote_location=quote_location, problems=tuple(problems)
    )
