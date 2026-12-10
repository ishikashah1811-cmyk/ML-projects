"""Questionnaire: what we understood from a query, and what we should ask before planning.

First, where the user sells, when the request does not say. Then, for export and import only,
the product and the market. Those choices come from Comtrade's official lists, so any answer
is a code that data can be fetched for.
"""

from typing import Literal

from pydantic import BaseModel, Field

from app.language import tr
from app.planner import NOT_SURE, OTHER_PRODUCT, Answers, Direction, Intent
from app.reference import Country, ReferenceData

PRODUCT_QUESTION = ("We could not match your product to a trade code. Describe it in a few words, "
                    "for example 'frozen shrimp' or 'cotton T-shirts'.")
CATEGORY_QUESTION = ("That covers many kinds of goods, and each has its own trade code. Which do you "
                     "sell? Describe it in a few words, for example 'silver jewellery' or 'jute bags'.")


class Option(BaseModel):
    value: str
    label: str


class Question(BaseModel):
    id: Literal["direction", "product", "product_query", "market", "home"]
    """Which field of `answers` the answer goes in."""
    kind: Literal["choice", "text"]
    text: str
    required: bool
    options: list[Option] = Field(default_factory=list)
    default: str | None = None


class Choice(BaseModel):
    key: str
    name: str


class Understood(BaseModel):
    direction: Direction
    home: Choice | None
    home_assumed: bool
    product: Choice | None = Field(description="key is the HS code, name its official description")
    counterpart: Choice | None
    product_words: str = Field(default="", description="What the user sells, in plain words")
    city: str | None = None


class Intake(BaseModel):
    query: str
    status: Literal["ready", "needs_input", "out_of_scope"]
    message: str | None = Field(default=None, description="Why the request is out of scope")
    understood: Understood | None
    questions: list[Question]


def _choice(country: Country | None) -> Choice | None:
    return Choice(key=country.key, name=country.name) if country else None


def understood(intent: Intent) -> Understood:
    product = intent.product
    return Understood(
        direction=intent.direction,
        home=_choice(intent.home),
        home_assumed=intent.home_assumed,
        product=Choice(key=product.code, name=product.description) if product else None,
        counterpart=_choice(intent.counterpart),
        product_words=intent.product_words,
        city=intent.city,
    )


def _countries(countries: list[Country], exclude: Country | None = None) -> list[Option]:
    return [Option(value=c.key, label=c.name) for c in countries if c != exclude]


class Countries(BaseModel):
    """Comtrade's official lists, for changing the home country or market after a plan."""

    reporters: list[Option] = Field(description="Countries a business can be based in (home)")
    partners: list[Option] = Field(description="Countries to sell to or buy from (market)")


def countries(ref: ReferenceData) -> Countries:
    return Countries(reporters=_countries(ref.reporters), partners=_countries(ref.partners))


DIRECTIONS: list[Option] = [
    Option(value="local", label="In my city or town"),
    Option(value="national", label="Across India (other cities, or online)"),
    Option(value="export", label="To other countries (export)"),
    Option(value="import", label="I want to buy from other countries (import)"),
]


def questions_for(intent: Intent, ref: ReferenceData, answers: Answers | None = None) -> list[Question]:
    """What to ask. Where the user sells comes first and alone, since the rest depends on it.
    For export and import, the product is required and the market is not. Questions the user
    already answered are not asked again."""
    answers = answers or Answers()
    lang = intent.language
    if not intent.direction_known:
        return [Question(id="direction", kind="choice", required=True,
                         text=tr("Where do you want to sell?", lang),
                         options=[Option(value=o.value, label=tr(o.label, lang)) for o in DIRECTIONS])]
    if not intent.trade:
        return []
    out = []
    if intent.product is None and not intent.product_declined:
        if intent.product_candidates:
            out.append(Question(
                id="product", kind="choice", required=True,
                text=tr("Which of these is your product?", lang),
                options=[Option(value=p.code, label=f"{p.description} (HS {p.code})")
                         for p in intent.product_candidates]
                + [Option(value=OTHER_PRODUCT,
                          label=tr("None of these (we will plan without trade figures)", lang))],
            ))
        else:
            out.append(Question(
                id="product_query", kind="text", required=True,
                text=tr(CATEGORY_QUESTION if intent.product_kind == "category" and not answers.product_query
                        else PRODUCT_QUESTION, lang),
            ))

    if intent.counterpart is None and not answers.market:
        selling = intent.direction == "export"
        out.append(Question(
            id="market", kind="choice", required=False,
            text=tr("Which country do you want to sell to?" if selling
                    else "Which country do you want to buy from?", lang),
            options=[Option(value=NOT_SURE, label=tr("Not sure yet (we will show the biggest buyers)" if selling
                                                     else "Not sure yet (we will show the biggest suppliers)", lang))]
            + _countries(ref.partners, exclude=intent.home),
            default=NOT_SURE,
        ))
    return out
