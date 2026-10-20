"""KapexAI data contract.

Every number shown to the user is a `Fact` fetched by code, never typed by the LLM.
Generated text refers to facts through `{fact_id}` placeholders; `Plan.render()` swaps
in the real value. `Plan` is the single JSON the backend returns and the frontend renders.
"""

import re
from datetime import datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    computed_field,
    model_validator,
)

PLACEHOLDER_RE = re.compile(r"\{([a-z0-9_]+)\}")

DEFAULT_DISCLAIMER = (
    "This is business and trade guidance, not tax, customs or legal advice. "
    "Confirm exact duties, licences and compliance details with a qualified professional."
)

StepKind = Literal["research", "legal", "logistics", "finance", "sales"]
FrameworkName = Literal[
    "swot", "porter", "pestel", "market_snapshot", "unit_economics"
]


def extract_fact_ids(text: str) -> list[str]:
    """Fact ids referenced in `text`, in order of first appearance, no duplicates."""
    return list(dict.fromkeys(PLACEHOLDER_RE.findall(text)))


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

    def display(self) -> str:
        num = f"{self.value:,.2f}".rstrip("0").rstrip(".")
        return f"{num} {self.unit} ({self.data_period})"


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

    @computed_field
    @property
    def fact_ids(self) -> list[str]:
        return extract_fact_ids(self.description)


class ClaimGroup(BaseModel):
    """A labelled list of claims, e.g. the 'Strengths' box of a SWOT."""

    heading: str = Field(min_length=1)
    claims: list[Claim] = Field(default_factory=list)


class FrameworkSection(BaseModel):
    """A framework output (SWOT, Porter's Five Forces, ...) as groups of claims."""

    framework: FrameworkName
    title: str = Field(min_length=1)
    groups: list[ClaimGroup] = Field(min_length=1)


class Plan(BaseModel):
    """The one JSON the backend returns and the frontend renders."""

    query: str = Field(min_length=1)
    title: str = Field(min_length=1)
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
        refs: list[tuple[str, str]] = []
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
