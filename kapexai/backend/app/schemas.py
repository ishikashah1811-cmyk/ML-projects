"""KapexAI data contract.

Every number shown to the user is a `Fact` fetched by code, never typed by the LLM.
Generated text refers to facts through `{fact_id}` placeholders; `Plan.render()` swaps
in the real value. `Plan` is the single JSON the backend returns and the frontend renders.
"""

import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Context, Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    computed_field,
    model_validator,
)

from app.language import Language

PLACEHOLDER_RE = re.compile(r"\{([a-z0-9_]+)\}")

DEFAULT_DISCLAIMER = (
    "This is business and trade guidance, not tax, customs or legal advice. "
    "Confirm exact duties, licences and compliance details with a qualified professional."
)
# For a business that sells in India only: no customs or duties to speak of.
HOME_DISCLAIMER = (
    "This is business guidance, not tax or legal advice. "
    "Confirm registrations, licences and tax details with a qualified professional, such as a chartered accountant."
)

StepKind = Literal["research", "production", "legal", "logistics", "finance", "sales"]
PlanPath = Literal["local", "national", "export", "import"]
"""Where the user sells; the same values as planner.Direction."""
Verdict = Literal["promising", "promising_if", "hard", "unclear"]
"""The adviser's call: promising, promising if a condition is met, hard, or not enough data to judge."""
VERDICT_LABELS: dict[str, str] = {  # frontend/lib/plan.ts shows the same words
    "promising": "Promising",
    "promising_if": "Promising, with conditions",
    "hard": "Hard",
    "unclear": "Not enough data to judge",
}
FrameworkName = Literal[
    "swot", "porter", "pestel", "market_snapshot", "unit_economics"
]


def extract_fact_ids(text: str) -> list[str]:
    """Fact ids referenced in `text`, in order of first appearance, no duplicates."""
    return list(dict.fromkeys(PLACEHOLDER_RE.findall(text)))


# Values from a million up read as "27 million"; below that, and from a quadrillion up, every
# digit is shown. frontend/lib/plan.ts formats the same way with Intl.NumberFormat, which
# rounds the shortest decimal form of a value half away from zero; so does _rounded().
SHORT_WORDS = {6: "million", 9: "billion", 12: "trillion"}
_WIDE = Context(prec=60)


def _rounded(value: Decimal, places: int, *, grouping: bool) -> str:
    q = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP, context=_WIDE)
    text = f"{q:,}" if grouping else f"{q}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def short_number(value: float) -> str:
    """27006969.36 -> "27 million"; 159477262.93 -> "159.5 million"; 1234.5 -> "1,234.5"."""
    d = Decimal(repr(value))
    exp = next((e for e in sorted(SHORT_WORDS, reverse=True) if abs(d) >= Decimal(10) ** e), None)
    if exp is None or abs(d) >= Decimal(10) ** 15:
        return exact_number(value)
    scaled = _rounded(d.scaleb(-exp), 1, grouping=False)
    if abs(Decimal(scaled)) >= 1000 and exp + 3 in SHORT_WORDS:  # 999.96 million is 1 billion
        exp += 3
        scaled = _rounded(d.scaleb(-exp), 1, grouping=False)
    return f"{scaled} {SHORT_WORDS[exp]}"


def exact_number(value: float) -> str:
    """Up to two decimals, grouped: 27006969.36 -> "27,006,969.36"."""
    return _rounded(Decimal(repr(value)), 2, grouping=True)


class Fact(BaseModel):
    """One sourced data point. Only fetcher code creates these."""

    model_config = ConfigDict(str_strip_whitespace=True)

    id: str = Field(
        pattern=r"^[a-z0-9_]+$",
        description="Short id, lowercase letters, digits and underscores, e.g. f12",
    )
    label: str = Field(min_length=1, description="What this number is")
    value: float = Field(allow_inf_nan=False, description="Numeric value exactly as in the source")
    unit: str = Field(min_length=1, description="e.g. 'USD million', '%', 'tonnes'")
    source_name: str = Field(min_length=1)
    url: HttpUrl
    data_period: str = Field(min_length=1, description="Period the data covers, e.g. '2024'")
    retrieved_at: datetime
    quote: str | None = Field(
        default=None,
        description="Snippet of source text containing the value, used for verification",
    )
    tags: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "What the value describes, in a form code can use (for charts), set by the fetcher: "
            "e.g. measure 'trade_value', partner 'United Arab Emirates', focus 'yes'"
        ),
    )

    def display(self) -> str:
        """For reading: "27 million USD (2025)"."""
        return f"{short_number(self.value)} {self.unit} ({self.data_period})"

    def exact(self) -> str:
        """Every digit, for source lists: "27,006,969.36 USD (2025)"."""
        return f"{exact_number(self.value)} {self.unit} ({self.data_period})"


class Claim(BaseModel):
    """One sentence of generated text. Data appears only as {fact_id} placeholders."""

    text: str = Field(
        min_length=1,
        description=(
            "A sentence. Refer to data ONLY with {fact_id} placeholders. "
            "Never type a figure from the data yourself."
        ),
    )

    @computed_field
    @property
    def fact_ids(self) -> list[str]:
        return extract_fact_ids(self.text)


