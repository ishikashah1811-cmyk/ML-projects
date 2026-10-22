"""End to end: query -> reader -> planner -> fetchers -> generator -> verifier -> Plan."""

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from app.fetchers import ComtradeFetcher
from app.fetchers.base import FactBook, FetchError, TradeFetcher
from app.generator import ActionPathGenerator, DraftGenerator
from app.intake import Countries, Intake, countries, questions_for, understood
from app.llm import BadOutputError, LLMError, RefusalError, settings_from_env
from app.planner import Answers, Intent, build_intent, intent_gaps, trade_queries
from app.reader import DECLINED_REASON, LLMReader, Reader, Reading, RuleReader
from app.reference import ReferenceData, ReferenceStore
from app.schemas import Fact, Plan
from app.verifier import VerificationError, VerificationReport, verify

log = logging.getLogger(__name__)

FETCH_FAILED_GAP = "Live trade figures from UN Comtrade (the request failed; try again later)"
LOST_FEEDBACK = (
    "The number check deleted these parts of your draft, so the user would not see them:\n"
    "{lost}\n"
    "Write the whole plan again and keep that content. Refer to data only with a {{fact_id}} "
    "placeholder, and write names, standards and codes without digits (\"the ISO food safety "
    "standard\", not its number)."
)


def scope_note(intent: Intent, facts: Mapping[str, Fact]) -> str | None:
    """Trade figures are for a whole HS code, which can be broader than what the user sells."""
    if intent.product is None or not facts:
        return None
    p = intent.product
    return (f"The trade figures are for HS code {p.code}, \"{p.description}\". "
            "That can be broader than your product.")


class PlanningFailed(RuntimeError):
    """No verified plan could be produced."""


class OutOfScope(Exception):
    """KapexAI should not plan this request. `reason` is written for the user."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ReferenceSource(Protocol):
    def get(self) -> ReferenceData: ...


@dataclass
class Evidence:
    """Everything the generator gets to work with: what we understood, facts and gaps."""

    intent: Intent
    facts: dict[str, Fact]
    gaps: list[str]


def gather_facts(intent: Intent, fetcher: TradeFetcher) -> Evidence:
    """Fetchers only. Needs no LLM."""
    book = FactBook()
    gaps = intent_gaps(intent)
    for trade_query in trade_queries(intent):
        try:
            gaps += fetcher.fetch(trade_query, book)
        except FetchError as e:
            log.warning("fetch failed: %s", e)
            gaps.append(FETCH_FAILED_GAP)
    return Evidence(intent, book.facts, gaps)


@dataclass
class PlanResult:
    plan: Plan
    report: VerificationReport
    intent: Intent


class PlanPipeline:
    def __init__(self, fetcher: TradeFetcher, generator: DraftGenerator, *, reader: Reader | None,
                 reference: ReferenceSource, default_home: str | None = None, max_attempts: int = 2):
        """`reader=None` reads queries with simple rules and no LLM (no scope check)."""
        self.fetcher = fetcher
        self.generator = generator
        self.reader = reader
        self.reference = reference
        self.default_home = default_home
        self.max_attempts = max_attempts

    def read(self, query: str) -> Reading:
        reader = self.reader or RuleReader(self.reference.get())
        return reader.read(query)

    def understand(self, query: str, answers: Answers | None = None) -> Intent:
        """Raises OutOfScope, or UnknownAnswer if an answer is not in Comtrade's lists."""
        reading = self.read(query)
        if not reading.in_scope:
            raise OutOfScope(reading.reason)
        return build_intent(query, reading, self.reference.get(), answers, self.default_home)

    def intake(self, query: str, answers: Answers | None = None) -> Intake:
        """What we understood and what to ask. Fetches no trade data and writes no plan."""
        try:
            intent = self.understand(query, answers)
        except OutOfScope as e:
            return Intake(query=query, status="out_of_scope", message=e.reason, understood=None,
                          questions=[])
        questions = questions_for(intent, self.reference.get(), answers)
        status = "needs_input" if any(q.required for q in questions) else "ready"
        return Intake(query=query, status=status, understood=understood(intent), questions=questions)

    def countries(self) -> Countries:
        return countries(self.reference.get())

    def facts(self, query: str, answers: Answers | None = None) -> Evidence:
        return gather_facts(self.understand(query, answers), self.fetcher)

    def run(self, query: str, answers: Answers | None = None) -> PlanResult:
        """Asks again, with the reasons, when a draft is unusable or the verifier had to drop
        content; keeps the plan that lost the least."""
        evidence = self.facts(query, answers)
        intent, facts, gaps = evidence.intent, evidence.facts, evidence.gaps

        best: PlanResult | None = None
        feedback = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                draft = self.generator.generate(intent, facts, gaps, feedback)
                plan, report = verify(draft, facts, query=query, gaps=gaps)
            except RefusalError as e:
                if best is not None:
                    break
                raise OutOfScope(DECLINED_REASON) from e
            except BadOutputError as e:
                feedback = str(e)
            except VerificationError as e:
                feedback = f"{e}. Problems found:\n{e.report.summary()}"
            except LLMError as e:
                if best is None:
                    raise
                log.warning("asking again failed, so the first plan is kept: %s", e)
                break
            else:
                if not report.clean:
                    log.info("verifier changed the draft:\n%s", report.summary())
                if best is None or len(report.lost) <= len(best.report.lost):
                    best = PlanResult(plan, report, intent)
                if not report.lost:
                    break
                feedback = LOST_FEEDBACK.format(lost=report.summary(report.lost))
                if attempt < self.max_attempts:
                    log.info("the verifier dropped %d parts; asking the model again", len(report.lost))
                continue
            log.warning("attempt %d/%d failed: %s", attempt, self.max_attempts, feedback)
        if best is None:
            raise PlanningFailed(f"could not produce a verified plan: {feedback}")
        if note := scope_note(intent, facts):
            best.plan.disclaimers.insert(0, note)
        return best


def default_pipeline(*, use_llm: bool = True) -> PlanPipeline:
    """Live Comtrade data and code lists; the configured LLM reads the request and writes the plan.

    Everything is configured from the environment (see backend/.env.example). With
    use_llm=False, queries are read by simple rules and no LLM is used.
    """
    default_home = os.environ.get("KAPEXAI_DEFAULT_HOME") or None
    reference = ReferenceStore()
    if not use_llm:
        return PlanPipeline(ComtradeFetcher(), _NoGenerator(), reader=None, reference=reference,
                            default_home=default_home)
    s = settings_from_env()
    generator = ActionPathGenerator(s.llm, model=s.plan_model, effort=s.plan_effort,
                                    max_tokens=s.plan_max_tokens)
    reader = LLMReader(s.llm, model=s.reader_model, effort=s.reader_effort, max_tokens=s.reader_max_tokens)
    return PlanPipeline(ComtradeFetcher(), generator, reader=reader, reference=reference,
                        default_home=default_home)


class _NoGenerator:
    def generate(self, *args, **kwargs):
        raise RuntimeError("this pipeline was built without an LLM; use facts() or intake()")
