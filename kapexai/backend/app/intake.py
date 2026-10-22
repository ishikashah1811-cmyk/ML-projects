"""Questionnaire: what we understood from a query, and what we should ask before planning.

Every choice comes from Comtrade's official lists, so any answer is a code that data can be
fetched for.
"""

from typing import Literal

from pydantic import BaseModel, Field

from app.planner import NOT_SURE, OTHER_PRODUCT, Answers, Direction, Intent
from app.reference import Country, ReferenceData


class Option(BaseModel):
    value: str
    label: str


class Question(BaseModel):
    id: Literal["product", "product_query", "market", "home"]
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
    )


def _countries(countries: list[Country], exclude: Country | None = None) -> list[Option]:
    return [Option(value=c.key, label=c.name) for c in countries if c != exclude]


class Countries(BaseModel):
    """Comtrade's official lists, for changing the home country or market after a plan."""

    reporters: list[Option] = Field(description="Countries a business can be based in (home)")
    partners: list[Option] = Field(description="Countries to sell to or buy from (market)")


def countries(ref: ReferenceData) -> Countries:
    return Countries(reporters=_countries(ref.reporters), partners=_countries(ref.partners))


def questions_for(intent: Intent, ref: ReferenceData, answers: Answers | None = None) -> list[Question]:
    """What to ask. Product and home country are required when missing; the market is not.
    Questions the user already answered are not asked again."""
    answers = answers or Answers()
    out = []
    if intent.product is None and not intent.product_declined:
        if intent.product_candidates:
            out.append(Question(
                id="product", kind="choice", required=True,
                text="Which of these is your product?",
                options=[Option(value=p.code, label=f"{p.description} (HS {p.code})")
                         for p in intent.product_candidates]
                + [Option(value=OTHER_PRODUCT, label="None of these (we will plan without trade figures)")],
            ))
        else:
            out.append(Question(
                id="product_query", kind="text", required=True,
                text="We could not match your product to a trade code. Describe it in a few words, "
                     "for example 'frozen shrimp' or 'cotton T-shirts'.",
            ))

    if (intent.home is None or intent.home_assumed) and not answers.home:
        out.append(Question(
            id="home", kind="choice", required=intent.home is None,
            text="Where is your business based?",
            options=_countries(ref.reporters),
            default=intent.home.key if intent.home else None,
        ))

    if intent.counterpart is None and not answers.market:
        selling = intent.direction == "export"
        out.append(Question(
            id="market", kind="choice", required=False,
            text="Which country do you want to sell to?" if selling
            else "Which country do you want to buy from?",
            options=[Option(value=NOT_SURE, label="Not sure yet (we will show the biggest "
                                                  + ("buyers)" if selling else "suppliers)"))]
            + _countries(ref.partners, exclude=intent.home),
            default=NOT_SURE,
        ))
    return out
