"""Point-in-time XBRL facts, filing text sections, citations and claim checks."""

from .citations import QuoteLocation, find_quote
from .claims import Claim, ClaimCheck, verify_claim
from .extraction import extract_claims
from .filings import Section, html_to_text, split_sections
from .xbrl import Fact, facts_as_of, find_fact, load_companyfacts

__version__ = "0.5.2"

__all__ = [
    "Claim",
    "ClaimCheck",
    "Fact",
    "QuoteLocation",
    "Section",
    "__version__",
    "extract_claims",
    "facts_as_of",
    "find_fact",
    "find_quote",
    "html_to_text",
    "load_companyfacts",
    "split_sections",
    "verify_claim",
]
