import pytest
from fastapi.testclient import TestClient

from app.llm import LLMError
from app.main import app, get_pipeline
from app.pipeline import PlanPipeline
from tests.fakes import FakeFetcher, FakeGenerator, FakeGuard, good_draft


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def use(*outcomes, guard=None) -> FakeFetcher:
    fetcher = FakeFetcher()
    pipeline = PlanPipeline(fetcher, FakeGenerator(*outcomes), guard=guard or FakeGuard())
    app.dependency_overrides[get_pipeline] = lambda: pipeline
    return fetcher


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_plan_returns_plan_json(client):
    use(good_draft())
    response = client.post("/plan", json={"query": "  export mangoes to Dubai  "})
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "export mangoes to Dubai"
    assert body["steps"][0]["fact_ids"] == ["f1"]
    assert body["facts"]["f1"]["source_name"] == "Test"
    assert body["disclaimers"]


@pytest.mark.parametrize("payload", [{}, {"query": ""}, {"query": "   "}, {"query": "x" * 2001}])
def test_bad_request_rejected(client, payload):
    use(good_draft())
    assert client.post("/plan", json=payload).status_code == 422


def test_generator_unavailable_is_503(client):
    use(LLMError("no key"))
    response = client.post("/plan", json={"query": "export mangoes"})
    assert response.status_code == 503
    assert "no key" not in response.text  # internal detail stays in the logs


def test_planning_failure_is_502(client):
    unusable = good_draft("Exports were 50 million.")
    use(unusable, unusable)
    assert client.post("/plan", json={"query": "export mangoes"}).status_code == 502


# ---------- scope guard ----------

def test_out_of_scope_plan_is_400_with_reason(client):
    use(good_draft(), guard=FakeGuard(in_scope=False, reason="We plan businesses and trade."))
    response = client.post("/plan", json={"query": "write me a poem"})
    assert response.status_code == 400
    assert response.json()["detail"] == "We plan businesses and trade."


# ---------- answers ----------

def test_plan_passes_answers_to_the_pipeline(client):
    fetcher = use(good_draft())
    response = client.post("/plan", json={"query": "I want to export my goods",
                                          "answers": {"product": "rice", "market": "uk"}})
    assert response.status_code == 200
    assert (fetcher.calls[0].product.key, fetcher.calls[0].focus_partner.key) == ("rice", "uk")


@pytest.mark.parametrize("answers", [{"product": "unobtainium"}, {"market": "atlantis"}, {"colour": "blue"}])
def test_bad_answers_are_422(client, answers):
    use(good_draft())
    response = client.post("/plan", json={"query": "export my goods", "answers": answers})
    assert response.status_code == 422


# ---------- /intake ----------

def test_intake_needs_input(client):
    use()
    body = client.post("/intake", json={"query": "export handmade widgets to Japan"}).json()
    assert body["status"] == "needs_input"
    assert body["understood"]["counterpart"]["key"] == "japan"
    (product,) = [q for q in body["questions"] if q["id"] == "product"]
    assert product["required"] is True and product["options"][-1]["value"] == "other"


def test_intake_ready_after_answers(client):
    use()
    body = client.post("/intake", json={"query": "export handmade widgets to Japan",
                                        "answers": {"product": "other", "home": "india"}}).json()
    assert body["status"] == "ready"
    assert body["questions"] == []


def test_intake_out_of_scope(client):
    use(guard=FakeGuard(in_scope=False, reason="We plan businesses and trade."))
    body = client.post("/intake", json={"query": "write me a poem"}).json()
    assert (body["status"], body["message"], body["questions"]) == (
        "out_of_scope", "We plan businesses and trade.", [])


def test_intake_when_claude_is_unavailable_is_503(client):
    use(guard=FakeGuard(error=LLMError("no key")))
    response = client.post("/intake", json={"query": "export mangoes"})
    assert response.status_code == 503
    assert "no key" not in response.text
