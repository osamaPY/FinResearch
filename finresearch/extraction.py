"""Extract claim candidates from filing text using reported dollar values."""

from __future__ import annotations

import math
import re
from datetime import date
from decimal import Decimal

from .claims import Claim
from .xbrl import Fact, facts_as_of

_SCALES = {
    "thousand": 10**3,
    "million": 10**6,
    "billion": 10**9,
    "trillion": 10**12,
}
_AMOUNT = re.compile(
    r"\$\s*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)"
    r"(?:\s*(thousand|million|billion|trillion)\b|(?![0-9A-Za-z]|,[0-9]))",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"[.!?](?:\s+|$)")


def _parse_amount(number: str, scale: str | None) -> float | None:
    amount = Decimal(number.replace(",", ""))
    if scale is not None:
        amount *= _SCALES[scale.lower()]
    value = float(amount)
    return value if math.isfinite(value) else None


def _sentences(text: str) -> list[str]:
    sentences: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        flat = " ".join(block.split())
        if not flat:
            continue
        start = 0
        for match in _SENTENCE_END.finditer(flat):
            sentence = flat[start : match.start() + 1]
            if sentence.strip():
                sentences.append(sentence)
            start = match.end()
        tail = flat[start:].strip()
        if tail:
            sentences.append(tail)
    return sentences


def extract_claims(
    facts: list[Fact],
    text: str,
    *,
    as_of: date | str | None = None,
) -> list[Claim]:
    """Extract claims from sentences whose dollar amount matches a fact.

    Blank lines separate paragraphs, and sentences are split at sentence-ending
    punctuation; whitespace inside a sentence is collapsed. Every dollar amount
    such as ``$940 million`` or ``$1.2 billion`` is compared exactly with the
    USD facts in ``facts``, filtered to ``as_of`` when given and to the latest
    filing per period otherwise. A matching fact produces a :class:`Claim`
    that copies the fact's concept, period, unit and taxonomy and uses the
    sentence as its quote. Sentences whose amount matches several facts
    produce one claim per fact.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text: expected a non-empty string")
    pool = facts_as_of(facts, as_of if as_of is not None else date.max)

    by_value: dict[float, list[Fact]] = {}
    for fact in pool:
        if fact.unit == "USD":
            by_value.setdefault(fact.value, []).append(fact)

    claims: list[Claim] = []
    for sentence in _sentences(text):
        seen: set[Fact] = set()
        for match in _AMOUNT.finditer(sentence):
            value = _parse_amount(match.group(1), match.group(2))
            if value is None:
                continue
            for fact in by_value.get(value, ()):
                if fact in seen:
                    continue
                seen.add(fact)
                claims.append(
                    Claim(
                        concept=fact.concept,
                        start=fact.start,
                        end=fact.end,
                        value=fact.value,
                        quote=sentence,
                        unit=fact.unit,
                        taxonomy=fact.taxonomy,
                    )
                )
    return claims
