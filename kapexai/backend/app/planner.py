"""Planner: turns a reading of the query, plus the user's answers, into an Intent.

Every product and country comes from Comtrade's official lists (app/reference.py). What the
reader wrote is only a lookup key; anything that does not match the lists is dropped and
asked about, never guessed.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.reader import Reading
from app.reference import Country, Product, ReferenceData

Direction = Literal["export", "import"]

OTHER_PRODUCT = "other"
NOT_SURE = "not_sure"

PRODUCT_GAP = "Trade figures for your product (we could not tell which product code it is)"
HOME_GAP = "Trade figures for your country (tell us where your business is based)"


class Answers(BaseModel):
    """The user's answers to intake questions. Each one overrides what the query said."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    direction: Direction | None = None
    product: str | None = Field(default=None,
                                description=f"An HS code from the options, or '{OTHER_PRODUCT}'")
    product_query: str | None = Field(default=None, max_length=200,
                                      description="The product in the user's own words, to search again")
    market: str | None = Field(default=None, description=f"A country key from the options, or '{NOT_SURE}'")
    home: str | None = Field(default=None, description="A country key from the options")


class UnknownAnswer(ValueError):
    """An answer names a code that is not in Comtrade's lists."""


@dataclass(frozen=True)
class Intent:
    query: str
    direction: Direction
    home: Country | None
    """Where the user's business is. This is the Comtrade reporter."""
    home_assumed: bool
    """True when the query did not say, and the configured default home was used."""
    product: Product | None
    counterpart: Country | None
    """Target market for an export, supplier country for an import."""
    product_candidates: tuple[Product, ...] = ()
    """Several products fit about equally well: the user should pick one."""
    product_declined: bool = False
    """The user said their product is none of the options."""


@dataclass(frozen=True)
class TradeQuery:
    """One Comtrade lookup: what `reporter` exports (or imports) of `product`, by partner."""

    reporter: Country
    flow: Direction
    product: Product
    focus_partner: Country | None = None


def _country(ref: ReferenceData, key: str, what: str) -> Country:
    country = ref.country(key)
    if country is None:
        raise UnknownAnswer(f"unknown {what} '{key}'")
    return country


def build_intent(query: str, reading: Reading, ref: ReferenceData, answers: Answers | None = None,
                 default_home: str | None = None) -> Intent:
    answers = answers or Answers()

    direction: Direction = answers.direction or (
        reading.direction if reading.direction != "unknown" else "export")

    if answers.home:
        home, assumed = _country(ref, answers.home, "country"), False
    elif reading.home_country and (home := ref.country(reading.home_country)):
        assumed = False
    elif default_home and (home := ref.country(default_home)):
        assumed = True
    else:
        home, assumed = None, False

    if answers.market == NOT_SURE:
        counterpart = None
    elif answers.market:
        counterpart = _country(ref, answers.market, "country")
    else:
        counterpart = ref.country(reading.counterpart_country) if reading.counterpart_country else None
    if counterpart is not None and counterpart == home:
        counterpart = None

    product, candidates, declined = None, (), False
    if answers.product == OTHER_PRODUCT:
        declined = True
    elif answers.product:
        product = ref.product(answers.product)
        if product is None:
            raise UnknownAnswer(f"unknown product code '{answers.product}'")
    else:
        # The user's own words win, then the reader's. The raw query is never searched: words
        # like "trade" in "start a trade business" would match products by accident.
        for text in (answers.product_query, reading.product):
            if text:
                match = ref.product_index.match(text)
                if match.product or match.candidates:
                    product, candidates = match.product, match.candidates
                    break
        product, candidates = _with_suggestion(product, candidates, reading, ref)

    return Intent(query, direction, home, assumed, product, counterpart, candidates, declined)


def _with_suggestion(product: Product | None, candidates: tuple[Product, ...], reading: Reading,
                     ref: ReferenceData) -> tuple[Product | None, tuple[Product, ...]]:
    """Weighs the reader's suggested HS code against the word search. The suggestion is never
    taken on its own: it is offered first among the choices, and a search result it disagrees
    with is asked about too. When the search had a single unsure answer and the suggestion is
    that same product, the two agree, and it is taken."""
    code = reading.hs_code.strip()
    suggested = ref.product(code) if code else None
    if suggested is None or suggested == product:
        return product, candidates
    if product is None and candidates == (suggested,):
        return suggested, ()
    if product is not None:
        return None, (suggested, product)
    return None, (suggested, *(p for p in candidates if p != suggested))


def trade_queries(intent: Intent) -> list[TradeQuery]:
    if intent.product is None or intent.home is None:
        return []
    return [TradeQuery(intent.home, intent.direction, intent.product, intent.counterpart)]


def intent_gaps(intent: Intent) -> list[str]:
    """What we already know we cannot back with data, before fetching anything."""
    gaps = []
    if intent.product is None:
        gaps.append(PRODUCT_GAP)
    if intent.home is None:
        gaps.append(HOME_GAP)
    return gaps
