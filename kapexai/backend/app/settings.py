"""Loads backend/.env into the environment.

Called by the entry points (CLI, API), never on import, so tests do not pick up a
developer's local settings. Variables already set in the shell win over the file.
"""

from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def load_env() -> None:
    load_dotenv(ENV_FILE)
