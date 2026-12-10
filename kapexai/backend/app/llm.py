"""The LLM behind the request reader and the plan generator: Claude, or a free alternative.

Every implementation answers with JSON matching a Pydantic model and turns every failure
into one of the errors below. Which one is used, and its model, comes from backend/.env.
"""

import json
import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, TypeVar

import anthropic
import httpx
import pydantic

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

T = TypeVar("T", bound=pydantic.BaseModel)


class LLMError(RuntimeError):
    """The model call failed. Retrying the same request will not help."""


class BadOutputError(LLMError):
    """The model answered, but the output was unusable. Worth one more try."""


class RefusalError(LLMError):
    """The model declined the request, after any fallback model also declined."""


class RateLimitError(LLMError):
    """The provider's usage limit is reached. `retry_after` is in seconds, when the provider says."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def parse_structured(
    client: anthropic.Anthropic,
    *,
    model: str,
    effort: str,
    max_tokens: int,
    system: str,
    prompt: str,
    output_format: type[T],
) -> T:
    try:
        response = client.beta.messages.parse(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_format=output_format,
            output_config={"effort": effort},
            # If a safety classifier declines, retry server-side on the recommended model.
            fallbacks="default",
            betas=[FALLBACK_BETA],
        )
    except pydantic.ValidationError as e:
        raise BadOutputError(f"model output did not match the expected schema: {e}") from e
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        raise LLMError(f"Claude API rejected the credentials: {e.message}") from e
    except anthropic.RateLimitError as e:
        raise RateLimitError("Claude API rate limit reached, try again shortly",
                             _retry_after(e.response)) from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"Claude API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMError("could not reach the Claude API") from e
    except TypeError as e:
        # Raised by the SDK when no API key, auth token or profile is configured.
        raise LLMError(f"Claude API is not configured: {e}") from e

    if response.stop_reason == "refusal":
        raise RefusalError("the model declined this request")
    if response.stop_reason == "max_tokens":
        raise BadOutputError("the model ran out of output tokens before finishing")
    if response.parsed_output is None:
        raise BadOutputError("the model returned no output")
    return response.parsed_output


class LLM(Protocol):
    """Anything that can answer with JSON matching a Pydantic model."""

    def parse(self, *, model: str, effort: str, max_tokens: int, system: str, prompt: str,
              output_format: type[T]) -> T: ...


class ClaudeLLM:
    """Claude through the Anthropic SDK. Paid: needs credits on the API account."""

    def __init__(self, client: anthropic.Anthropic | None = None) -> None:
        self.client = client or anthropic.Anthropic()

    def parse(self, *, model: str, effort: str, max_tokens: int, system: str, prompt: str,
              output_format: type[T]) -> T:
        return parse_structured(self.client, model=model, effort=effort, max_tokens=max_tokens,
                                system=system, prompt=prompt, output_format=output_format)


JSON_INSTRUCTIONS = (
    "Reply with one JSON object and nothing else: no Markdown, no explanation. "
    "It must match this JSON Schema:"
)
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def _reason(response: httpx.Response) -> str:
    try:
        error = response.json().get("error")
        if isinstance(error, dict) and error.get("message"):
            return str(error["message"])
        if isinstance(error, str):
            return error
    except (ValueError, AttributeError):
        pass
    return " ".join(response.text.split())[:300] or "no details given"


log = logging.getLogger(__name__)
_RETRY_IN = re.compile(r"try again in (?:(\d+)m)?(\d+(?:\.\d+)?)s\b", re.IGNORECASE)


def _retry_after(response: httpx.Response) -> float | None:
    """Seconds a 429 asks us to wait: the Retry-After header, or "Please try again in 7.5s"."""
    try:
        return float(response.headers.get("Retry-After", ""))
    except ValueError:
        pass
    if m := _RETRY_IN.search(response.text):
        return int(m.group(1) or 0) * 60 + float(m.group(2))
    return None


class OpenAICompatibleLLM:
    """Any OpenAI-compatible chat API, such as Groq's free tier or Ollama on your own computer.

    Uses JSON mode with the schema in the system prompt, and validates the reply with
    Pydantic. `effort` is a Claude setting and is ignored here.
    """

    def __init__(self, base_url: str | None, api_key: str | None = None, *,
                 client: httpx.Client | None = None, temperature: float = 0.2,
                 retries: int = 4, max_wait: float = 60,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        """`retries` and `max_wait` (seconds) cover free tiers' per-minute limits: a plan written
        twice and then a question can stay over the limit for a few tries. A longer wait, such
        as a daily limit, is reported instead."""
        self.base_url = (base_url or "").strip().rstrip("/")
        self.api_key = (api_key or "").strip() or None
        self.client = client or httpx.Client(timeout=180)
        self.temperature = temperature
        self.retries = retries
        self.max_wait = max_wait
        self.sleep = sleep

    def parse(self, *, model: str, effort: str, max_tokens: int, system: str, prompt: str,
              output_format: type[T]) -> T:
        if not self.base_url:
            raise LLMError("KAPEXAI_LLM_BASE_URL is not set in backend/.env")
        if not model:
            raise LLMError("KAPEXAI_MODEL is not set in backend/.env")
        schema = json.dumps(output_format.model_json_schema())
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": f"{system}\n\n{JSON_INSTRUCTIONS}\n{schema}"},
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": max_tokens,
            "temperature": self.temperature,
        }
        response = self._post(body)
        for _ in range(self.retries):
            wait = _retry_after(response) if response.status_code == 429 else None
            if wait is None or wait > self.max_wait:
                break
            log.warning("the LLM API's per-minute limit was reached; waiting %g seconds", wait)
            self.sleep(wait)
            response = self._post(body)

        status = response.status_code
        if status in (401, 403):
            raise LLMError(f"the LLM API rejected the key ({status}): {_reason(response)}")
        if status == 429:
            raise RateLimitError(f"the LLM API's rate limit was reached ({_reason(response)})",
                                 _retry_after(response))
        if status == 400 and "json_validate_failed" in response.text:
            raise BadOutputError(f"the model did not write valid JSON: {_reason(response)}")
        if status >= 400:
            raise LLMError(f"LLM API error {status}: {_reason(response)}")

        try:
            choice = response.json()["choices"][0]
            text = choice["message"]["content"] or ""
            finish = choice.get("finish_reason")
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise BadOutputError("the LLM API returned an unexpected response") from e
        if finish == "content_filter":
            raise RefusalError("the model declined this request")
        if finish == "length":
            raise BadOutputError("the model ran out of output tokens before finishing")
        if m := _FENCE.match(text):
            text = m.group(1)
        try:
            return output_format.model_validate_json(text)
        except pydantic.ValidationError as e:
            raise BadOutputError(f"model output did not match the expected schema: {e}") from e

    def _post(self, body: dict) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            return self.client.post(f"{self.base_url}/chat/completions", json=body, headers=headers)
        except httpx.HTTPError as e:
            raise LLMError(f"could not reach the LLM API at {self.base_url}: {e}") from e


class UnconfiguredLLM:
    """Stands in when the settings are wrong, so the error shows up on use, with the fix."""

    def __init__(self, message: str) -> None:
        self.message = message

    def parse(self, **kwargs):
        raise LLMError(self.message)


@dataclass(frozen=True)
class LLMSettings:
    llm: LLM
    plan_model: str
    plan_effort: str
    plan_max_tokens: int
    reader_model: str
    reader_effort: str
    reader_max_tokens: int


def settings_from_env() -> LLMSettings:
    """Which LLM to use and how, from backend/.env (see .env.example).

    KAPEXAI_LLM_PROVIDER is `anthropic` (Claude, the default) or `openai_compatible` (Groq,
    Ollama and others, which need KAPEXAI_LLM_BASE_URL, KAPEXAI_LLM_API_KEY and KAPEXAI_MODEL).
    """
    env = os.environ.get
    provider = (env("KAPEXAI_LLM_PROVIDER") or "anthropic").strip().lower()
    if provider == "anthropic":
        llm, default_model, plan_tokens, reader_tokens = ClaudeLLM(), DEFAULT_MODEL, 16000, 4000
    elif provider == "openai_compatible":
        llm = OpenAICompatibleLLM(env("KAPEXAI_LLM_BASE_URL"), env("KAPEXAI_LLM_API_KEY"))
        # Free tiers count the requested maximum against their per-minute limits: ask for less,
        # but leave the reader room for models that think before they answer (gpt-oss).
        default_model, plan_tokens, reader_tokens = "", 4096, 2048
    else:
        llm = UnconfiguredLLM(
            f"KAPEXAI_LLM_PROVIDER is '{provider}'; use 'anthropic' or 'openai_compatible'")
        default_model, plan_tokens, reader_tokens = "", 4096, 2048
    plan_model = env("KAPEXAI_MODEL") or default_model
    return LLMSettings(
        llm=llm,
        plan_model=plan_model,
        plan_effort=env("KAPEXAI_EFFORT") or "medium",
        plan_max_tokens=int(env("KAPEXAI_MAX_TOKENS") or plan_tokens),
        reader_model=env("KAPEXAI_READER_MODEL") or plan_model,
        reader_effort=env("KAPEXAI_READER_EFFORT") or "low",
        reader_max_tokens=int(env("KAPEXAI_READER_MAX_TOKENS") or reader_tokens),
    )
