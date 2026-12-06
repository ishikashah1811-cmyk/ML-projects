"""What the LLM writes, before the verifier turns it into a `Plan`.

Looser than `Plan` on purpose: ids are free text and fact references are not checked,
so a slip by the model reaches the verifier and costs one sentence, not the whole draft.
The LLM never writes facts; those come from fetchers.
"""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import FrameworkName, StepKind, Verdict

DATA_RULE = (
    "Refer to data ONLY with {fact_id} placeholders such as {f1}. "
    "Never write a digit, a percentage or an amount yourself."
)


def ask_for(*names: str):
    """Lists fields as required in the schema the LLM sees, while code may still leave them out."""
    def extra(schema: dict) -> None:
        schema["required"] = [*schema.get("required", []), *names]
    return extra


class DraftStep(BaseModel):
    model_config = ConfigDict(json_schema_extra=ask_for("first_action", "done_when", "needs"))

    id: str = Field(description="Short id such as s1, s2, s3")
    title: str = Field(description="A few words naming the action. No numbers, no placeholders.")
    kind: StepKind
    description: str = Field(description=f"One or two sentences: what to do and why. {DATA_RULE}")
    depends_on: list[str] = Field(
        default_factory=list, description="Ids of steps that must be done before this one"
    )
    first_action: str = Field(
        default="",
        description=f"One sentence starting with a verb: the first concrete thing to do. {DATA_RULE}",
    )
    done_when: str = Field(
        default="", description=f"One sentence: how the user knows this step is finished. {DATA_RULE}"
    )
    needs: list[str] = Field(
        default_factory=list,
        description="Documents, registrations, agencies or contacts involved, as short names. "
                    "No numbers, no placeholders.",
    )


class DraftClaimGroup(BaseModel):
    heading: str = Field(description="e.g. 'Strengths'. No numbers, no placeholders.")
    claims: list[str] = Field(description=f"One sentence each. {DATA_RULE}")


class DraftFramework(BaseModel):
    framework: FrameworkName
    title: str
    groups: list[DraftClaimGroup]


class DraftAssessment(BaseModel):
    verdict: Verdict = Field(
        description="promising, promising_if, hard, or unclear when the facts are not enough to judge"
    )
    headline: str = Field(description=f"One sentence: the call and the main reason. {DATA_RULE}")
    reasons: list[str] = Field(
        description=f"Two or three reasons for the call, one sentence each. Unless the verdict is "
                    f"unclear, at least one cites a fact. {DATA_RULE}"
    )
    risks: list[str] = Field(
        description=f"The one to three biggest risks for this user, most serious first, one sentence "
                    f"each. {DATA_RULE}"
    )


class ActionPathDraft(BaseModel):
    """Output of the action-path generator."""

    model_config = ConfigDict(json_schema_extra=ask_for("take", "take_why", "summary", "assessment"))

    title: str = Field(description="Short plan title. No numbers, no placeholders.")
    take: str = Field(
        default="",
        description="Your honest view in two or three short sentences, as you would say it before "
                    "any details: can this work for this user, and what is the hard part. Plain "
                    "words. No numbers and no placeholders. Do not open with a bare yes or no: the "
                    "page shows the verdict just above it.",
    )
    take_why: list[str] = Field(
        default_factory=list,
        description="Two or three short reasons for that view, one sentence each. No numbers and "
                    "no placeholders.",
    )
    summary: str = Field(
        default="",
        description=f"The short version in two or three sentences: what the facts say about this "
                    f"market and what to do first. {DATA_RULE}",
    )
    assessment: DraftAssessment | None = Field(
        default=None, description="Your call on the idea, as an adviser would give it"
    )
    steps: list[DraftStep] = Field(description="The action path, in the order to do it")
    insufficient_data: list[str] = Field(
        description=(
            "Things the user needs to know that the facts do not cover, e.g. "
            "'Freight rates to Dubai'. No numbers."
        )
    )


class PlanDraft(ActionPathDraft):
    """Everything the verifier checks. Framework generators will fill `frameworks`."""

    frameworks: list[DraftFramework] = Field(default_factory=list)
