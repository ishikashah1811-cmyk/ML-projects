import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from app.fetchers import ComtradeFetcher, FactBook, FetchError
from app.fetchers.comtrade import KEY_HEADER, KEYED_URL, PREVIEW_URL
from app.planner import TradeQuery
from tests.fakes import REFERENCE

# NOTE: the fixture holds made-up numbers in UN Comtrade's response shape.
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "comtrade_mango_india.json").read_text())
NOW = datetime(2026, 10, 20, 10, 0, tzinfo=timezone.utc)
MANGO = REFERENCE.product("080450")
INDIA, UAE, USA, JAPAN = (REFERENCE.country(k) for k in ("IND", "ARE", "USA", "JPN"))
WHAT = "India's exports of fruit, edible; guavas, mangoes and mangosteens, fresh or dried (HS 080450)"


@pytest.fixture(autouse=True)
def no_comtrade_settings(monkeypatch):
    monkeypatch.delenv("COMTRADE_API_KEY", raising=False)
    monkeypatch.delenv("COMTRADE_DATA_URL", raising=False)


def make_fetcher(handler, **kwargs) -> ComtradeFetcher:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return ComtradeFetcher(client, now=lambda: NOW, **kwargs)


def serve(payload, status=200, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=payload)
    return handler


def run(handler, focus=None, **kwargs):
    book = FactBook()
    gaps = make_fetcher(handler, **kwargs).fetch(TradeQuery(INDIA, "export", MANGO, focus), book)
    return book.facts, gaps


def test_request_asks_for_totals_over_recent_years():
    seen = []
    run(serve(FIXTURE, seen=seen))
    (request,) = seen
    assert str(request.url).startswith(PREVIEW_URL)
    params = request.url.params
    assert params["reporterCode"] == "699"
    assert params["cmdCode"] == "080450"
    assert params["flowCode"] == "X"
    assert params["period"] == "2025,2024,2023,2022"
    assert (params["partner2Code"], params["customsCode"], params["motCode"]) == ("0", "C00", "0")
    assert "partnerCode" not in params  # all partners, so we can rank them


def test_uses_latest_year_with_a_world_total():
    facts, gaps = run(serve(FIXTURE))
    assert gaps == []
    f1 = facts["f1"]
    assert f1.value == 50000000.0
    assert f1.unit == "USD"
    assert f1.data_period == "2024"
    assert f1.label == f"Value of {WHAT} to all countries"


def test_previous_year_and_weight_are_separate_raw_facts():
    facts, _ = run(serve(FIXTURE))
    assert (facts["f2"].value, facts["f2"].data_period) == (45000000.0, "2023")
    assert (facts["f3"].value, facts["f3"].unit, facts["f3"].data_period) == (30000000.0, "kg", "2024")


def test_top_partners_ranked_and_non_countries_excluded():
    facts, _ = run(serve(FIXTURE), top_n=3)
    partners = [f.label.rsplit(" to ", 1)[1] for f in list(facts.values())[3:]]
    assert partners == ["United Arab Emirates", "United Kingdom", "Saudi Arabia"]
    assert all("Areas" not in f.label for f in facts.values())


def test_breakdown_rows_are_ignored():
    facts, _ = run(serve(FIXTURE))
    values = {f.value for f in facts.values()}
    assert 777.0 not in values and 888.0 not in values


def test_focus_partner_outside_top_n_is_added():
    facts, gaps = run(serve(FIXTURE), focus=USA, top_n=3)
    assert gaps == []
    last = list(facts.values())[-1]
    assert last.label.endswith("to USA") and last.value == 1500000.0


def test_focus_partner_already_in_top_n_is_not_duplicated():
    facts, _ = run(serve(FIXTURE), focus=UAE, top_n=3)
    assert sum(f.label.endswith("United Arab Emirates") for f in facts.values()) == 1


def test_focus_partner_with_no_trade_is_a_gap():
    facts, gaps = run(serve(FIXTURE), focus=JAPAN)
    assert len(gaps) == 1 and "Japan" in gaps[0] and "2024" in gaps[0]


