import pytest
from fastapi.testclient import TestClient

from app.generator import LLMError
from app.main import app, get_pipeline
from app.pipeline import PlanPipeline
from tests.fakes import FakeFetcher, FakeGenerator, good_draft


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def use(*outcomes) -> None:
    app.dependency_overrides[get_pipeline] = lambda: PlanPipeline(FakeFetcher(), FakeGenerator(*outcomes))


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
