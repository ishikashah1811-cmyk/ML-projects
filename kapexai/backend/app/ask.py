"""Follow-up questions about a plan: POST /ask.

The LLM answers from the plan and its facts, writing {fact_id} placeholders for data. The
answer goes through the verifier's sentence check, so the same rule holds as in the plan:
no number reaches the user unless it comes from a fetched fact. If the check deletes part
of the answer, the LLM is asked once more, with the reasons.
"""

import logging
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.advice import Context, prompt_rules
from app.draft import DATA_RULE
from app.generator import describe_changes
from app.language import WRITE_IN, Language, tr
from app.llm import LLM, BadOutputError, LLMError, RefusalError, settings_from_env
from app.reader import DECLINED_REASON
from app.schemas import VERDICT_LABELS, Plan
from app.verifier import (
    FEEDBACK_LIMIT,
    SENTENCE_END_RE,
    VerificationReport,
    keep_sentences,
)

log = logging.getLogger(__name__)

NO_ANSWER = (
    "I can't answer that from the sourced figures in this plan. Try asking it another way, "
    "or check the list of what we could not verify."
)
OFF_TOPIC = "I can only answer questions about this plan and your business or trade."
# When the check leaves only "confirm it with ...", the user is told why the answer is short.
THIN_ANSWER = "I can't answer that reliably from what this plan has checked, so I left out what I could not check."
POINTER_RE = re.compile(
    r"^\W*(?:please\s+|you\s+should\s+|it\s+is\s+(?:wise|best|advisable)\s+to\s+)?"
    r"(?:confirm|check|verify|ask|contact|consult|see|look\s+up|refer\s+to)\b",
    re.IGNORECASE,
)


def only_pointers(answer: str) -> bool:
    """True when every sentence only sends the user elsewhere."""
    sentences = [s for s in SENTENCE_END_RE.split(answer.strip()) if s]
    return bool(sentences) and all(POINTER_RE.match(s) for s in sentences)

SYSTEM_PROMPT = """\
You are KapexAI, a trade adviser for small businesses and first-time traders. You made the \
user's plan, and now they ask a follow-up question about it. Answer like an adviser who has \
done this before: plain words, "you", one to five short sentences, no filler. Be specific to \
their plan: name the step, the document or the agency.

How numbers work here:
- Facts are listed with ids such as f1. To use one, write its placeholder, for example {f1}; \
code puts in the sourced value. Say what the number measures, as its label does: which \
product, which countries, which year. Do not stretch a figure beyond its label: one product's \
exports are not a whole sector's, and exports to all countries do not show how one market is doing.
- <changes> lists the only trends in the data, each with the series it is about. For any \
other trend, such as whether one market is growing when only the total has two years, say \
that the sourced data does not show it.
- Never write a digit, a percentage, an amount or a count in words like "million" or "lakh" \
yourself, not even in names, codes or step numbers (name a step by its title; B2B, B2C and \
D2C are fine), and never spell a code out digit by digit. The one number you may type is \
the HS code in the facts' labels. A sentence that does is deleted before the user sees it.
- If the question needs a number you do not have, such as a price, a duty rate, a freight \
cost, a fee, a processing time or a deadline, say it is not in the sourced data and where \
the user can check it, such as the agency's official website. Do not guess it, not even in \
words: "a few weeks", "free" and "duty-free" are deleted like digits.
- Each figure is what India reported: India's exports to a country are not that country's \
imports. Write "India's exports to the UAE were {f5}", never "the UAE imported {f5}". Do \
not tie a figure to a time relative to today, such as "last year": it shows its own year.

Scope: answer questions about this plan, this business or this trade. For anything else, or \
anything illegal, set in_scope to false and write one friendly sentence in answer saying what \
you can help with.

You give business and trade guidance, not tax, customs or legal advice. Call something \
required only when you are sure this business needs it by law; when it depends, or is \
optional, say so. Say when to confirm something with a professional."""

LOST_FEEDBACK = (
    "The number check deleted these sentences from your answer:\n{lost}\n"
    "Answer again and keep what was right: data only as {{fact_id}} placeholders, no digits "
    "in names or codes, no fees, times or duties even in words (say where to check them), and "
    "each figure told as its label says."
)


class Turn(BaseModel):
    """An earlier question and answer in the same conversation."""

    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(max_length=4000)


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    plan: Plan
    question: str = Field(min_length=3, max_length=500)
    history: list[Turn] = Field(default_factory=list, max_length=6)
    language: Language | None = Field(default=None, description="Answer in this language; "
                                      "by default, the plan's")


class Reply(BaseModel):
    status: Literal["answered", "out_of_scope", "no_answer"]
    answer: str = Field(description="May hold {fact_id} placeholders for facts in the plan")


class AnswerDraft(BaseModel):
    """What the LLM writes."""

    in_scope: bool = Field(description="False when the question is not about this plan, business or trade")
    answer: str = Field(description=f"One to five sentences. {DATA_RULE}")


