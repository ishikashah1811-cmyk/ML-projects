import pytest

from app.fetchers import FetchError
from app.generator import BadDraftError, LLMError
from app.pipeline import FETCH_FAILED_GAP, PlanningFailed, PlanPipeline, gather_facts
from app.planner import PRODUCT_GAP
from tests.fakes import FakeFetcher, FakeGenerator, good_draft


def test_end_to_end_with_fakes():
    fetcher, gen = FakeFetcher(gaps=["Figures for Japan"]), FakeGenerator(good_draft())
    result = PlanPipeline(fetcher, gen).run("export mangoes to Dubai")
    assert fetcher.calls[0].product.key == "mango"
    assert fetcher.calls[0].focus_partner.key == "uae"
    assert list(gen.calls[0]["facts"]) == ["f1"]
    assert gen.calls[0]["gaps"] == ["Figures for Japan"]
    plan = result.plan
    assert plan.query == "export mangoes to Dubai"
    assert plan.render(plan.steps[0].description) == "Exports were 50 USD million (2024)."
    assert plan.insufficient_data == ["Figures for Japan", "Freight rates"]
    assert result.report.clean


def test_unknown_product_skips_fetch_and_reports_gap():
    fetcher, gen = FakeFetcher(), FakeGenerator(good_draft("Talk to buyers."))
    plan = PlanPipeline(fetcher, gen).run("export handmade widgets").plan
    assert fetcher.calls == []
    assert plan.facts == {}
    assert plan.insufficient_data[0] == PRODUCT_GAP


def test_fetch_failure_becomes_a_gap_not_a_crash():
    gen = FakeGenerator(good_draft("Talk to buyers."))
    plan = PlanPipeline(FakeFetcher(error=FetchError("down")), gen).run("export mangoes").plan
    assert plan.facts == {}
    assert FETCH_FAILED_GAP in plan.insufficient_data


def test_retries_after_verification_failure_with_feedback():
    gen = FakeGenerator(good_draft("Exports were 50 million."), good_draft())
    result = PlanPipeline(FakeFetcher(), gen).run("export mangoes")
    assert gen.calls[0]["feedback"] is None
    assert "number not backed" in gen.calls[1]["feedback"]
    assert result.plan.steps[0].description == "Exports were {f1}."


def test_retries_after_bad_draft():
    gen = FakeGenerator(BadDraftError("cut off"), good_draft())
    PlanPipeline(FakeFetcher(), gen).run("export mangoes")
    assert gen.calls[1]["feedback"] == "cut off"


def test_gives_up_after_max_attempts():
    gen = FakeGenerator(BadDraftError("a"), BadDraftError("b"), good_draft())
    with pytest.raises(PlanningFailed, match="b"):
        PlanPipeline(FakeFetcher(), gen, max_attempts=2).run("export mangoes")
    assert len(gen.calls) == 2


def test_api_failure_is_not_retried():
    gen = FakeGenerator(LLMError("no key"), good_draft())
    with pytest.raises(LLMError):
        PlanPipeline(FakeFetcher(), gen).run("export mangoes")
    assert len(gen.calls) == 1


def test_gather_facts_needs_no_generator():
    evidence = gather_facts("export mangoes to Dubai", FakeFetcher(gaps=["Figures for Japan"]))
    assert evidence.intent.counterpart.key == "uae"
    assert list(evidence.facts) == ["f1"]
    assert evidence.gaps == ["Figures for Japan"]
