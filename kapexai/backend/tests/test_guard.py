import json

import anthropic
import httpx2
import pytest

from app.guard import DECLINED_REASON, SYSTEM_PROMPT, ScopeGuard
from app.llm import DEFAULT_MODEL, FALLBACK_BETA, LLMError


@pytest.fixture(autouse=True)
def default_settings(monkeypatch):
    monkeypatch.delenv("KAPEXAI_GUARD_MODEL", raising=False)
    monkeypatch.delenv("KAPEXAI_GUARD_EFFORT", raising=False)


def reply(decision: dict | None, stop_reason: str = "end_turn", status: int = 200) -> dict:
    if status != 200:
        return {"type": "error", "error": {"type": "api_error", "message": "nope"}}
    content = [] if decision is None else [{"type": "text", "text": json.dumps(decision)}]
    return {"id": "msg_test", "type": "message", "role": "assistant", "model": DEFAULT_MODEL,
            "content": content, "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 5}}


def guard(*bodies, status: int = 200, seen: list | None = None) -> ScopeGuard:
    queue = list(bodies)

    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(request)
        return httpx2.Response(status, json=queue.pop(0))

    client = anthropic.Anthropic(api_key="test-key", max_retries=0,
                                 http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    return ScopeGuard(client)


def test_in_scope():
    decision = guard(reply({"in_scope": True, "reason": ""})).check("export mangoes to Dubai")
    assert decision.in_scope


def test_out_of_scope_keeps_the_models_reason():
    decision = guard(reply({"in_scope": False, "reason": "I can help with business plans."})).check("a poem")
    assert (decision.in_scope, decision.reason) == (False, "I can help with business plans.")


def test_out_of_scope_without_reason_gets_default():
    decision = guard(reply({"in_scope": False, "reason": "  "})).check("a poem")
    assert decision.reason == DECLINED_REASON


def test_refusal_counts_as_out_of_scope():
    decision = guard(reply(None, stop_reason="refusal")).check("smuggle something")
    assert (decision.in_scope, decision.reason) == (False, DECLINED_REASON)


def test_request_shape():
    seen = []
    guard(reply({"in_scope": True, "reason": ""}), seen=seen).check("export mangoes")
    (request,) = seen
    assert FALLBACK_BETA in request.headers["anthropic-beta"]
    body = json.loads(request.content)
    assert body["model"] == DEFAULT_MODEL
    assert body["output_config"]["effort"] == "low"
    assert body["system"] == SYSTEM_PROMPT
    assert body["messages"][0]["content"] == "<request>\nexport mangoes\n</request>"


def test_same_query_is_checked_once():
    seen = []
    g = guard(reply({"in_scope": True, "reason": ""}), seen=seen)
    g.check("Export mangoes  to Dubai")
    g.check("export mangoes to dubai")  # same after spacing and case are normalised
    assert len(seen) == 1


def test_different_queries_are_checked_separately():
    seen = []
    g = guard(reply({"in_scope": True, "reason": ""}), reply({"in_scope": False, "reason": "No."}), seen=seen)
    assert g.check("export mangoes").in_scope
    assert not g.check("write a poem").in_scope
    assert len(seen) == 2


def test_api_failure_raises_and_is_not_cached():
    g = guard(reply(None, status=500), status=500)
    with pytest.raises(LLMError):
        g.check("export mangoes")
    assert g._cache == {}