def test_every_fact_carries_source_url_and_quote():
    facts, _ = run(serve(FIXTURE))
    for fact in facts.values():
        assert fact.source_name == "UN Comtrade"
        assert str(fact.url).startswith(PREVIEW_URL)
        assert fact.retrieved_at == NOW
        quoted = json.loads(fact.quote)
        assert fact.value in (quoted["primaryValue"], quoted["netWgt"])


def test_ids_continue_across_fetches_in_one_book():
    book = FactBook()
    fetcher = make_fetcher(serve(FIXTURE))
    fetcher.fetch(TradeQuery(INDIA, "export", MANGO), book)
    first = len(book)
    fetcher.fetch(TradeQuery(INDIA, "export", MANGO), book)
    assert list(book.facts) == [f"f{i}" for i in range(1, 2 * first + 1)]


def test_no_world_row_is_a_gap():
    payload = {"data": [r for r in FIXTURE["data"] if r["partnerCode"] != 0], "error": ""}
    facts, gaps = run(serve(payload))
    assert facts == {}
    assert len(gaps) == 1 and "2022 to 2025" in gaps[0]


def test_empty_data_is_a_gap():
    facts, gaps = run(serve({"count": 0, "data": [], "error": ""}))
    assert facts == {} and len(gaps) == 1


def test_null_values_are_skipped_not_invented():
    payload = json.loads(json.dumps(FIXTURE))
    for row in payload["data"]:
        if row["partnerCode"] == 0 and row["refYear"] == 2024:
            row["netWgt"] = None
    facts, _ = run(serve(payload))
    assert all(f.unit != "kg" for f in facts.values())


@pytest.mark.parametrize("status", [429, 500, 503])
def test_http_error_raises_fetch_error(status):
    with pytest.raises(FetchError):
        run(serve({"error": "busy"}, status=status))


def test_api_error_field_raises_fetch_error():
    with pytest.raises(FetchError, match="bad reporter"):
        run(serve({"data": [], "error": "bad reporter"}))


def test_non_json_raises_fetch_error():
    with pytest.raises(FetchError):
        run(lambda request: httpx.Response(200, text="<html>maintenance</html>"))


def test_network_failure_raises_fetch_error():
    def handler(request):
        raise httpx.ConnectError("no route", request=request)
    with pytest.raises(FetchError):
        run(handler)


# ---------- endpoint and key ----------

def test_without_key_uses_preview_and_sends_no_key_header():
    seen = []
    run(serve(FIXTURE, seen=seen))
    assert str(seen[0].url).startswith(PREVIEW_URL)
    assert KEY_HEADER not in seen[0].headers


def test_with_key_uses_subscription_endpoint_and_header_but_url_has_no_key(monkeypatch):
    monkeypatch.setenv("COMTRADE_API_KEY", "secret-123")
    seen = []
    facts, _ = run(serve(FIXTURE, seen=seen))
    assert str(seen[0].url).startswith(KEYED_URL)
    assert seen[0].headers[KEY_HEADER] == "secret-123"
    assert all("secret-123" not in str(f.url) for f in facts.values())


def test_data_url_can_be_overridden(monkeypatch):
    monkeypatch.setenv("COMTRADE_DATA_URL", "https://mirror.example/C/A/HS")
    seen = []
    run(serve(FIXTURE, seen=seen))
    assert str(seen[0].url).startswith("https://mirror.example/C/A/HS?")


def test_rejected_request_explains_why():
    body = {"statusCode": 400, "message": "Invalid value for period"}
    with pytest.raises(FetchError) as exc:
        run(serve(body, status=400))
    message = str(exc.value)
    assert "rejected the request (400)" in message
    assert "Invalid value for period" in message
    assert "reporterCode=699" in message  # the URL, to reproduce it


def test_rejected_request_never_shows_the_key(monkeypatch):
    monkeypatch.setenv("COMTRADE_API_KEY", "secret-123")
    with pytest.raises(FetchError) as exc:
        run(serve({"message": "nope"}, status=400))
    assert "secret-123" not in str(exc.value)
