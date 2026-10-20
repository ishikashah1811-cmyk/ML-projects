import pytest

from app import cli
from app.generator import LLMError
from app.planner import PRODUCT_GAP
from tests.fakes import FakeFetcher, FakeGenerator, good_draft


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No real Comtrade, no real Claude, no developer .env."""
    monkeypatch.setattr(cli, "ComtradeFetcher", FakeFetcher)
    monkeypatch.setattr(cli, "load_env", lambda: None)


def no_generator():
    raise AssertionError("--facts-only must not build a generator")


def test_facts_only_prints_facts_without_claude(monkeypatch, capsys):
    monkeypatch.setattr(cli, "ActionPathGenerator", no_generator)
    assert cli.main(["--facts-only", "export mangoes to Dubai"]) == 0
    out = capsys.readouterr().out
    assert "Target market: United Arab Emirates" in out
    assert "{f1} Test exports: 50 USD million (2024)" in out


def test_facts_only_shows_gaps_for_unknown_product(monkeypatch, capsys):
    monkeypatch.setattr(cli, "ActionPathGenerator", no_generator)
    assert cli.main(["--facts-only", "export handmade widgets"]) == 0
    out = capsys.readouterr().out
    assert "No facts fetched." in out
    assert PRODUCT_GAP in out


def test_full_run_prints_rendered_plan(monkeypatch, capsys):
    monkeypatch.setattr(cli, "ActionPathGenerator", lambda: FakeGenerator(good_draft()))
    assert cli.main(["export mangoes to Dubai"]) == 0
    out = capsys.readouterr().out
    assert "Exports were 50 USD million (2024)." in out
    assert "{f1}" in out  # in the sources list, next to its value


def test_generator_failure_exits_non_zero(monkeypatch, capsys):
    monkeypatch.setattr(cli, "ActionPathGenerator", lambda: FakeGenerator(LLMError("no key")))
    assert cli.main(["export mangoes"]) == 1
    assert "error: no key" in capsys.readouterr().err
