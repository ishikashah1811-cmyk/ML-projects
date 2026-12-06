"""The website talks to the user in stages: who they are, then a plain-words take, then the steps,
and only then the numbers. These tests cover what the backend adds for that."""

import pytest
from fastapi.testclient import TestClient

from app.draft import DraftStep, PlanDraft
from app.generator import build_prompt, describe_intent
from app.main import app, get_pipeline
from app.planner import Answers, build_intent
from app.reader import Reading
from app.verifier import verify
from tests.fakes import REFERENCE, FakeReader, good_draft, pipeline
from tests.test_verifier import FACTS


def draft(take="", take_why=()):
    return PlanDraft(title="Plan", insufficient_data=[], take=take, take_why=list(take_why),
                     steps=[DraftStep(id="s1", title="Research", kind="research", description="Talk to buyers.")])


# ---------- the take: plain words, no numbers ----------

def test_the_take_keeps_plain_sentences_only():
    plan, report = verify(draft("This can work. Exports were {f1}. Dubai buys a lot. Margins are 20%."), FACTS,
                          query="export mangoes")
    assert plan.take == "This can work. Dubai buys a lot."
    assert [i.where for i in report.lost] == ["take", "take"]
    assert "data placeholder where none is allowed" in report.lost[0].reason


def test_take_reasons_without_numbers_are_kept():
    plan, report = verify(draft("This can work.", ["Buyers know Alphonso.", "Exports were {f1}.",
                                                   "Margins are 20%.", "  "]), FACTS, query="export mangoes")
    assert plan.take_why == ["Buyers know Alphonso."]
    assert len(report.lost) == 2


def test_a_plan_without_a_take_still_works():
    plan, report = verify(good_draft(), FACTS, query="export mangoes")
    assert plan.take == "" and plan.take_why == [] and report.clean


def test_the_model_is_asked_for_a_take():
    schema = PlanDraft.model_json_schema()
    assert {"take", "take_why"} <= set(schema["required"])


# ---------- who the plan is for ----------

def reading(**fields):
    base = {"in_scope": True, "reason": "", "direction": "local", "product": "papad",
            "home_country": "", "counterpart_country": ""}
    return Reading(**{**base, **fields})


def test_the_profile_reaches_the_prompt():
    intent = build_intent("papad", reading(), REFERENCE, Answers(experience="new", stage="selling"))
    described = describe_intent(intent)
    assert "Experience: this is their first business of this kind" in described
    assert "Starting point: they already make or sell this product" in described
    assert "Experience:" in build_prompt(intent, {}, [])


def test_the_profile_reaches_trade_plans_too():
    intent = build_intent("export mangoes", reading(direction="export", product="fresh mangoes",
                                                    counterpart_country="ARE"),
                          REFERENCE, Answers(experience="experienced", stage="idea"))
    assert (intent.experience, intent.stage) == ("experienced", "idea")
    assert "they have run a business like this before" in describe_intent(intent)


def test_no_profile_no_lines():
    described = describe_intent(build_intent("papad", reading(), REFERENCE))
    assert "Experience" not in described and "Starting point" not in described


def test_the_api_takes_the_profile():
    p, _, gen, _ = pipeline(good_draft("Talk to buyers."), reader=FakeReader(direction="local"))
    app.dependency_overrides[get_pipeline] = lambda: p
    try:
        client = TestClient(app)
        response = client.post("/plan", json={"query": "papad business",
                                              "answers": {"experience": "new", "stage": "idea"}})
        assert response.status_code == 200
        assert (gen.calls[0]["intent"].experience, gen.calls[0]["intent"].stage) == ("new", "idea")
        body = client.post("/intake", json={"query": "papad business", "answers": {"experience": "new"}})
        assert body.status_code == 200
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("answers", [{"experience": "expert"}, {"stage": "growing"}])
def test_unknown_profile_values_are_refused(answers):
    p, *_ = pipeline(good_draft())
    app.dependency_overrides[get_pipeline] = lambda: p
    try:
        response = TestClient(app).post("/plan", json={"query": "papad business", "answers": answers})
        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
