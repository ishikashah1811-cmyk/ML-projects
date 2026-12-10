"""Planner: turns a reading of the query, plus the user's answers, into an Intent.

KapexAI plans businesses based in India, on one of four paths: selling in their own city
(local), across India (national), abroad (export), or buying from abroad (import). Only the
last two use trade data.

Every product and country comes from Comtrade's official lists (app/reference.py). What the
reader wrote is only a lookup key; anything that does not match the lists is dropped and
asked about, never guessed. When the word search and the reader's suggested code do not agree
on one product, the product finder (app/products.py) has the model choose from real codes, and
the user confirms its choice.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.language import DEFAULT_LANGUAGE, Language
from app.products import ProductFinder
from app.reader import ProductKind, Reading
from app.reference import Country, Product, ReferenceData

Direction = Literal["local", "national", "export", "import"]
# About the user, asked by the website after the idea: so the plan fits a first-timer or an old hand.
Experience = Literal["new", "experienced"]
Stage = Literal["idea", "selling"]
"""Where the user sells: their own city, across India, abroad; or buying from abroad."""
TradeFlow = Literal["export", "import"]
TRADE: frozenset[str] = frozenset({"export", "import"})
DEFAULT_DIRECTION: Direction = "local"
"""When neither the request nor an answer says: the most common small business."""
INDIA = "IND"

OTHER_PRODUCT = "other"
NOT_SURE = "not_sure"

PRODUCT_GAP = "Trade figures for your product (we could not tell which product code it is)"
SERVICE_GAP = "Trade figures for your service (UN Comtrade counts goods, not services)"
HOME_GAP = "Trade figures for India (the official country list could not be loaded)"


class Answers(BaseModel):
    """The user's answers to intake questions. Each one overrides what the query said."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    direction: Direction | None = None
    product: str | None = Field(default=None,
                                description=f"An HS code from the options, or '{OTHER_PRODUCT}'")
    product_query: str | None = Field(default=None, max_length=200,
                                      description="The product in the user's own words, to search again")
    market: str | None = Field(default=None, description=f"A country key from the options, or '{NOT_SURE}'")
    home: str | None = Field(default=None, description=f"Only '{INDIA}': KapexAI plans businesses in India")
    city: str | None = Field(default=None, max_length=80, description="The user's city or town")
    experience: Experience | None = Field(
        default=None, description="'new': their first business of this kind; 'experienced': they have run one")
    stage: Stage | None = Field(
        default=None, description="'idea': an idea so far; 'selling': they already make or sell it")


class UnknownAnswer(ValueError):
    """An answer names a code that is not in Comtrade's lists."""


@dataclass(frozen=True)
class Intent:
    query: str
    direction: Direction
    home: Country | None
    """India, from the official list: the Comtrade reporter. None only if the list lacks it."""
    home_assumed: bool
    """Kept for API clients. Always False: the home is India, not an assumption."""
    product: Product | None
    """The HS product, for export and import only."""
    counterpart: Country | None
    """Target market for an export, supplier country for an import."""
    product_candidates: tuple[Product, ...] = ()
    """Several products fit about equally well: the user should pick one."""
    product_declined: bool = False
    """The user said their product is none of the options, or sells a service: no trade figures."""
    product_kind: ProductKind = "goods"
    """What the reader said they sell. A category is asked about before searching."""
    direction_known: bool = True
    """False when neither the request nor an answer said where the user sells: ask."""
    product_words: str = ""
    language: Language = DEFAULT_LANGUAGE
    """What the user sells, in their (or the reader's) own words."""
    city: str | None = None
    experience: Experience | None = None
    stage: Stage | None = None

    @property
    def trade(self) -> bool:
        """Export or import: the paths that use trade data."""
        return self.direction in TRADE


@dataclass(frozen=True)
class TradeQuery:
    """One Comtrade lookup: what `reporter` exports (or imports) of `product`, by partner."""

    reporter: Country
    flow: TradeFlow
    product: Product
    focus_partner: Country | None = None


