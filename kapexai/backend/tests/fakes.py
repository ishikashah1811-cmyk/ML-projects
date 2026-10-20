"""Stand-ins for the reader, fetcher, generator and code lists, shared by the tests."""

import json
from datetime import datetime, timezone
from pathlib import Path

from app.draft import DraftStep, PlanDraft
from app.fetchers import FactBook
from app.pipeline import PlanPipeline
from app.planner import TradeQuery
from app.reader import Reading, RuleReader
from app.reference import ReferenceData, parse_countries, parse_products

# NOTE: all values below are made-up test data, not real trade figures.

NOW = datetime(2026, 10, 20, tzinfo=timezone.utc)
FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> object:
    return json.loads((FIXTURES / "reference" / name).read_text())


REFERENCE = ReferenceData(
    parse_products(_load("HS.json")),
    parse_countries(_load("Reporters.json"), "reporter"),
    parse_countries(_load("partnerAreas.json"), "partner"),
)


class StaticReference:
    """The fixture code lists, as if downloaded from Comtrade."""

    def __init__(self, data: ReferenceData = REFERENCE, error: Exception | None = None):
        self.data, self.error = data, error

    def get(self) -> ReferenceData:
        if self.error is not None:
            raise self.error
        return self.data


class FakeReader:
    """Reads like RuleReader over the fixture lists, with `fields` overriding the result.

    Out of scope (or raising `error`) when told to. Records the queries it saw.
    """

    def __init__(self, in_scope=True, reason="", error=None, **fields):
        self.in_scope, self.reason, self.error, self.fields = in_scope, reason, error, fields
        self.calls = []

    def read(self, query: str) -> Reading:
        self.calls.append(query)
        if self.error is not None:
            raise self.error
        if not self.in_scope:
            return Reading(in_scope=False, reason=self.reason, direction="unknown", product="",
                           home_country="", counterpart_country="")
        return RuleReader(REFERENCE).read(query).model_copy(update=self.fields)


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


def pipeline(*outcomes, fetcher=None, reader=None, reference=None, default_home="IND"):
    """A PlanPipeline wired to fakes. Returns (pipeline, fetcher, generator, reader)."""
    fetcher = fetcher or FakeFetcher()
    generator = FakeGenerator(*outcomes)
    reader = reader or FakeReader()
    p = PlanPipeline(fetcher, generator, reader=reader, reference=reference or StaticReference(),
                     default_home=default_home)
    return p, fetcher, generator, reader
