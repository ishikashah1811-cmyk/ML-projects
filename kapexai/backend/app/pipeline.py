"""End to end: query -> guard -> planner -> fetchers -> generator -> verifier -> Plan."""

import logging
from dataclasses import dataclass

import anthropic

from app.fetchers import ComtradeFetcher
from app.fetchers.base import FactBook, FetchError, TradeFetcher
from app.generator import ActionPathGenerator, DraftGenerator
from app.guard import DECLINED_REASON, Guard, ScopeGuard
from app.intake import Answers, Intake, questions_for, resolve, understood
from app.llm import BadOutputError, RefusalError
from app.planner import Intent, intent_gaps, trade_queries
from app.schemas import Fact, Plan
from app.verifier import VerificationError, VerificationReport, verify

log = logging.getLogger(__name__)

FETCH_FAILED_GAP = "Live trade figures from UN Comtrade (the source could not be reached, try again later)"


class PlanningFailed(RuntimeError):
    """No verified plan could be produced."""


class OutOfScope(Exception):
    """KapexAI should not plan this request. `reason` is written for the user."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class Evidence:
    """Everything the generator gets to work with: what we understood, facts and gaps."""

    intent: Intent
    facts: dict[str, Fact]
    gaps: list[str]


def gather_facts(query: str, fetcher: TradeFetcher, answers: Answers | None = None) -> Evidence:
    """Planner and fetchers only. Needs no LLM, so it can be tried without an API key."""
    intent = resolve(query, answers)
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
    def __init__(self, fetcher: TradeFetcher, generator: DraftGenerator, *,
                 guard: Guard | None = None, max_attempts: int = 2):
        self.fetcher = fetcher
        self.generator = generator
        self.guard = guard
        self.max_attempts = max_attempts

    def check_scope(self, query: str) -> None:
        if self.guard is not None:
            decision = self.guard.check(query)
            if not decision.in_scope:
                raise OutOfScope(decision.reason)

    def intake(self, query: str, answers: Answers | None = None) -> Intake:
        """What we understood and what to ask. Fetches nothing and writes no plan."""
        intent = resolve(query, answers)
        try:
            self.check_scope(query)
        except OutOfScope as e:
            return Intake(query=query, status="out_of_scope", message=e.reason,
                          understood=understood(intent), questions=[])
        questions = questions_for(intent, answers)
        status = "needs_input" if any(q.required for q in questions) else "ready"
        return Intake(query=query, status=status, understood=understood(intent), questions=questions)

    def run(self, query: str, answers: Answers | None = None) -> PlanResult:
        self.check_scope(query)
        evidence = gather_facts(query, self.fetcher, answers)
        intent, facts, gaps = evidence.intent, evidence.facts, evidence.gaps

        feedback = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                draft = self.generator.generate(intent, facts, gaps, feedback)
                plan, report = verify(draft, facts, query=query, gaps=gaps)
            except RefusalError as e:
                raise OutOfScope(DECLINED_REASON) from e
            except BadOutputError as e:
                feedback = str(e)
            except VerificationError as e:
                feedback = f"{e}. Problems found:\n{e.report.summary()}"
            else:
                if not report.clean:
                    log.info("verifier changed the draft:\n%s", report.summary())
                return PlanResult(plan, report, intent)
            log.warning("attempt %d/%d failed: %s", attempt, self.max_attempts, feedback)
        raise PlanningFailed(f"could not produce a verified plan: {feedback}")


def default_pipeline() -> PlanPipeline:
    """Live Comtrade data, Claude for the scope check and the plan. Reads the API key lazily."""
    client = anthropic.Anthropic()
    return PlanPipeline(ComtradeFetcher(), ActionPathGenerator(client), guard=ScopeGuard(client))
