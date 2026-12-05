import pytest
from fastapi.testclient import TestClient

from app.llm import LLMError, RateLimitError
from app.main import app, get_pipeline
from app.reference import ReferenceUnavailable
from tests.fakes import FakeReader, StaticReference, good_draft, pipeline


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def use(*outcomes, **kwargs):
    p, fetcher, *_ = pipeline(*outcomes, **kwargs)
    app.dependency_overrides[get_pipeline] = lambda: p
    return fetcher


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_plan_returns_plan_json(client):
    use(good_draft())
    response = client.post("/plan", json={"query": "  export mangoes to United Arab Emirates  "})
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "export mangoes to United Arab Emirates"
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


def test_out_of_scope_plan_is_400_with_reason(client):
    use(good_draft(), reader=FakeReader(in_scope=False, reason="We plan businesses and trade."))
    response = client.post("/plan", json={"query": "write me a poem"})
    assert response.status_code == 400
    assert response.json()["detail"] == "We plan businesses and trade."


def test_missing_code_lists_are_503(client):
    use(good_draft(), reference=StaticReference(error=ReferenceUnavailable("down")))
    for path in ("/plan", "/intake"):
        response = client.post(path, json={"query": "export mangoes"})
        assert response.status_code == 503 and "Comtrade" in response.json()["detail"]


# ---------- answers ----------

def test_plan_passes_answers_to_the_pipeline(client):
    fetcher = use(good_draft())
    response = client.post("/plan", json={"query": "I want to export my goods",
                                          "answers": {"product": "100630", "market": "GBR"}})
    assert response.status_code == 200
    assert (fetcher.calls[0].product.code, fetcher.calls[0].focus_partner.key) == ("100630", "GBR")


@pytest.mark.parametrize("answers", [{"product": "999999"}, {"market": "ATL"}, {"home": "XYZ"},
                                     {"colour": "blue"}])
def test_bad_answers_are_422(client, answers):
    use(good_draft())
    for path in ("/plan", "/intake"):
        assert client.post(path, json={"query": "export my goods", "answers": answers}).status_code == 422


# ---------- /intake ----------

def test_intake_needs_input(client):
    use()
    body = client.post("/intake", json={"query": "export handmade widgets to Japan"}).json()
    assert body["status"] == "needs_input"
    assert body["understood"]["counterpart"]["key"] == "JPN"
    (product,) = [q for q in body["questions"] if q["required"]]
    assert (product["id"], product["kind"]) == ("product_query", "text")


def test_intake_offers_official_choices(client):
    use()
    body = client.post("/intake", json={"query": "export basmati rice to United Kingdom"}).json()
    (product,) = [q for q in body["questions"] if q["id"] == "product"]
    assert [o["value"] for o in product["options"]] == ["100610", "100620", "100630", "100640", "190590", "other"]


def test_intake_ready_after_answers(client):
    use()
    body = client.post("/intake", json={"query": "export basmati rice to Japan",
                                        "answers": {"product": "100630", "home": "IND"}}).json()
    assert body["status"] == "ready"
    assert body["questions"] == []
    assert body["understood"]["product"]["key"] == "100630"


def test_intake_out_of_scope(client):
    use(reader=FakeReader(in_scope=False, reason="We plan businesses and trade."))
    body = client.post("/intake", json={"query": "write me a poem"}).json()
    assert (body["status"], body["message"], body["questions"]) == (
        "out_of_scope", "We plan businesses and trade.", [])


def test_intake_when_claude_is_unavailable_is_503(client):
    use(reader=FakeReader(error=LLMError("no key")))
    response = client.post("/intake", json={"query": "export mangoes"})
    assert response.status_code == 503
    assert "no key" not in response.text


def test_countries_come_from_the_official_lists(client):
    use(good_draft())
    body = client.get("/countries").json()
    assert {"value": "IND", "label": "India"} in body["reporters"]
    assert {"value": "ARE", "label": "United Arab Emirates"} in body["partners"]
    assert [o["label"] for o in body["partners"]] == sorted(o["label"] for o in body["partners"])


def test_countries_unavailable_is_503(client):
    use(good_draft(), reference=StaticReference(error=ReferenceUnavailable("down")))
    assert client.get("/countries").status_code == 503


def test_usage_limit_says_when_to_try_again(client):
    use(RateLimitError("tokens per day", retry_after=452.4))
    response = client.post("/plan", json={"query": "export mangoes to United Arab Emirates"})
    assert response.status_code == 429
    assert response.json()["detail"] == (
        "The AI service's usage limit is used up for now. Try again in about 8 minutes.")


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://localhost:3001", "http://127.0.0.1:3000"])
def test_website_on_any_local_port_is_allowed(client, origin):
    use(good_draft())
    response = client.options("/plan", headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                                "Access-Control-Request-Headers": "content-type"})
    assert response.headers.get("access-control-allow-origin") == origin


def test_other_sites_are_not_allowed(client):
    use(good_draft())
    response = client.options("/plan", headers={"Origin": "https://evil.example",
                                                "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in response.headers