PATHS = {"local": "a business in the user's own city or town in India",
         "national": "a business selling across India", "export": "exporting from India",
         "import": "importing into India"}


def describe_plan(plan: Plan) -> str:
    lines = [f"Title: {plan.title}", f"Path: {PATHS[plan.direction]}"]
    if plan.take:
        lines.append(f"Our take: {plan.take}")
        lines += [f"   Why: {r}" for r in plan.take_why]
    if plan.summary:
        lines.append(f"Summary: {plan.summary}")
    if a := plan.assessment:
        lines.append(f"Assessment: {VERDICT_LABELS[a.verdict]}. {a.headline}".rstrip())
        lines += [f"   Reason: {r}" for r in a.reasons] + [f"   Risk: {r}" for r in a.risks]
    lines.append("Steps:")
    for n, s in enumerate(plan.steps, 1):
        lines.append(f"{n}. {s.title} ({s.kind}): {s.description}")
        if s.first_action:
            lines.append(f"   First: {s.first_action}")
        if s.done_when:
            lines.append(f"   Done when: {s.done_when}")
        if s.needs:
            lines.append(f"   Needs: {'; '.join(s.needs)}")
    if plan.insufficient_data:
        lines.append("Not covered by the data: " + "; ".join(plan.insufficient_data))
    return "\n".join(lines)


def build_prompt(plan: Plan, question: str, history: list[Turn], feedback: str | None = None,
                 language: Language | None = None) -> str:
    facts = "\n".join(f"- {{{f.id}}}: {f.label} = {f.display()} [source: {f.source_name}]"
                      for f in plan.facts.values()) or "(none)"
    moves = describe_changes(plan.facts) or "(none: no figure has more than one period)"
    parts = [f"<query>\n{plan.query}\n</query>", f"<plan>\n{describe_plan(plan)}\n</plan>",
             f"<facts>\n{facts}\n</facts>", f"<changes>\n{moves}\n</changes>"]
    if history:
        turns = "\n".join(f"Q: {t.question}\nA: {t.answer}" for t in history)
        parts.append(f"<conversation>\n{turns}\n</conversation>")
    parts.append(f"<question>\n{question}\n</question>")
    parts.append(f"<mistakes_to_avoid>\n{prompt_rules(plan.direction)}\n</mistakes_to_avoid>")
    if feedback:
        parts.append(f"<previous_attempt_problems>\n{feedback}\n</previous_attempt_problems>")
    parts.append(WRITE_IN[language or plan.language])
    return "\n\n".join(parts)


class FollowUp:
    def __init__(self, llm: LLM, *, model: str, effort: str = "low", max_tokens: int = 4096,
                 max_attempts: int = 2) -> None:
        self.llm = llm
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self.max_attempts = max_attempts

    def ask(self, plan: Plan, question: str, history: list[Turn] | None = None,
            language: Language | None = None) -> Reply:
        """Raises LLMError if the LLM cannot be reached. Answers in `language`, else the plan's."""
        history = history or []
        lang = language or plan.language
        best, feedback = "", None
        for _ in range(self.max_attempts):
            try:
                draft = self.llm.parse(model=self.model, effort=self.effort, max_tokens=self.max_tokens,
                                       system=SYSTEM_PROMPT,
                                       prompt=build_prompt(plan, question, history, feedback, lang),
                                       output_format=AnswerDraft)
            except RefusalError:
                return Reply(status="out_of_scope", answer=tr(DECLINED_REASON, lang))
            except BadOutputError as e:
                feedback = str(e)
                continue
            except LLMError as e:
                if not best:
                    raise
                # Asking again failed (often a rate limit): the checked first answer stands.
                log.warning("asking again failed, so the checked answer is kept: %s", e)
                break
            context = Context(direction=plan.direction)
            if not draft.in_scope:
                kept = keep_sentences(draft.answer, plan.facts, "answer", VerificationReport(), context=context)
                return Reply(status="out_of_scope", answer=kept or tr(OFF_TOPIC, lang))
            report = VerificationReport()
            answer = keep_sentences(draft.answer, plan.facts, "answer", report, context=context)
            if answer and not report.lost:
                return Reply(status="answered", answer=answer)
            if len(answer) > len(best):
                best = answer
            log.info("the number check dropped part of an answer:\n%s", report.summary(report.lost))
            feedback = LOST_FEEDBACK.format(lost=report.summary(report.lost, FEEDBACK_LIMIT))
        if not best:
            return Reply(status="no_answer", answer=tr(NO_ANSWER, lang))
        if only_pointers(best):
            return Reply(status="answered", answer=f"{tr(THIN_ANSWER, lang)} {best}")
        return Reply(status="answered", answer=best)


def default_follow_up() -> FollowUp:
    """The plan generator's LLM and model, from the environment (see backend/.env.example)."""
    s = settings_from_env()
    return FollowUp(s.llm, model=s.plan_model, effort=s.reader_effort, max_tokens=s.plan_max_tokens)
