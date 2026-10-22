"""Writes the LLM settings into backend/.env for you:

    python -m app.configure

Asks which LLM to use and for its key (typed hidden), then updates only those lines in
.env, creating it from .env.example if needed. Then it checks that the key works and the
model exists. The key is never printed.
"""

import getpass
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx
from dotenv import set_key

from app.settings import ENV_FILE


@dataclass(frozen=True)
class Option:
    label: str
    provider: str
    base_url: str | None
    model: str
    key_name: str | None
    """Which setting holds the key; None when no key is needed."""
    key_hint: str = ""


# Suggested starting points; the same values as in .env.example, and all can be changed later.
OPTIONS = {
    "1": Option("Groq, free tier (recommended)", "openai_compatible", "https://api.groq.com/openai/v1",
                "llama-3.3-70b-versatile", "KAPEXAI_LLM_API_KEY", "from https://console.groq.com/keys"),
    "2": Option("Ollama, free, runs on this computer", "openai_compatible", "http://localhost:11434/v1",
                "llama3.1", None),
    "3": Option("Claude, paid (needs API credits)", "anthropic", None, "claude-opus-5-5",
                "ANTHROPIC_API_KEY", "from https://platform.claude.com"),
}


def check(option: Option, key: str, model: str, client: httpx.Client) -> str:
    """One line on whether the key works and the model is offered. Never includes the key."""
    if option.base_url is None:
        return "Saved. Claude's key is checked on the first plan."
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        response = client.get(f"{option.base_url}/models", headers=headers)
    except httpx.HTTPError:
        return f"Could not reach {option.base_url}. Is it running, and are you online?"
    if response.status_code in (401, 403):
        return "The key was rejected. Check that you pasted all of it."
    if response.status_code >= 400:
        return f"Could not check the key (error {response.status_code}). Try a plan anyway."
    try:
        models = [m["id"] for m in response.json().get("data", []) if isinstance(m, dict) and "id" in m]
    except (ValueError, AttributeError):
        models = []
    if models and model not in models:
        return (f"The key works, but '{model}' is not offered. Run this again and pick one of: "
                + ", ".join(sorted(models)[:10]))
    return "The key works and the model is available. You're ready."


def main(
    argv: list[str] | None = None,
    *,
    ask: Callable[[str], str] = input,
    ask_secret: Callable[[str], str] = getpass.getpass,
    say: Callable[[str], None] = print,
    env_file: Path = ENV_FILE,
    client: httpx.Client | None = None,
) -> int:
    if not env_file.exists():
        example = env_file.with_name(".env.example")
        if example.exists():
            shutil.copy(example, env_file)
        else:
            env_file.touch()

    say("Which AI should KapexAI use?")
    for number, option in OPTIONS.items():
        say(f"  {number}) {option.label}")
    option = OPTIONS.get(ask("Choose 1, 2 or 3 [1]: ").strip() or "1")
    if option is None:
        say("Please run it again and type 1, 2 or 3.")
        return 2

    key = ""
    if option.key_name:
        key = ask_secret(f"Paste your key {option.key_hint} (it stays hidden), then press Enter: ").strip()
        if not key:
            say("No key entered, so nothing was changed.")
            return 1
    model = ask(f"Model [{option.model}]: ").strip() or option.model

    values = {"KAPEXAI_LLM_PROVIDER": option.provider, "KAPEXAI_MODEL": model}
    if option.base_url:
        values["KAPEXAI_LLM_BASE_URL"] = option.base_url
    if option.key_name:
        values[option.key_name] = key
    elif option.provider == "openai_compatible":
        values["KAPEXAI_LLM_API_KEY"] = ""
    for name, value in values.items():
        set_key(env_file, name, value, quote_mode="never")
    say(f"Saved to {env_file}.")

    say(check(option, key, model, client or httpx.Client(timeout=30)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
