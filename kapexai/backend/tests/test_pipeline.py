import pytest

from app.draft import DraftStep, PlanDraft
from app.fetchers import FetchError
from app.llm import BadOutputError, LLMError, RefusalError
from app.pipeline import FETCH_FAILED_GAP, OutOfScope, PlanningFailed
from app.planner import PRODUCT_GAP, SERVICE_GAP, Answers, UnknownAnswer
from app.reference import ReferenceUnavailable
from tests.fakes import FakeFetcher, FakeReader, StaticReference, good_draft, pipeline

MANGOES_TO_UAE = "export mangoes to United Arab Emirates"


def test_end_to_end_with_fakes():
    p, fetcher, gen, reader = pipeline(good_draft(), fetcher=FakeFetcher(gaps=["Figures for Japan"]))
    result = p.run(MANGOES_TO_UAE)
    query = fetcher.calls[0]
    assert (query.reporter.key, query.product.code, query.focus_partner.key) == ("IND", "080450", "ARE")
    assert reader.calls == [MANGOES_TO_UAE]
    assert list(gen.calls[0]["facts"]) == ["f1"]
    assert gen.calls[0]["gaps"] == ["Figures for Japan"]
    plan = result.plan
    assert plan.query == MANGOES_TO_UAE
    assert plan.render(plan.steps[0].description) == "Exports were 50 USD million (2024)."
    assert plan.insufficient_data == ["Figures for Japan", "Freight rates"]
    assert result.report.clean


def test_reader_fields_are_looked_up_in_the_lists():
    p, fetcher, *_ = pipeline(good_draft(), reader=FakeReader(product="frozen shrimp",
                                                              counterpart_country="JPN"))
    p.run("I want to sell prawns in Tokyo")
    assert (fetcher.calls[0].product.code, fetcher.calls[0].focus_partner.name) == ("030617", "Japan")


def test_unknown_product_skips_fetch_and_reports_gap():
    p, fetcher, *_ = pipeline(good_draft("Talk to buyers."))
    plan = p.run("export handmade widgets").plan
    assert fetcher.calls == []
    assert plan.facts == {}
    assert plan.insufficient_data[0] == PRODUCT_GAP


def test_a_business_outside_india_is_declined():
    p, fetcher, gen, _ = pipeline(good_draft(), reader=FakeReader(home_country="PAK"))
    with pytest.raises(OutOfScope, match="based in India"):
        p.run("export mangoes from Pakistan")
    assert fetcher.calls == [] and gen.calls == []
    assert p.intake("export mangoes from Pakistan").status == "out_of_scope"


@pytest.mark.parametrize("direction", ["local", "national"])
def test_a_business_in_a_city_abroad_is_declined(direction):
    # "Open a restaurant in London": the reader may name only the city.
    p, fetcher, gen, _ = pipeline(good_draft(), reader=FakeReader(
        direction=direction, product="restaurant meals", city="London", city_country="GBR"))
    assert p.intake("Open a restaurant in London").status == "out_of_scope"
    with pytest.raises(OutOfScope, match="based in India"):
        p.run("Open a restaurant in London")
    assert fetcher.calls == [] and gen.calls == []


def test_a_city_abroad_is_asked_about_before_it_is_declined():
    p, *_ = pipeline(good_draft(), reader=FakeReader(direction="unknown", product="turmeric",
                                                     city="Dubai", city_country="ARE"))
    assert [q.id for q in p.intake("sell turmeric, Dubai").questions] == ["direction"]
    assert p.intake("sell turmeric, Dubai", Answers(direction="local")).status == "out_of_scope"
    assert p.intake("sell turmeric, Dubai", Answers(direction="export")).status != "out_of_scope"


def test_a_city_abroad_that_is_the_market_is_fine():
    p, fetcher, *_ = pipeline(good_draft(), reader=FakeReader(city="Dubai", city_country="ARE"))
    intake = p.intake(MANGOES_TO_UAE)
    assert intake.status == "ready" and intake.understood.city is None
    p.run(MANGOES_TO_UAE)
    assert fetcher.calls[0].product.code == "080450"


