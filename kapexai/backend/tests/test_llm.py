import json

import httpx
import pytest

from app.draft import PlanDraft
from app.generator import ActionPathGenerator
from app.llm import (
    JSON_INSTRUCTIONS,
    BadOutputError,
    ClaudeLLM,
    LLMError,
    OpenAICompatibleLLM,
    RateLimitError,
    RefusalError,
    UnconfiguredLLM,
    settings_from_env,
)
from app.planner import build_intent
from app.reader import LLMReader, Reading
from tests.fakes import REFERENCE

BASE = "https://free.example/openai/v1"
READING = {"in_scope": True, "reason": "", "direction": "export", "product": "fresh mangoes",
           "home_country": "IND", "counterpart_country": "ARE"}
DRAFT = {"title": "Mango exports", "insufficient_data": [],
         "steps": [{"id": "s1", "title": "Size the market", "kind": "research",
                    "description": "Exports were {f1}."}]}


def completion(content: str | None, finish: str = "stop") -> dict:
    return {"id": "chatcmpl-1", "object": "chat.completion", "model": "free-model",
            "choices": [{"index": 0, "finish_reason": finish,
                         "message": {"role": "assistant", "content": content}}]}


def llm(body, status=200, seen=None, api_key="test-key", base_url=BASE) -> OpenAICompatibleLLM:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if isinstance(body, dict):
            return httpx.Response(status, json=body)
        return httpx.Response(status, text=body)

    return OpenAICompatibleLLM(base_url, api_key, client=httpx.Client(transport=httpx.MockTransport(handler)))


def replies(*responses: httpx.Response, waits: list, **kwargs) -> OpenAICompatibleLLM:
    """Answers with `responses` in order; records waits instead of sleeping."""
    queue = list(responses)
    return OpenAICompatibleLLM(BASE, "k", sleep=waits.append, **kwargs,
                               client=httpx.Client(transport=httpx.MockTransport(lambda r: queue.pop(0))))


def groq_limit(message: str, **headers) -> httpx.Response:
    body = {"error": {"message": f"Rate limit reached on tokens per minute (TPM). {message}",
                      "type": "tokens", "code": "rate_limit_exceeded"}}
    return httpx.Response(429, json=body, headers=headers)


OK = httpx.Response(200, json=completion(json.dumps(READING)))


def ask(model: OpenAICompatibleLLM, output_format=Reading, name="free-model"):
    return model.parse(model=name, effort="low", max_tokens=1024, system="You read requests.",
                       prompt="<request>export mangoes</request>", output_format=output_format)


# ---------- OpenAICompatibleLLM ----------

def test_parses_json_reply():
    reading = ask(llm(completion(json.dumps(READING))))
    assert (reading.product, reading.counterpart_country) == ("fresh mangoes", "ARE")


def test_request_shape():
    seen = []
    ask(llm(completion(json.dumps(READING)), seen=seen))
    (request,) = seen
    assert str(request.url) == f"{BASE}/chat/completions"
    assert request.headers["Authorization"] == "Bearer test-key"
    body = json.loads(request.content)
    assert body["model"] == "free-model"
    assert body["response_format"] == {"type": "json_object"}
    assert body["max_tokens"] == 1024
    system, user = body["messages"]
    assert system["role"] == "system" and JSON_INSTRUCTIONS in system["content"]
    assert '"counterpart_country"' in system["content"]  # the schema is in the prompt
    assert user == {"role": "user", "content": "<request>export mangoes</request>"}


def test_no_key_sends_no_authorization_header():
    seen = []
    ask(llm(completion(json.dumps(READING)), seen=seen, api_key=""))
    assert "Authorization" not in seen[0].headers


def test_markdown_fences_are_removed():
    reading = ask(llm(completion("```json\n" + json.dumps(READING) + "\n```")))
    assert reading.in_scope


@pytest.mark.parametrize("content", ["not json", '{"in_scope": true}', "", None])
def test_bad_output_is_retryable(content):
    with pytest.raises(BadOutputError):
        ask(llm(completion(content)))


def test_cut_off_output_is_retryable():
    with pytest.raises(BadOutputError, match="ran out of output tokens"):
        ask(llm(completion('{"in_scope": tr', finish="length")))


def test_groq_json_validation_failure_is_retryable():
    body = {"error": {"message": "Failed to generate JSON", "code": "json_validate_failed"}}
    with pytest.raises(BadOutputError):
        ask(llm(body, status=400))


def test_content_filter_is_a_refusal():
    with pytest.raises(RefusalError):
        ask(llm(completion("", finish="content_filter")))


@pytest.mark.parametrize("status,words", [(401, "rejected the key"), (403, "rejected the key"),
                                          (429, "rate limit"), (500, "error 500"), (413, "error 413")])
def test_api_errors_are_not_retryable_and_say_why(status, words):
    with pytest.raises(LLMError, match=words) as exc:
        ask(llm({"error": {"message": "server says why"}}, status=status))
    assert not isinstance(exc.value, BadOutputError)
    assert "server says why" in str(exc.value)


def test_rate_limit_waits_as_asked_and_sends_again():
    waits = []
    reading = ask(replies(groq_limit("Please try again in 7.5s."), OK, waits=waits))
    assert reading.in_scope and waits == [7.5]


def test_rate_limit_prefers_the_retry_after_header():
    waits = []
    ask(replies(groq_limit("Please try again in 7.5s.", **{"retry-after": "8"}), OK, waits=waits))
    assert waits == [8.0]


