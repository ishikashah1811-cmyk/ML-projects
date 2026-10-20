import pytest

from app import cli
from app.llm import LLMError
from app.pipeline import PlanPipeline
from app.planner import PRODUCT_GAP
from tests.fakes import FakeFetcher, FakeGenerator, FakeGuard, good_draft


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No real Comtrade, no real Claude, no developer .env."""
    monkeypatch.setattr(cli, "ComtradeFetcher", FakeFetcher)
    monkeypatch.setattr(cli, "load_env", lambda: None)


def use(monkeypatch, *outcomes, guard=None):
    fetcher = FakeFetcher()
    monkeypatch.setattr(cli, "default_pipeline",
                        lambda: PlanPipeline(fetcher, FakeGenerator(*outcomes), guard=guard or FakeGuard()))
    return fetcher


def no_pipeline():
    raise AssertionError("--facts-only must not build the Claude pipeline")


def test_facts_only_prints_facts_without_claude(monkeypatch, capsys):
    monkeypatch.setattr(cli, "default_pipeline", no_pipeline)
    assert cli.main(["--facts-only", "export mangoes to Dubai"]) == 0
    out = capsys.readouterr().out
    assert "Target market: United Arab Emirates" in out
    assert "{f1} Test exports: 50 USD million (2024)" in out


def test_facts_only_shows_gaps_for_unknown_product(monkeypatch, capsys):
    monkeypatch.setattr(cli, "default_pipeline", no_pipeline)
    assert cli.main(["--facts-only", "export handmade widgets"]) == 0
    out = capsys.readouterr().out
    assert "No facts fetched." in out
    assert PRODUCT_GAP in out


def test_facts_only_uses_answer_flags(monkeypatch, capsys):
    monkeypatch.setattr(cli, "default_pipeline", no_pipeline)
    assert cli.main(["--facts-only", "--product", "rice", "--market", "uk", "export my goods"]) == 0
    out = capsys.readouterr().out
    assert "Product: milled rice" in out and "Target market: United Kingdom" in out


def test_full_run_prints_rendered_plan(monkeypatch, capsys):
    use(monkeypatch, good_draft())
    assert cli.main(["export mangoes to Dubai"]) == 0
    out = capsys.readouterr().out
    assert "Exports were 50 USD million (2024)." in out
    assert "{f1}" in out  # in the sources list, next to its value


def test_questions_lists_what_to_ask(monkeypatch, capsys):
    use(monkeypatch)
    assert cli.main(["--questions", "export handmade widgets"]) == 0
    out = capsys.readouterr().out
    assert "Status: needs_input" in out
    assert "Which product is this about? (required, answer with --product)" in out


def test_out_of_scope_exits_non_zero(monkeypatch, capsys):
    use(monkeypatch, guard=FakeGuard(in_scope=False, reason="We only plan businesses."))
    assert cli.main(["write me a poem"]) == 1
    assert "Out of scope: We only plan businesses." in capsys.readouterr().err


def test_generator_failure_exits_non_zero(monkeypatch, capsys):
    use(monkeypatch, LLMError("no key"))
    assert cli.main(["export mangoes"]) == 1
    assert "error: no key" in capsys.readouterr().err


def test_unknown_answer_is_rejected_by_argparse(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--product", "unobtainium", "export it"])
