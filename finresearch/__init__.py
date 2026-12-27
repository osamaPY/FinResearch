"""Point-in-time XBRL company facts from SEC filings."""

from .xbrl import Fact, facts_as_of, find_fact, load_companyfacts

__all__ = ["Fact", "facts_as_of", "find_fact", "load_companyfacts"]
