"""Questionnaire: what we understood from a query, and what we should ask before planning.

Questions offer choices from the catalog, so an answer is always a code we can fetch data
for. Answers override what the planner read from the query.
"""

from dataclasses import replace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.catalog import COUNTRIES, COUNTRY_BY_KEY, PRODUCT_BY_KEY, PRODUCTS, Country
from app.planner import Direction, Intent, parse_query

OTHER_PRODUCT = "other"
NOT_SURE = "not_sure"


class Answers(BaseModel):
    """The user's answers to intake questions. Each one overrides the query."""

    model_config = ConfigDict(extra="forbid")

    direction: Direction | None = None
    product: str | None = Field(default=None, description=f"A product key, or '{OTHER_PRODUCT}'")
    market: str | None = Field(default=None, description=f"A country key, or '{NOT_SURE}'")
    home: str | None = Field(default=None, description="A country key")

    @field_validator("product")
    @classmethod
    def _known_product(cls, value: str | None) -> str | None:
        if value is not None and value != OTHER_PRODUCT and value not in PRODUCT_BY_KEY:
            raise ValueError(f"unknown product '{value}'")
        return value

    @field_validator("market")
    @classmethod
    def _known_market(cls, value: str | None) -> str | None:
        if value is not None and value != NOT_SURE and value not in COUNTRY_BY_KEY:
            raise ValueError(f"unknown country '{value}'")
        return value

    @field_validator("home")
    @classmethod
    def _known_home(cls, value: str | None) -> str | None:
        if value is not None and value not in COUNTRY_BY_KEY:
            raise ValueError(f"unknown country '{value}'")
        return value


class Option(BaseModel):
    value: str
    label: str


class Question(BaseModel):
    id: Literal["product", "market", "home"]
    text: str
    required: bool
    options: list[Option]
    default: str | None = None


class Choice(BaseModel):
    key: str
    name: str
    code: str | None = Field(default=None, description="HS code, for products")


class Understood(BaseModel):
    direction: Direction
    home: Choice
    home_assumed: bool
    product: Choice | None
    counterpart: Choice | None


class Intake(BaseModel):
    query: str
    status: Literal["ready", "needs_input", "out_of_scope"]
    message: str | None = Field(default=None, description="Why the request is out of scope")
    understood: Understood
    questions: list[Question]


def resolve(query: str, answers: Answers | None = None) -> Intent:
    """The query as the planner reads it, with the user's answers applied on top."""
    answers = answers or Answers()
    intent = parse_query(query, direction=answers.direction)
    if answers.home is not None:
        intent = replace(intent, home=COUNTRY_BY_KEY[answers.home], home_assumed=False)
    if answers.product is not None:
        intent = replace(intent, product=PRODUCT_BY_KEY.get(answers.product))
    if answers.market is not None:
        intent = replace(intent, counterpart=COUNTRY_BY_KEY.get(answers.market))
    if intent.counterpart == intent.home:
        intent = replace(intent, counterpart=None)
    return intent


def _choice(country: Country) -> Choice:
    return Choice(key=country.key, name=country.name)


def understood(intent: Intent) -> Understood:
    product = intent.product
    return Understood(
        direction=intent.direction,
        home=_choice(intent.home),
        home_assumed=intent.home_assumed,
        product=Choice(key=product.key, name=product.name, code=product.hs_code) if product else None,
        counterpart=_choice(intent.counterpart) if intent.counterpart else None,
    )


def _countries(exclude: Country | None = None) -> list[Option]:
    return [Option(value=c.key, label=c.name)
            for c in sorted(COUNTRIES, key=lambda c: c.name) if c != exclude]


def questions_for(intent: Intent, answers: Answers | None = None) -> list[Question]:
    """What to ask, given the query and the answers so far. Only the product is required."""
    answers = answers or Answers()
    out = []
    if intent.product is None and answers.product is None:
        out.append(Question(
            id="product",
            text="Which product is this about?",
            required=True,
            options=[Option(value=p.key, label=p.name[0].upper() + p.name[1:]) for p in PRODUCTS]
            + [Option(value=OTHER_PRODUCT, label="Something else (we will plan without trade figures)")],
        ))
    if intent.counterpart is None and answers.market is None:
        selling = intent.direction == "export"
        out.append(Question(
            id="market",
            text="Which country do you want to sell to?" if selling
            else "Which country do you want to buy from?",
            required=False,
            options=[Option(value=NOT_SURE, label="Not sure yet (we will show the biggest "
                                                  + ("buyers)" if selling else "suppliers)"))]
            + _countries(exclude=intent.home),
            default=NOT_SURE,
        ))
    if intent.home_assumed and answers.home is None:
        out.append(Question(
            id="home",
            text="Where is your business based?",
            required=False,
            options=_countries(),
            default=intent.home.key,
        ))
    return out