def test_a_service_gets_a_plan_without_trade_data():
    p, fetcher, *_ = pipeline(good_draft("Talk to buyers."), reader=FakeReader(
        direction="export", product="software development services", product_kind="service",
        counterpart_country="GBR"))
    query = "Export software development services to the UK"
    assert p.intake(query).status == "ready"
    plan = p.run(query).plan
    assert fetcher.calls == [] and plan.facts == {}
    assert plan.insufficient_data[0] == SERVICE_GAP and PRODUCT_GAP not in plan.insufficient_data


def test_a_local_business_gets_a_plan_without_trade_data():
    p, fetcher, gen, _ = pipeline(good_draft("Get your FSSAI registration."),
                                  reader=FakeReader(direction="local", product="lentil papad"))
    plan = p.run("I want to open a papad business in my city").plan
    assert fetcher.calls == [] and plan.facts == {} and plan.direction == "local"
    assert plan.insufficient_data == ["Freight rates"]  # the draft's own; no product-code gap


def test_fetch_failure_becomes_a_gap_not_a_crash():
    p, *_ = pipeline(good_draft("Talk to buyers."), fetcher=FakeFetcher(error=FetchError("down")))
    plan = p.run(MANGOES_TO_UAE).plan
    assert plan.facts == {}
    assert FETCH_FAILED_GAP in plan.insufficient_data


def test_retries_after_verification_failure_with_feedback():
    p, _, gen, _ = pipeline(good_draft("Exports were 50 million."), good_draft())
    result = p.run(MANGOES_TO_UAE)
    assert gen.calls[0]["feedback"] is None
    assert "number not backed" in gen.calls[1]["feedback"]
    assert result.plan.steps[0].description == "Exports were {f1}."


def test_retries_after_bad_output():
    p, _, gen, _ = pipeline(BadOutputError("cut off"), good_draft())
    p.run(MANGOES_TO_UAE)
    assert gen.calls[1]["feedback"] == "cut off"


def test_gives_up_after_max_attempts():
    p, _, gen, _ = pipeline(BadOutputError("a"), BadOutputError("b"), good_draft())
    with pytest.raises(PlanningFailed, match="b"):
        p.run(MANGOES_TO_UAE)
    assert len(gen.calls) == 2


def test_api_failure_is_not_retried():
    p, _, gen, _ = pipeline(LLMError("no key"), good_draft())
    with pytest.raises(LLMError):
        p.run(MANGOES_TO_UAE)
    assert len(gen.calls) == 1


def test_facts_need_no_generator():
    p, fetcher, gen, _ = pipeline()
    evidence = p.facts(MANGOES_TO_UAE)
    assert evidence.intent.counterpart.key == "ARE"
    assert list(evidence.facts) == ["f1"] and gen.calls == []


def test_without_a_reader_rules_read_the_query():
    p, fetcher, *_ = pipeline(good_draft())
    p.reader = None
    p.run("export mangoes from India to United Arab Emirates")
    assert (fetcher.calls[0].reporter.key, fetcher.calls[0].focus_partner.key) == ("IND", "ARE")


# ---------- scope ----------

def test_out_of_scope_stops_before_fetching_or_generating():
    p, fetcher, gen, _ = pipeline(reader=FakeReader(in_scope=False, reason="We plan businesses."))
    with pytest.raises(OutOfScope, match="We plan businesses."):
        p.run("write a poem about mangoes")
    assert fetcher.calls == [] and gen.calls == []


def test_generator_refusal_becomes_out_of_scope():
    p, _, gen, _ = pipeline(RefusalError("declined"), good_draft())
    with pytest.raises(OutOfScope):
        p.run(MANGOES_TO_UAE)
    assert len(gen.calls) == 1


# ---------- answers ----------

def test_answers_reach_the_fetcher():
    p, fetcher, *_ = pipeline(good_draft())
    p.run("I want to export my goods", Answers(product="100630", market="GBR"))
    assert (fetcher.calls[0].product.code, fetcher.calls[0].focus_partner.key) == ("100630", "GBR")


