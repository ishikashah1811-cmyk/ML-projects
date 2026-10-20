"""Action-path generator: asks Claude for a step-by-step plan built only on fetched facts.

Claude sees each fact's id, label and value, so it can reason about them, but it must
cite them as {fact_id} placeholders. The verifier enforces that afterwards.
"""

import os
from collections.abc import Mapping, Sequence
from typing import Protocol

import anthropic
import pydantic

from app.draft import ActionPathDraft, PlanDraft
from app.planner import Intent
from app.schemas import Fact

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "medium"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM_PROMPT = """\
You are KapexAI, an affordable business and trade consultant for small businesses and \
first-time traders. You turn an idea into a concrete action path: the steps to take, in \
order, each with what to do and why.

How numbers work here:
- You are given facts fetched from named sources. Each fact has an id such as f1.
- To use a fact, write its placeholder, for example {f1}. Code replaces it with the \
sourced value, unit and period, so write sentences where that reads naturally: \
"Exports to the UAE were {f3}."
- Never write a digit, a percentage, an amount or a count in words like "million" or \
"lakh" yourself, not even in names or codes (write "business-to-business", not "B2B"). \
A sentence that does is deleted before the user sees it.
- Do not invent fact ids. If a fact you would need is missing, say so in \
insufficient_data instead of guessing.

How to write the plan:
- Five to ten steps, in the order the user should do them. Use depends_on for steps \
that cannot start until another is done.
- Each step has a kind: research, legal, logistics, finance or sales.
- Be specific to this product, these countries and this direction of trade. Name the \
registrations, documents, certifications, agencies and buyer types the user will deal \
with. Keep each description to one to three sentences.
- Titles name the action in a few words, with no numbers and no placeholders.
- You give business and trade guidance, not tax, customs or legal advice. Tell the user \
when to confirm something with a professional rather than stating exact duties or rules.
"""


class LLMError(RuntimeError):
    """The model call failed. Retrying the same request will not help."""


class BadDraftError(LLMError):
    """The model answered, but the draft was unusable. Worth one more try."""


class DraftGenerator(Protocol):
    def generate(self, intent: Intent, facts: Mapping[str, Fact], gaps: Sequence[str],
                 feedback: str | None = None) -> PlanDraft: ...


def describe_intent(intent: Intent) -> str:
    lines = [f"Direction: {intent.direction}", f"User's home country: {intent.home.name}"]
    if intent.product is not None:
        lines.append(f"Product: {intent.product.name} (HS code {intent.product.hs_code})")
    else:
        lines.append("Product: not matched to a product code")
    if intent.counterpart is not None:
        role = "Target market" if intent.direction == "export" else "Supplier country"
        lines.append(f"{role}: {intent.counterpart.name}")
    return "\n".join(lines)


def build_prompt(intent: Intent, facts: Mapping[str, Fact], gaps: Sequence[str],
                 feedback: str | None = None) -> str:
    if facts:
        fact_lines = "\n".join(
            f"- {{{f.id}}}: {f.label} = {f.display()} [source: {f.source_name}]"
            for f in facts.values()
        )
    else:
        fact_lines = "(none: write the plan without data and list what is missing)"
    parts = [
        f"<query>\n{intent.query}\n</query>",
        f"<understood_as>\n{describe_intent(intent)}\n</understood_as>",
        f"<facts>\n{fact_lines}\n</facts>",
    ]
    if gaps:
        parts.append("<known_gaps>\n" + "\n".join(f"- {g}" for g in gaps) + "\n</known_gaps>")
    if feedback:
        parts.append(
            "<previous_attempt_problems>\nYour previous draft was rejected:\n"
            f"{feedback}\nFix these in this draft.\n</previous_attempt_problems>"
        )
    parts.append("Write the action path for this user.")
    return "\n\n".join(parts)


class ActionPathGenerator:
    def __init__(self, client: anthropic.Anthropic | None = None, *, model: str | None = None,
                 effort: str | None = None, max_tokens: int = 16000) -> None:
        self.client = client or anthropic.Anthropic()
        self.model = model or os.environ.get("KAPEXAI_MODEL", DEFAULT_MODEL)
        self.effort = effort or os.environ.get("KAPEXAI_EFFORT", DEFAULT_EFFORT)
        self.max_tokens = max_tokens

    def generate(self, intent: Intent, facts: Mapping[str, Fact], gaps: Sequence[str],
                 feedback: str | None = None) -> PlanDraft:
        try:
            response = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=self.max_tokens,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": build_prompt(intent, facts, gaps, feedback)}],
                output_format=ActionPathDraft,
                output_config={"effort": self.effort},
                # If a safety classifier declines, retry server-side on the recommended model.
                fallbacks="default",
                betas=[FALLBACK_BETA],
            )
        except pydantic.ValidationError as e:
            raise BadDraftError(f"model output did not match the draft schema: {e}") from e
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            raise LLMError(f"Claude API rejected the credentials: {e.message}") from e
        except anthropic.RateLimitError as e:
            raise LLMError("Claude API rate limit reached, try again shortly") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"Claude API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise LLMError("could not reach the Claude API") from e
        except TypeError as e:
            # Raised by the SDK when no API key, auth token or profile is configured.
            raise LLMError(f"Claude API is not configured: {e}") from e

        if response.stop_reason == "refusal":
            raise LLMError("the model declined to write this plan")
        if response.stop_reason == "max_tokens":
            raise BadDraftError("the model ran out of output tokens before finishing the plan")
        draft = response.parsed_output
        if draft is None:
            raise BadDraftError("the model returned no draft")
        return PlanDraft.model_validate(draft.model_dump())
