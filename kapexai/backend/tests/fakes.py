"""Stand-ins for the fetcher and generator, shared by the pipeline and API tests."""

from datetime import datetime, timezone

from app.draft import DraftStep, PlanDraft
from app.fetchers import FactBook
from app.guard import ScopeDecision
from app.planner import TradeQuery

# NOTE: all values below are made-up test data, not real trade figures.

NOW = datetime(2026, 10, 20, tzinfo=timezone.utc)


class FakeFetcher:
    def __init__(self, gaps=(), error=None):
        self.gaps, self.error, self.calls = list(gaps), error, []

    def fetch(self, query: TradeQuery, book: FactBook) -> list[str]:
        self.calls.append(query)
        if self.error:
            raise self.error
        book.add(label="Test exports", value=50.0, unit="USD million", source_name="Test",
                 url="https://example.com", data_period="2024", retrieved_at=NOW)
        return self.gaps


def good_draft(description="Exports were {f1}."):
    return PlanDraft(title="Plan", insufficient_data=["Freight rates"],
                     steps=[DraftStep(id="s1", title="Research", kind="research", description=description)])


class FakeGenerator:
    """Returns (or raises) the given outcomes in order and records what it was called with."""

    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), []

    def generate(self, intent, facts, gaps, feedback=None):
        self.calls.append({"intent": intent, "facts": dict(facts), "gaps": list(gaps), "feedback": feedback})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeGuard:
    """Says in or out of scope (or raises `error`), and records the queries it saw."""

    def __init__(self, in_scope=True, reason="", error=None):
        self.decision = ScopeDecision(in_scope=in_scope, reason=reason)
        self.error = error
        self.calls = []

    def check(self, query):
        self.calls.append(query)
        if self.error is not None:
            raise self.error
        return self.decision