def test_rate_limit_in_minutes_and_seconds():
    waits = []
    ask(replies(groq_limit("Please try again in 1m2.5s."), OK, waits=waits, max_wait=100))
    assert waits == [62.5]


def test_long_rate_limit_is_reported_not_waited_for():
    waits = []
    with pytest.raises(RateLimitError, match="7m32.4s") as exc:
        ask(replies(groq_limit("Please try again in 7m32.4s."), OK, waits=waits))
    assert waits == [] and exc.value.retry_after == 452.4


def test_rate_limit_gives_up_after_the_retries():
    waits = []
    limit = groq_limit("Please try again in 2s.")
    with pytest.raises(LLMError, match="rate limit"):
        ask(replies(limit, limit, limit, OK, waits=waits, retries=2))
    assert waits == [2.0, 2.0]


def test_unreachable_server():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)
    model = OpenAICompatibleLLM(BASE, "k", client=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(LLMError, match="could not reach"):
        ask(model)


def test_missing_settings_say_what_to_set():
    with pytest.raises(LLMError, match="KAPEXAI_LLM_BASE_URL"):
        ask(llm(completion("{}"), base_url=""))
    with pytest.raises(LLMError, match="KAPEXAI_MODEL"):
        ask(llm(completion("{}")), name="")


# ---------- the real generator and reader over a free provider ----------

def test_plan_generator_works_over_openai_compatible():
    intent = build_intent("export mangoes", Reading(**READING), REFERENCE)
    gen = ActionPathGenerator(llm(completion(json.dumps(DRAFT))), model="free-model", max_tokens=4096)
    draft = gen.generate(intent, {}, [])
    assert isinstance(draft, PlanDraft) and draft.steps[0].description == "Exports were {f1}."


def test_reader_works_over_openai_compatible():
    reader = LLMReader(llm(completion(json.dumps(READING))), model="free-model", max_tokens=1024)
    assert reader.read("export mangoes to Dubai").counterpart_country == "ARE"


def test_reader_treats_content_filter_as_out_of_scope():
    reader = LLMReader(llm(completion("", finish="content_filter")), model="free-model")
    assert not reader.read("smuggle something").in_scope


# ---------- settings ----------

SETTINGS_VARS = ["KAPEXAI_LLM_PROVIDER", "KAPEXAI_LLM_BASE_URL", "KAPEXAI_LLM_API_KEY", "KAPEXAI_MODEL",
                 "KAPEXAI_EFFORT", "KAPEXAI_MAX_TOKENS", "KAPEXAI_READER_MODEL", "KAPEXAI_READER_EFFORT",
                 "KAPEXAI_READER_MAX_TOKENS"]


@pytest.fixture
def env(monkeypatch):
    for name in SETTINGS_VARS:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_default_is_claude(env):
    s = settings_from_env()
    assert isinstance(s.llm, ClaudeLLM)
    assert (s.plan_model, s.reader_model) == ("claude-opus-5-5", "claude-opus-5-5")
    assert (s.plan_effort, s.reader_effort) == ("medium", "low")
    assert (s.plan_max_tokens, s.reader_max_tokens) == (16000, 4000)


def test_free_provider_from_env(env):
    env.setenv("KAPEXAI_LLM_PROVIDER", "openai_compatible")
    env.setenv("KAPEXAI_LLM_BASE_URL", "https://api.groq.com/openai/v1/")
    env.setenv("KAPEXAI_LLM_API_KEY", "gsk-test")
    env.setenv("KAPEXAI_MODEL", "some-free-model")
    s = settings_from_env()
    assert isinstance(s.llm, OpenAICompatibleLLM)
    assert (s.llm.base_url, s.llm.api_key) == ("https://api.groq.com/openai/v1", "gsk-test")
    assert (s.plan_model, s.reader_model) == ("some-free-model", "some-free-model")
    assert (s.plan_max_tokens, s.reader_max_tokens) == (4096, 2048)  # free tiers count these


def test_reader_model_and_limits_can_differ(env):
    env.setenv("KAPEXAI_LLM_PROVIDER", "openai_compatible")
    env.setenv("KAPEXAI_MODEL", "big")
    env.setenv("KAPEXAI_READER_MODEL", "small")
    env.setenv("KAPEXAI_MAX_TOKENS", "3000")
    s = settings_from_env()
    assert (s.plan_model, s.reader_model, s.plan_max_tokens) == ("big", "small", 3000)


def test_free_provider_without_model_fails_on_use_with_the_fix(env):
    env.setenv("KAPEXAI_LLM_PROVIDER", "openai_compatible")
    env.setenv("KAPEXAI_LLM_BASE_URL", BASE)
    s = settings_from_env()
    with pytest.raises(LLMError, match="KAPEXAI_MODEL"):
        s.llm.parse(model=s.plan_model, effort="low", max_tokens=10, system="", prompt="",
                    output_format=Reading)


def test_unknown_provider_fails_on_use_with_the_fix(env):
    env.setenv("KAPEXAI_LLM_PROVIDER", "magic")
    s = settings_from_env()
    assert isinstance(s.llm, UnconfiguredLLM)
    with pytest.raises(LLMError, match="openai_compatible"):
        s.llm.parse(model="", effort="", max_tokens=1, system="", prompt="", output_format=Reading)