class Step(BaseModel):
    """One node in the action path."""

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    title: str = Field(min_length=1)
    kind: StepKind
    description: str = Field(
        min_length=1,
        description="What to do and why. Data only via {fact_id} placeholders.",
    )
    depends_on: list[str] = Field(
        default_factory=list, description="Ids of steps that must happen first"
    )
    first_action: str = Field(
        default="", description="The first concrete thing to do. Data only via placeholders."
    )
    done_when: str = Field(
        default="", description="How the user knows the step is finished. Data only via placeholders."
    )
    needs: list[str] = Field(
        default_factory=list,
        description="Documents, registrations, agencies or contacts involved, as short names",
    )

    @computed_field
    @property
    def fact_ids(self) -> list[str]:
        return extract_fact_ids(" ".join([self.description, self.first_action, self.done_when]))


class ClaimGroup(BaseModel):
    """A labelled list of claims, e.g. the 'Strengths' box of a SWOT."""

    heading: str = Field(min_length=1)
    claims: list[Claim] = Field(default_factory=list)


class FrameworkSection(BaseModel):
    """A framework output (SWOT, Porter's Five Forces, ...) as groups of claims."""

    framework: FrameworkName
    title: str = Field(min_length=1)
    groups: list[ClaimGroup] = Field(min_length=1)


class Assessment(BaseModel):
    """The adviser's call on the idea, shown before the details. A call other than 'unclear'
    rests on at least one fact cited in the headline or a reason (the verifier checks)."""

    verdict: Verdict
    headline: str = Field(default="", description="The call and the main reason, in one sentence.")
    reasons: list[str] = Field(default_factory=list, description="Why, one or two sentences each.")
    risks: list[str] = Field(default_factory=list, description="The biggest risks, most serious first.")

    @computed_field
    @property
    def fact_ids(self) -> list[str]:
        return extract_fact_ids(" ".join([self.headline, *self.reasons, *self.risks]))


class Plan(BaseModel):
    """The one JSON the backend returns and the frontend renders."""

    query: str = Field(min_length=1)
    language: Language = Field(default="en", description="The language the plan is written in")
    direction: PlanPath = Field(default="export", description="Where the user sells")
    title: str = Field(min_length=1)
    take: str = Field(
        default="", description="The adviser's view in plain words, with no numbers: shown before the details."
    )
    take_why: list[str] = Field(default_factory=list, description="Reasons for the take, with no numbers.")
    summary: str = Field(
        default="", description="The short version, in a few sentences. Data only via placeholders."
    )
    assessment: Assessment | None = Field(
        default=None, description="The adviser's call on the idea; none if no usable one was written"
    )
    steps: list[Step] = Field(min_length=1)
    frameworks: list[FrameworkSection] = Field(default_factory=list)
    facts: dict[str, Fact] = Field(default_factory=dict)
    insufficient_data: list[str] = Field(
        default_factory=list,
        description="Things we could not find reliable data for, shown honestly to the user",
    )
    disclaimers: list[str] = Field(default_factory=lambda: [DEFAULT_DISCLAIMER])

    @model_validator(mode="after")
    def _check_facts_keyed_by_id(self):
        for key, fact in self.facts.items():
            if key != fact.id:
                raise ValueError(f"facts key '{key}' does not match fact.id '{fact.id}'")
        return self

    @model_validator(mode="after")
    def _check_steps(self):
        ids = [s.id for s in self.steps]
        if len(ids) != len(set(ids)):
            dupes = sorted({i for i in ids if ids.count(i) > 1})
            raise ValueError(f"duplicate step ids: {dupes}")

        known = set(ids)
        for step in self.steps:
            for dep in step.depends_on:
                if dep not in known:
                    raise ValueError(f"step '{step.id}' depends on unknown step '{dep}'")
                if dep == step.id:
                    raise ValueError(f"step '{step.id}' depends on itself")

        # Kahn's algorithm: if we cannot remove every step, there is a cycle.
        remaining = {s.id: set(s.depends_on) for s in self.steps}
        while remaining:
            ready = [sid for sid, deps in remaining.items() if not deps]
            if not ready:
                raise ValueError(f"circular dependency among steps: {sorted(remaining)}")
            for sid in ready:
                del remaining[sid]
            for deps in remaining.values():
                deps.difference_update(ready)
        return self

    @model_validator(mode="after")
    def _check_fact_references(self):
        """Every {placeholder} must point to a fact that exists. First piece of the verifier."""
        refs: list[tuple[str, str]] = [("summary", fid) for fid in extract_fact_ids(self.summary)]
        if self.assessment is not None:
            refs += [("assessment", fid) for fid in self.assessment.fact_ids]
        for step in self.steps:
            refs += [(f"step '{step.id}'", fid) for fid in step.fact_ids]
        for fw in self.frameworks:
            for group in fw.groups:
                for claim in group.claims:
                    refs += [(f"{fw.framework} / {group.heading}", fid) for fid in claim.fact_ids]
        for where, fid in refs:
            if fid not in self.facts:
                raise ValueError(f"unknown fact id '{fid}' referenced in {where}")
        return self

    def render(self, text: str) -> str:
        """Replace {fact_id} placeholders with the real sourced value."""

        def swap(match: re.Match) -> str:
            return self.facts[match.group(1)].display()

        return PLACEHOLDER_RE.sub(swap, text)