def test_unknown_answer_raises():
    p, *_ = pipeline(good_draft())
    with pytest.raises(UnknownAnswer):
        p.run(MANGOES_TO_UAE, Answers(market="ATL"))


def test_missing_code_lists_raise():
    p, *_ = pipeline(good_draft(), reference=StaticReference(error=ReferenceUnavailable("down")))
    with pytest.raises(ReferenceUnavailable):
        p.run(MANGOES_TO_UAE)


# ---------- intake ----------

def test_intake_needs_input_for_close_products():
    p, *_ = pipeline()
    intake = p.intake("export basmati rice to United Kingdom")
    assert intake.status == "needs_input"
    assert [(q.id, q.kind) for q in intake.questions if q.required] == [("product", "choice")]


def test_intake_ready_when_only_optional_questions():
    intake = pipeline()[0].intake("export mangoes")
    assert intake.status == "ready"
    assert {q.id for q in intake.questions} == {"market"}


def test_intake_out_of_scope_has_message_and_no_questions():
    p, *_ = pipeline(reader=FakeReader(in_scope=False, reason="We plan businesses."))
    intake = p.intake("write a poem")
    assert (intake.status, intake.message, intake.understood, intake.questions) == (
        "out_of_scope", "We plan businesses.", None, [])


def test_intake_fetches_and_generates_nothing():
    p, fetcher, gen, _ = pipeline()
    p.intake(MANGOES_TO_UAE)
    assert fetcher.calls == [] and gen.calls == []


# ---------- drafts that lose content ----------

def two_steps(second="Get a phytosanitary certificate."):
    return PlanDraft(title="Plan", insufficient_data=[], steps=[
        DraftStep(id="s1", title="Research", kind="research", description="Exports were {f1}."),
        DraftStep(id="s2", title="Certify", kind="legal", description=second, depends_on=["s1"])])


def test_lost_content_is_asked_for_again_with_the_reasons():
    p, _, gen, _ = pipeline(two_steps("Follow ISO 22000."), two_steps())
    result = p.run(MANGOES_TO_UAE)
    feedback = gen.calls[1]["feedback"]
    assert "number check deleted" in feedback and "Follow ISO 22000." in feedback
    assert [s.id for s in result.plan.steps] == ["s1", "s2"] and not result.report.lost


def test_nothing_lost_means_no_second_call():
    p, _, gen, _ = pipeline(two_steps(), two_steps())
    p.run(MANGOES_TO_UAE)
    assert len(gen.calls) == 1


def test_the_plan_that_lost_less_is_kept():
    worse = PlanDraft(title="Plan", insufficient_data=[], steps=[
        DraftStep(id="s1", title="Research", kind="research", description="Exports were {f1}. Up 5%."),
        DraftStep(id="s2", title="Certify", kind="legal", description="Follow ISO 22000.")])
    p, _, gen, _ = pipeline(two_steps("Follow ISO 22000."), worse)
    result = p.run(MANGOES_TO_UAE)
    assert len(gen.calls) == 2
    assert len(result.report.lost) == 2  # the first draft's sentence and step, not the second's three


def test_first_plan_is_kept_when_asking_again_fails():
    p, _, gen, _ = pipeline(two_steps("Follow ISO 22000."), LLMError("rate limit"))
    result = p.run(MANGOES_TO_UAE)
    assert len(gen.calls) == 2 and [s.id for s in result.plan.steps] == ["s1"]


def test_plan_says_the_product_code_can_be_broader():
    plan = pipeline(good_draft())[0].run(MANGOES_TO_UAE).plan
    assert plan.disclaimers[0].startswith("The trade figures are for HS code 080450, \"Fruit, edible;")
    assert "broader than your product" in plan.disclaimers[0]
    assert len(plan.disclaimers) == 2  # and the usual one


def test_no_product_note_without_trade_figures():
    plan = pipeline(good_draft("Talk to buyers."))[0].run("export handmade widgets").plan
    assert not any("HS code" in d for d in plan.disclaimers)
