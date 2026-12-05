import json

import anthropic
import httpx2
import pytest

from app.llm import DEFAULT_MODEL, FALLBACK_BETA, ClaudeLLM, LLMError
from app.reader import DECLINED_REASON, SYSTEM_PROMPT, LLMReader, RuleReader
from tests.fakes import REFERENCE

IN_SCOPE = {"in_scope": True, "reason": "", "direction": "export", "product": "fresh mangoes",
            "home_country": "", "counterpart_country": "ARE"}


def out_of_scope(reason: str) -> dict:
    return {"in_scope": False, "reason": reason, "direction": "unknown", "product": "",
            "home_country": "", "counterpart_country": ""}


def reply(reading: dict | None, stop_reason: str = "end_turn", status: int = 200) -> dict:
    if status != 200:
        return {"type": "error", "error": {"type": "api_error", "message": "nope"}}
    content = [] if reading is None else [{"type": "text", "text": json.dumps(reading)}]
    return {"id": "msg_test", "type": "message", "role": "assistant", "model": DEFAULT_MODEL,
            "content": content, "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 5}}


def reader(*bodies, status: int = 200, seen: list | None = None, **kwargs) -> LLMReader:
    queue = list(bodies)

    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(request)
        return httpx2.Response(status, json=queue.pop(0))

    client = anthropic.Anthropic(api_key="test-key", max_retries=0,
                                 http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    return LLMReader(ClaudeLLM(client), **kwargs)


# ---------- LLMReader, with Claude ----------

def test_reads_scope_product_and_countries():
    reading = reader(reply(IN_SCOPE)).read("export mangoes to Dubai")
    assert reading.in_scope
    assert (reading.direction, reading.product, reading.counterpart_country) == (
        "export", "fresh mangoes", "ARE")


def test_out_of_scope_keeps_the_models_reason():
    reading = reader(reply(out_of_scope("I can help with business plans."))).read("a poem")
    assert (reading.in_scope, reading.reason) == (False, "I can help with business plans.")


def test_out_of_scope_without_reason_gets_default():
    assert reader(reply(out_of_scope("  "))).read("a poem").reason == DECLINED_REASON


def test_refusal_counts_as_out_of_scope():
    reading = reader(reply(None, stop_reason="refusal")).read("smuggle something")
    assert (reading.in_scope, reading.reason) == (False, DECLINED_REASON)


def test_request_shape():
    seen = []
    reader(reply(IN_SCOPE), seen=seen).read("export mangoes")
    (request,) = seen
    assert FALLBACK_BETA in request.headers["anthropic-beta"]
    body = json.loads(request.content)
    assert body["model"] == DEFAULT_MODEL
    assert body["output_config"]["effort"] == "low"
    assert body["system"] == SYSTEM_PROMPT
    assert body["messages"][0]["content"] == "<request>\nexport mangoes\n</request>"
    assert set(body["output_config"]["format"]["schema"]["required"]) == {
        "in_scope", "reason", "direction", "product", "home_country", "counterpart_country"}


def test_model_and_effort_can_be_set():
    seen = []
    reader(reply(IN_SCOPE), seen=seen, model="claude-sonnet-5-5", effort="medium").read("export mangoes")
    body = json.loads(seen[0].content)
    assert (body["model"], body["output_config"]["effort"]) == ("claude-sonnet-5-5", "medium")


def test_same_query_is_read_once():
    seen = []
    r = reader(reply(IN_SCOPE), seen=seen)
    r.read("Export mangoes  to Dubai")
    r.read("export mangoes to dubai")  # same after spacing and case are normalised
    assert len(seen) == 1


def test_different_queries_are_read_separately():
    seen = []
    r = reader(reply(IN_SCOPE), reply(out_of_scope("No.")), seen=seen)
    assert r.read("export mangoes").in_scope
    assert not r.read("write a poem").in_scope
    assert len(seen) == 2


def test_api_failure_raises_and_is_not_cached():
    r = reader(reply(None, status=500), status=500)
    with pytest.raises(LLMError):
        r.read("export mangoes")
    assert r._cache == {}


# ---------- RuleReader (no LLM) ----------

def rule(query):
    return RuleReader(REFERENCE).read(query)


def test_rule_reader_export_from_and_to():
    reading = rule("export mangoes from Pakistan to the United Kingdom")
    assert (reading.direction, reading.home_country, reading.counterpart_country) == ("export", "PAK", "GBR")
    assert reading.product == "mangoes"


def test_rule_reader_import_into_and_from():
    reading = rule("import cashew nuts into the United Kingdom from Viet Nam")
    assert (reading.direction, reading.home_country, reading.counterpart_country) == ("import", "GBR", "VNM")
    assert reading.product == "cashew nuts"


def test_rule_reader_without_countries():
    reading = rule("how do I sell basmati rice abroad")
    assert (reading.home_country, reading.counterpart_country, reading.product) == ("", "", "basmati rice")


def test_rule_reader_keeps_request_words_out_of_the_product():
    assert rule("I want to start a trade business").product == ""


def test_rule_reader_is_always_in_scope():
    assert rule("write me a poem").in_scope


@pytest.mark.parametrize("query, path", [
    ("I want to open a papad business in my city", "local"),
    ("start a tiffin service from home", "local"),
    ("मेरे शहर में पापड़ का बिज़नेस शुरू करना है", "local"),
    ("sell handmade candles across India online", "national"),
    ("पूरे भारत में अचार बेचना है", "national"),
    ("export mangoes", "export"),
    ("sell basmati rice in Japan", "export"),  # a foreign market named
    ("आम का निर्यात करना है", "export"),
    ("import cashew nuts from Viet Nam", "import"),
    ("how do I start a pickle business", "unknown"),  # asked, not guessed
])
def test_rule_reader_finds_the_path(query, path):
    assert rule(query).direction == path


def test_rule_reader_product_without_path_words():
    assert rule("I want to open a papad business in my city").product == "papad"
    assert rule("sell handmade candles across India online").product == "handmade candles"
