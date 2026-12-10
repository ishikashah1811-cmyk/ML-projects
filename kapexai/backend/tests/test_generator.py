import json

import anthropic
import httpx2
import pytest

from app.draft import PlanDraft
from app.generator import SYSTEM_PROMPT, ActionPathGenerator, build_prompt
from app.llm import (
    DEFAULT_MODEL,
    FALLBACK_BETA,
    BadOutputError,
    ClaudeLLM,
    LLMError,
    RefusalError,
)
from app.planner import build_intent
from app.reader import Reading
from app.schemas import Fact
from tests.fakes import REFERENCE

# NOTE: all values below are made-up test data, not real trade figures.

FACTS = {
    "f1": Fact(id="f1", label="Value of test exports to all countries", value=50000000.0, unit="USD",
               source_name="UN Comtrade", url="https://example.com/a", data_period="2024",
               retrieved_at="2026-10-20T10:00:00Z"),
}


def reading(**fields) -> Reading:
    base = {"in_scope": True, "reason": "", "direction": "export", "product": "",
            "home_country": "", "counterpart_country": ""}
    return Reading(**{**base, **fields})


INTENT = build_intent("I want to export mangoes to Dubai",
                      reading(product="fresh mangoes", counterpart_country="ARE"), REFERENCE)
DRAFT = {
    "title": "Mango exports to the UAE",
    "steps": [
        {"id": "s1", "title": "Size the market", "kind": "research",
         "description": "India exported {f1} of this product."},
        {"id": "s2", "title": "Get an exporter code", "kind": "legal",
         "description": "Register with the trade authority.", "depends_on": ["s1"]},
    ],
    "insufficient_data": ["Freight rates to Dubai"],
}


def message(text: str | None, stop_reason: str = "end_turn") -> dict:
    content = [] if text is None else [{"type": "text", "text": text}]
    return {"id": "msg_test", "type": "message", "role": "assistant", "model": DEFAULT_MODEL,
            "content": content, "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 20}}


def generator(body: dict, status: int = 200, seen: list | None = None, **kwargs) -> ActionPathGenerator:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(request)
        return httpx2.Response(status, json=body)

    client = anthropic.Anthropic(api_key="test-key", max_retries=0,
                                 http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    return ActionPathGenerator(ClaudeLLM(client), **kwargs)


def test_returns_parsed_draft():
    draft = generator(message(json.dumps(DRAFT))).generate(INTENT, FACTS, [])
    assert isinstance(draft, PlanDraft)
    assert [s.id for s in draft.steps] == ["s1", "s2"]
    assert draft.steps[1].depends_on == ["s1"]
    assert draft.frameworks == []


def test_request_shape():
    seen = []
    generator(message(json.dumps(DRAFT)), seen=seen).generate(INTENT, FACTS, ["Some gap"])
    (request,) = seen
    assert request.url.path == "/v1/messages"
    assert FALLBACK_BETA in request.headers["anthropic-beta"]
    body = json.loads(request.content)
    assert body["model"] == DEFAULT_MODEL
    assert body["fallbacks"] == "default"
    assert body["system"] == SYSTEM_PROMPT
    assert body["output_config"]["effort"] == "medium"
    schema = body["output_config"]["format"]
    assert schema["type"] == "json_schema"
    assert schema["schema"]["additionalProperties"] is False
    assert set(schema["schema"]["required"]) == {"title", "take", "take_why", "summary", "assessment", "steps",
                                                 "insufficient_data"}
    assessment = schema["schema"]["$defs"]["DraftAssessment"]
    assert set(assessment["required"]) == {"verdict", "headline", "reasons", "risks"}
    assert assessment["properties"]["verdict"]["enum"] == ["promising", "promising_if", "hard", "unclear"]
    assert "thinking" not in body  # always on for this model; effort is the control
    prompt = body["messages"][0]["content"]
    assert "{f1}: Value of test exports to all countries = 50 million USD (2024)" in prompt
    assert "Some gap" in prompt


def test_model_and_effort_can_be_set():
    seen = []
    generator(message(json.dumps(DRAFT)), seen=seen, model="claude-sonnet-5-5",
              effort="high").generate(INTENT, FACTS, [])
    body = json.loads(seen[0].content)
    assert (body["model"], body["output_config"]["effort"]) == ("claude-sonnet-5-5", "high")


def test_refusal_is_its_own_error_and_not_retryable():
    body = message(None, stop_reason="refusal")
    with pytest.raises(RefusalError) as exc:
        generator(body).generate(INTENT, FACTS, [])
    assert not isinstance(exc.value, BadOutputError)


def test_output_that_breaks_schema_is_a_bad_draft():
    with pytest.raises(BadOutputError):
        generator(message('{"title": "x"}')).generate(INTENT, FACTS, [])


def test_truncated_output_is_a_bad_draft():
    with pytest.raises(BadOutputError):
        generator(message(json.dumps(DRAFT)[:40], stop_reason="max_tokens")).generate(INTENT, FACTS, [])


def test_no_text_is_a_bad_draft():
    with pytest.raises(BadOutputError):
        generator(message(None)).generate(INTENT, FACTS, [])


@pytest.mark.parametrize("status", [401, 429, 500])
def test_api_errors_are_not_retryable(status):
    body = {"type": "error", "error": {"type": "api_error", "message": "nope"}}
    with pytest.raises(LLMError) as exc:
        generator(body, status=status).generate(INTENT, FACTS, [])
    assert not isinstance(exc.value, BadOutputError)


def test_prompt_without_facts_says_so():
    prompt = build_prompt(build_intent("export widgets", reading(product="widgets"), REFERENCE),
                          {}, ["Trade figures"])
    assert "(none:" in prompt
    assert "Product: not matched to a product code" in prompt


def test_prompt_carries_feedback_from_a_failed_attempt():
    prompt = build_prompt(INTENT, FACTS, [], feedback="no step survived")
    assert "<previous_attempt_problems>" in prompt and "no step survived" in prompt


def test_prompt_describes_intent():
    prompt = build_prompt(INTENT, FACTS, [])
    assert "Path: export (selling from India to other countries)" in prompt
    assert "User's business: based in India" in prompt
    assert "Target market: United Arab Emirates" in prompt
    assert "HS code 080450" in prompt


def test_a_local_prompt_has_no_trade_parts():
    intent = build_intent("papad business in my city",
                          reading(direction="local", product="lentil papad", city="Pune"), REFERENCE)
    prompt = build_prompt(intent, {}, [])
    assert "Path: local (selling in their own city or town in India)" in prompt
    assert "City or town: Pune" in prompt and "What they sell, in plain words: lentil papad" in prompt
    assert "HS code" not in prompt and "this path has no trade figures" in prompt
    # The rules for trade stay out: a local shop is not sent to DGFT.
    assert "<mistakes_to_avoid>" in prompt and "DGFT" not in prompt and "BIS" not in prompt


def test_a_trade_prompt_lists_the_trade_mistakes():
    prompt = build_prompt(INTENT, FACTS, [])
    assert "BIS certification is for goods sold or imported in India" in prompt
    assert "DGFT's current notifications" in prompt
