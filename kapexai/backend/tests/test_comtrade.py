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
    kwargs.setdefault("sleep", lambda seconds: None)  # tests never really wait
    return ComtradeFetcher(client, now=lambda: NOW, **kwargs)


def serve(payload, status=200, seen=None, max_periods=None):
    """Answers like Comtrade: only rows for the requested periods, and the preview's limit."""
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        periods = request.url.params.get("period", "").split(",")
        if max_periods is not None and len(periods) > max_periods:
            return httpx.Response(400, json={"error": "Maximum number of periods for preview is 1",
                                             "details": None})
        if status != 200 or not isinstance(payload, dict) or "data" not in payload:
            return httpx.Response(status, json=payload)
        rows = [r for r in payload["data"] if str(r.get("refYear")) in periods]
        return httpx.Response(status, json={**payload, "data": rows})
    return handler


def run(handler, focus=None, **kwargs):
    book = FactBook()
    gaps = make_fetcher(handler, **kwargs).fetch(TradeQuery(INDIA, "export", MANGO, focus), book)
    return book.facts, gaps


def test_preview_asks_one_year_at_a_time_newest_first():
    seen = []
    facts, gaps = run(serve(FIXTURE, seen=seen, max_periods=1))
    assert [r.url.params["period"] for r in seen] == ["2025", "2024", "2023"]
    assert facts and gaps == []
    params = seen[0].url.params
    assert str(seen[0].url).startswith(PREVIEW_URL)
    assert (params["reporterCode"], params["cmdCode"], params["flowCode"]) == ("699", "080450", "X")
    assert (params["partner2Code"], params["customsCode"], params["motCode"]) == ("0", "C00", "0")
    assert "partnerCode" not in params  # all partners, so we can rank them


def test_preview_stops_asking_once_it_finds_data():
    seen = []
    run(serve(FIXTURE, seen=seen))
    assert len(seen) == 3  # 2025 (nothing yet), 2024 (data), 2023 (previous year)


def test_with_key_all_years_go_in_one_request(monkeypatch):
    monkeypatch.setenv("COMTRADE_API_KEY", "secret-123")
    seen = []
    facts, _ = run(serve(FIXTURE, seen=seen))
    (request,) = seen
    assert request.url.params["period"] == "2025,2024,2023,2022"
    assert facts["f2"].data_period == "2023"


def test_each_fact_links_to_the_request_its_number_came_from():
    facts, _ = run(serve(FIXTURE, max_periods=1))
    assert "period=2024" in str(facts["f1"].url)
    assert "period=2023" in str(facts["f2"].url)  # the previous year's total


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


def test_facts_are_tagged_for_charts():
    facts, _ = run(serve(FIXTURE), focus=UAE)
    tags = [f.tags for f in facts.values()]
    common = {"source": "comtrade", "reporter": "India", "flow": "export", "product": "080450"}
    assert all(t.items() >= common.items() for t in tags)
    assert all(t["product_name"] for t in tags)
    assert [(t["measure"], t["partner"]) for t in tags[:3]] == [
        ("trade_value", "all countries"), ("trade_value", "all countries"), ("net_weight", "all countries")]
    focused = [f for f in facts.values() if f.tags.get("focus") == "yes"]
    assert [f.tags["partner"] for f in focused] == ["United Arab Emirates"]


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
    seen = []
    facts, gaps = run(serve(payload, seen=seen))
    assert facts == {}
    assert len(gaps) == 1 and "2022 to 2025" in gaps[0]
    assert [r.url.params["period"] for r in seen] == ["2025", "2024", "2023", "2022"]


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


RATE_LIMITED = {"statusCode": 429, "message": "Rate limit is exceeded. Try again in 2 seconds."}


def busy_then(handler, times=1, **response):
    """Comtrade's 429 for the first `times` requests, then `handler`."""
    calls = []

    def wrapped(request):
        calls.append(request)
        if len(calls) <= times:
            return httpx.Response(429, **(response or {"json": RATE_LIMITED}))
        return handler(request)
    return wrapped, calls


def test_rate_limit_waits_as_asked_and_tries_again():
    handler, calls = busy_then(serve(FIXTURE))
    waits = []
    facts, gaps = run(handler, sleep=waits.append)
    assert facts and gaps == []
    assert waits == [2.0]
    assert len(calls) == 4  # 2025 twice, then 2024 and 2023


def test_rate_limit_honours_retry_after_header():
    handler, _ = busy_then(serve(FIXTURE), headers={"Retry-After": "3"}, text="")
    waits = []
    run(handler, sleep=waits.append)
    assert waits == [3.0]


def test_rate_limit_without_a_hint_backs_off():
    handler, _ = busy_then(serve(FIXTURE), times=3, text="slow down")
    waits = []
    facts, _ = run(handler, sleep=waits.append)
    assert facts and waits == [1.0, 2.0, 4.0]


def test_rate_limit_gives_up_after_the_retries():
    handler, calls = busy_then(serve(FIXTURE), times=99)
    waits = []
    with pytest.raises(FetchError, match="429"):
        run(handler, sleep=waits.append, retries=2)
    assert (len(calls), waits) == (3, [2.0, 2.0])


def test_long_wait_is_reported_not_waited_for():
    body = {"statusCode": 429, "message": "Out of call volume quota. Try again in 3600 seconds."}
    handler, calls = busy_then(serve(FIXTURE), json=body)
    waits = []
    with pytest.raises(FetchError, match="3600 seconds"):
        run(handler, sleep=waits.append)
    assert (len(calls), waits) == (1, [])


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
    assert all(str(r.url).startswith(PREVIEW_URL) for r in seen)
    assert all(KEY_HEADER not in r.headers for r in seen)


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
