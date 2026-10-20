"""Planner: turns a free-text query into an Intent and the data fetches it needs.

Rule-based for now. Products and countries are matched against `catalog`, so every
code comes from a table. Anything we cannot match is reported as a gap, never guessed.
"""

import re
from dataclasses import dataclass
from typing import Literal

from app.catalog import COUNTRY_BY_KEY, Country, Product, find_countries, find_product

Direction = Literal["export", "import"]

DEFAULT_HOME = COUNTRY_BY_KEY["india"]

_IMPORT_RE = re.compile(
    r"\b(import|imports|imported|importing|importer|source from|sourcing from|buy from|bring in)\b",
    re.IGNORECASE,
)
_FROM_RE = re.compile(r"\bfrom\s+(the\s+)?$", re.IGNORECASE)
_INTO_RE = re.compile(r"\binto\s+(the\s+)?$", re.IGNORECASE)

PRODUCT_GAP = "Trade figures for your product (we could not match it to a product code yet)"


@dataclass(frozen=True)
class Intent:
    query: str
    direction: Direction
    home: Country
    """Where the user's business is. This is the Comtrade reporter."""
    product: Product | None
    counterpart: Country | None
    """Target market for an export, supplier country for an import."""
    home_assumed: bool = False
    """True when the query never names the home country, so the default was used."""


@dataclass(frozen=True)
class TradeQuery:
    """One Comtrade lookup: what `reporter` exports (or imports) of `product`, by partner."""

    reporter: Country
    flow: Direction
    product: Product
    focus_partner: Country | None = None


def parse_query(query: str, default_home: Country = DEFAULT_HOME,
                direction: Direction | None = None) -> Intent:
    """Reads the query. `direction` overrides what the wording suggests."""
    if direction is None:
        direction = "import" if _IMPORT_RE.search(query) else "export"
    mentioned = find_countries(query)

    def preceded_by(pattern: re.Pattern) -> list[Country]:
        return [c for c, m in mentioned if pattern.search(query[: m.start])]

    from_countries = preceded_by(_FROM_RE)
    if direction == "export":
        # "exporting mangoes from Pakistan to the UAE": the "from" country is home.
        stated_home = from_countries[0] if from_countries else None
        candidates = [c for c, _ in mentioned]
    else:
        # "import cashews into the UK from Viet Nam": "into" is home, "from" is the supplier.
        into = preceded_by(_INTO_RE)
        stated_home = into[0] if into else None
        candidates = from_countries + [c for c, _ in mentioned]

    home = stated_home or default_home
    counterpart = next((c for c in candidates if c != home), None)
    # "Indian turmeric" names the home country without "from"; that is not an assumption.
    assumed = stated_home is None and all(c != home for c, _ in mentioned)
    return Intent(query, direction, home, find_product(query), counterpart, assumed)


def trade_queries(intent: Intent) -> list[TradeQuery]:
    if intent.product is None:
        return []
    return [TradeQuery(intent.home, intent.direction, intent.product, intent.counterpart)]


def intent_gaps(intent: Intent) -> list[str]:
    """What we already know we cannot back with data, before fetching anything."""
    return [PRODUCT_GAP] if intent.product is None else []
