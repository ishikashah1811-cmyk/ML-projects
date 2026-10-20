"""One structured Claude call, shared by the request reader and the plan generator.

Uses structured outputs (a Pydantic model as the output format), opts into server-side
refusal fallback, and turns every failure into one of the errors below.
"""

from typing import TypeVar

import anthropic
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
        raise LLMError("Claude API rate limit reached, try again shortly") from e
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
