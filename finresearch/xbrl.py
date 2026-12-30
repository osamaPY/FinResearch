"""Parse SEC company facts JSON and select facts as known on a date."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_UNSET = object()


@dataclass(frozen=True)
class Fact:
    """One reported XBRL fact from an SEC companyfacts file."""

    cik: int
    entity_name: str
    taxonomy: str
    concept: str
    unit: str
    value: float
    start: date | None
    end: date
    fiscal_year: int | None
    fiscal_period: str | None
    form: str
    filed: date
    accession: str
    frame: str | None


def _parse_date(value: object, where: str) -> date:
    if not isinstance(value, str) or not _ISO_DATE.match(value):
        raise ValueError(f"{where}: expected a YYYY-MM-DD date string")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{where}: invalid date {value!r}") from None


def _coerce_date(value: object, name: str) -> date:
    if isinstance(value, datetime):
        raise ValueError(f"{name}: expected a date or YYYY-MM-DD string")
    if isinstance(value, date):
        return value
    return _parse_date(value, name)


def _require_text(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where}: expected a non-empty string")
    return value


def _optional_text(entry: dict, key: str, where: str) -> str | None:
    if entry.get(key) is None:
        return None
    return _require_text(entry[key], f"{where}.{key}")


def _sort_key(fact: Fact) -> tuple:
    return (
        fact.taxonomy,
        fact.concept,
        fact.unit,
        fact.start or date.min,
        fact.end,
        fact.filed,
        fact.accession,
    )


def load_companyfacts(data: object) -> list[Fact]:
    """Validate parsed SEC company facts JSON and return its facts sorted."""
    if not isinstance(data, dict):
        raise ValueError("companyfacts: expected a JSON object")
    cik = data.get("cik")
    if isinstance(cik, bool) or not isinstance(cik, int) or cik <= 0:
        raise ValueError("cik: expected a positive integer")
    entity_name = _require_text(data.get("entityName"), "entityName")
    facts_by_taxonomy = data.get("facts")
    if not isinstance(facts_by_taxonomy, dict):
        raise ValueError("facts: expected an object")

    facts: list[Fact] = []
    for taxonomy, concepts in facts_by_taxonomy.items():
        if not isinstance(taxonomy, str) or not taxonomy.strip():
            raise ValueError("facts: taxonomy names must be non-empty strings")
        where_taxonomy = f"facts.{taxonomy}"
        if not isinstance(concepts, dict):
            raise ValueError(f"{where_taxonomy}: expected an object")
        for concept, body in concepts.items():
            if not isinstance(concept, str) or not concept.strip():
                raise ValueError(
                    f"{where_taxonomy}: concept names must be non-empty strings"
                )
            where_concept = f"{where_taxonomy}.{concept}"
            if not isinstance(body, dict):
                raise ValueError(f"{where_concept}: expected an object")
            units = body.get("units")
            if not isinstance(units, dict):
                raise ValueError(f"{where_concept}.units: expected an object")
            for unit, entries in units.items():
                if not isinstance(unit, str) or not unit.strip():
                    raise ValueError(
                        f"{where_concept}.units: unit names must be non-empty strings"
                    )
                where_unit = f"{where_concept}.units.{unit}"
                if not isinstance(entries, list):
                    raise ValueError(f"{where_unit}: expected a list")
                for index, entry in enumerate(entries):
                    where = f"{where_unit}[{index}]"
                    if not isinstance(entry, dict):
                        raise ValueError(f"{where}: expected an object")
                    value = entry.get("val")
                    if isinstance(value, bool) or not isinstance(value, (int, float)):
                        raise ValueError(f"{where}.val: expected a finite number")
                    try:
                        number = float(value)
                    except OverflowError:
                        raise ValueError(
                            f"{where}.val: expected a finite number"
                        ) from None
                    if not math.isfinite(number):
                        raise ValueError(f"{where}.val: expected a finite number")
                    end = _parse_date(entry.get("end"), f"{where}.end")
                    start = None
                    if entry.get("start") is not None:
                        start = _parse_date(entry["start"], f"{where}.start")
                        if start > end:
                            raise ValueError(f"{where}.start: is after end date")
                    filed = _parse_date(entry.get("filed"), f"{where}.filed")
                    fiscal_year = entry.get("fy")
                    if fiscal_year is not None and (
                        isinstance(fiscal_year, bool)
                        or not isinstance(fiscal_year, int)
                    ):
                        raise ValueError(f"{where}.fy: expected an integer")
                    facts.append(
                        Fact(
                            cik=cik,
                            entity_name=entity_name,
                            taxonomy=taxonomy,
                            concept=concept,
                            unit=unit,
                            value=number,
                            start=start,
                            end=end,
                            fiscal_year=fiscal_year,
                            fiscal_period=_optional_text(entry, "fp", where),
                            form=_require_text(entry.get("form"), f"{where}.form"),
                            filed=filed,
                            accession=_require_text(
                                entry.get("accn"), f"{where}.accn"
                            ),
                            frame=_optional_text(entry, "frame", where),
                        )
                    )
    return sorted(facts, key=_sort_key)


def _check_facts(facts: object) -> list[Fact]:
    if not isinstance(facts, (list, tuple)):
        raise TypeError("facts: expected a list of Fact")
    for index, fact in enumerate(facts):
        if not isinstance(fact, Fact):
            raise TypeError(f"facts[{index}]: expected a Fact")
    return list(facts)


def facts_as_of(facts: list[Fact], as_of: date | str) -> list[Fact]:
    """Return one fact per concept, unit and period as known on ``as_of``.

    Facts filed after ``as_of`` are dropped. Among facts for the same
    taxonomy, concept, unit, start and end, the latest ``(filed, accession)``
    wins, so amendments replace the numbers they restate.
    """
    cutoff = _coerce_date(as_of, "as_of")
    groups: dict[tuple, list[Fact]] = {}
    for fact in _check_facts(facts):
        if fact.filed > cutoff:
            continue
        key = (fact.taxonomy, fact.concept, fact.unit, fact.start, fact.end)
        groups.setdefault(key, []).append(fact)

    selected: list[Fact] = []
    for group in groups.values():
        latest = max((fact.filed, fact.accession) for fact in group)
        winners = [
            fact for fact in group if (fact.filed, fact.accession) == latest
        ]
        if len({fact.value for fact in winners}) > 1:
            first = winners[0]
            raise ValueError(
                f"conflicting values for {first.concept} in {first.accession}"
            )
        selected.append(winners[0])
    return sorted(selected, key=_sort_key)


def find_fact(
    facts: list[Fact],
    concept: str,
    end: date | str,
    *,
    start: date | str | None = _UNSET,
    unit: str = "USD",
    taxonomy: str = "us-gaap",
    as_of: date | str | None = None,
) -> Fact | None:
    """Find one fact by concept, unit and period.

    ``end`` is required. Pass ``start`` to pick a duration period (``None``
    matches instant facts); leave it out to match any start. If ``as_of`` is
    given, facts filed after that date are ignored.
    """
    concept = _require_text(concept, "concept")
    unit = _require_text(unit, "unit")
    taxonomy = _require_text(taxonomy, "taxonomy")
    end_date = _coerce_date(end, "end")
    if start is _UNSET:
        start_date = _UNSET
    elif start is None:
        start_date = None
    else:
        start_date = _coerce_date(start, "start")

    pool = facts_as_of(facts, as_of) if as_of is not None else _check_facts(facts)
    matches = [
        fact
        for fact in pool
        if fact.taxonomy == taxonomy
        and fact.concept == concept
        and fact.unit == unit
        and fact.end == end_date
        and (start_date is _UNSET or fact.start == start_date)
    ]
    if not matches:
        return None
    if len(matches) > 1:
        starts = ", ".join(
            "instant" if fact.start is None else fact.start.isoformat()
            for fact in matches
        )
        raise ValueError(
            f"multiple facts for {concept} ending {end_date.isoformat()}: "
            f"starts {starts}; pass start= to choose one"
        )
    return matches[0]
