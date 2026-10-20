import pytest

from app.fetchers import FetchError
from app.intake import Answers
from app.llm import BadOutputError, LLMError, RefusalError
from app.pipeline import FETCH_FAILED_GAP, OutOfScope, PlanningFailed, PlanPipeline, gather_facts
from app.planner import PRODUCT_GAP
from tests.fakes import FakeFetcher, FakeGenerator, FakeGuard, good_draft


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
    gen = FakeGenerator(BadOutputError("cut off"), good_draft())
    PlanPipeline(FakeFetcher(), gen).run("export mangoes")
    assert gen.calls[1]["feedback"] == "cut off"


def test_gives_up_after_max_attempts():
    gen = FakeGenerator(BadOutputError("a"), BadOutputError("b"), good_draft())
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


# ---------- scope guard and intake ----------

def test_out_of_scope_stops_before_fetching_or_generating():
    fetcher, gen = FakeFetcher(), FakeGenerator()
    guard = FakeGuard(in_scope=False, reason="We plan businesses.")
    with pytest.raises(OutOfScope, match="We plan businesses."):
        PlanPipeline(fetcher, gen, guard=guard).run("write a poem about mangoes")
    assert fetcher.calls == [] and gen.calls == []
    assert guard.calls == ["write a poem about mangoes"]


def test_in_scope_runs_normally():
    guard = FakeGuard()
    PlanPipeline(FakeFetcher(), FakeGenerator(good_draft()), guard=guard).run("export mangoes")
    assert guard.calls == ["export mangoes"]


def test_generator_refusal_becomes_out_of_scope():
    gen = FakeGenerator(RefusalError("declined"), good_draft())
    with pytest.raises(OutOfScope):
        PlanPipeline(FakeFetcher(), gen, guard=FakeGuard()).run("export mangoes")
    assert len(gen.calls) == 1


def test_answers_reach_the_fetcher():
    fetcher = FakeFetcher()
    PlanPipeline(fetcher, FakeGenerator(good_draft())).run(
        "I want to export my goods", Answers(product="rice", market="uk"))
    assert (fetcher.calls[0].product.key, fetcher.calls[0].focus_partner.key) == ("rice", "uk")


def test_intake_needs_input_for_unknown_product():
    intake = PlanPipeline(FakeFetcher(), FakeGenerator(), guard=FakeGuard()).intake("export handmade widgets")
    assert intake.status == "needs_input"
    assert [q.id for q in intake.questions if q.required] == ["product"]


def test_intake_ready_when_only_optional_questions():
    intake = PlanPipeline(FakeFetcher(), FakeGenerator(), guard=FakeGuard()).intake("export mangoes")
    assert intake.status == "ready"
    assert {q.id for q in intake.questions} == {"market", "home"}


def test_intake_out_of_scope_has_message_and_no_questions():
    guard = FakeGuard(in_scope=False, reason="We plan businesses.")
    intake = PlanPipeline(FakeFetcher(), FakeGenerator(), guard=guard).intake("write a poem")
    assert (intake.status, intake.message, intake.questions) == ("out_of_scope", "We plan businesses.", [])


def test_intake_fetches_and_generates_nothing():
    fetcher, gen = FakeFetcher(), FakeGenerator()
    PlanPipeline(fetcher, gen, guard=FakeGuard()).intake("export mangoes to Dubai")
    assert fetcher.calls == [] and gen.calls == []