def _country(ref: ReferenceData, key: str, what: str) -> Country:
    country = ref.country(key)
    if country is None:
        raise UnknownAnswer(f"unknown {what} '{key}'")
    return country


def build_intent(query: str, reading: Reading, ref: ReferenceData,
                 answers: Answers | None = None, language: Language = DEFAULT_LANGUAGE,
                 finder: ProductFinder | None = None) -> Intent:
    """`finder` is asked about the product unless the word search and the reader's code agree.
    Without one, or when it cannot reach the model, the word search's result stands."""
    answers = answers or Answers()

    known = reading.direction != "unknown"
    direction: Direction = answers.direction or (reading.direction if known else DEFAULT_DIRECTION)
    home = ref.country(INDIA)
    foreign = ref.country(reading.counterpart_country) if reading.counterpart_country else None
    if not known and not answers.direction and foreign not in (None, home):
        known, direction = True, "export"  # a foreign market was named: selling there
    product_words = (answers.product_query or reading.product or "").strip()
    # A city abroad is the market, not where the user is (outside India is declined earlier).
    city_abroad = bool(reading.city_country.strip()) and ref.country(reading.city_country) not in (None, home)
    city = (answers.city or ("" if city_abroad else reading.city) or "").strip() or None
    kind = reading.product_kind

    if answers.home and ref.country(answers.home) != home:
        raise UnknownAnswer(f"home '{answers.home}': KapexAI plans businesses based in India")

    if direction not in TRADE:
        return Intent(query, direction, home, False, None, None,
                      direction_known=known or bool(answers.direction),
                      product_words=product_words, city=city, language=language,
                      experience=answers.experience, stage=answers.stage)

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
    elif kind == "service" and not answers.product_query:
        declined = True  # trade codes are for goods: plan without figures, ask nothing
    elif kind == "category" and not answers.product_query:
        pass  # "handicrafts" matches nothing well: ask which goods first
    else:
        product, candidates = _search(answers, reading, ref, kind)
        agreed = product is not None and kind == "goods" and reading.hs_code.strip() == product.code
        text = answers.product_query or reading.product
        if finder is not None and text and not agreed:
            found = finder.find(text, ref)
            if found is not None:
                product, candidates = found.product, found.candidates

    return Intent(query, direction, home, False, product, counterpart, candidates, declined,
                  product_kind=kind, direction_known=known or bool(answers.direction),
                  product_words=product_words, city=city, language=language,
                  experience=answers.experience, stage=answers.stage)


def _search(answers: Answers, reading: Reading, ref: ReferenceData,
            kind: ProductKind) -> tuple[Product | None, tuple[Product, ...]]:
    """The word search over official descriptions, weighed against the reader's code."""
    product, candidates = None, ()
    # The user's own words win, then the reader's. The raw query is never searched: words
    # like "trade" in "start a trade business" would match products by accident.
    for text in (answers.product_query, reading.product):
        if text:
            match = ref.product_index.match(text)
            if match.product or match.candidates:
                product, candidates = match.product, match.candidates
                break
    if kind == "goods":  # a code for a category or a service would be a guess
        product, candidates = _with_suggestion(product, candidates, reading, ref)
    return product, candidates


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
    if not intent.trade or intent.product is None or intent.home is None:
        return []
    return [TradeQuery(intent.home, intent.direction, intent.product, intent.counterpart)]


def intent_gaps(intent: Intent) -> list[str]:
    """What we already know we cannot back with data, before fetching anything."""
    gaps: list[str] = []
    if not intent.trade:
        return gaps
    if intent.product is None:
        gaps.append(SERVICE_GAP if intent.product_kind == "service" else PRODUCT_GAP)
    if intent.home is None:
        gaps.append(HOME_GAP)
    return gaps
