import os

from app import settings


def test_env_file_fills_missing_variables_but_shell_wins(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("KAPEXAI_TEST_A=from_file\nKAPEXAI_TEST_B=from_file\n")
    monkeypatch.setattr(settings, "ENV_FILE", env_file)
    monkeypatch.setattr(os, "environ", {"KAPEXAI_TEST_B": "from_shell"})

    settings.load_env()

    assert os.environ["KAPEXAI_TEST_A"] == "from_file"
    assert os.environ["KAPEXAI_TEST_B"] == "from_shell"


def test_missing_env_file_is_fine(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ENV_FILE", tmp_path / "nope.env")
    settings.load_env()
