"""End to end: query -> planner -> fetchers -> generator -> verifier -> Plan."""

import logging
from dataclasses import dataclass

from app.fetchers.base import FactBook, FetchError, TradeFetcher
from app.generator import BadDraftError, DraftGenerator
from app.planner import Intent, intent_gaps, parse_query, trade_queries
from app.schemas import Fact, Plan
from app.verifier import VerificationError, VerificationReport, verify

log = logging.getLogger(__name__)

FETCH_FAILED_GAP = "Live trade figures from UN Comtrade (the source could not be reached, try again later)"


class PlanningFailed(RuntimeError):
    """No verified plan could be produced."""


@dataclass
class Evidence:
    """Everything the generator gets to work with: what we understood, facts and gaps."""

    intent: Intent
    facts: dict[str, Fact]
    gaps: list[str]


def gather_facts(query: str, fetcher: TradeFetcher) -> Evidence:
    """Planner and fetchers only. Needs no LLM, so it can be tried without an API key."""
    intent = parse_query(query)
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
    def __init__(self, fetcher: TradeFetcher, generator: DraftGenerator, *, max_attempts: int = 2):
        self.fetcher = fetcher
        self.generator = generator
        self.max_attempts = max_attempts

    def run(self, query: str) -> PlanResult:
        evidence = gather_facts(query, self.fetcher)
        intent, facts, gaps = evidence.intent, evidence.facts, evidence.gaps

        feedback = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                draft = self.generator.generate(intent, facts, gaps, feedback)
                plan, report = verify(draft, facts, query=query, gaps=gaps)
            except BadDraftError as e:
                feedback = str(e)
            except VerificationError as e:
                feedback = f"{e}. Problems found:\n{e.report.summary()}"
            else:
                if not report.clean:
                    log.info("verifier changed the draft:\n%s", report.summary())
                return PlanResult(plan, report, intent)
            log.warning("attempt %d/%d failed: %s", attempt, self.max_attempts, feedback)
        raise PlanningFailed(f"could not produce a verified plan: {feedback}")
