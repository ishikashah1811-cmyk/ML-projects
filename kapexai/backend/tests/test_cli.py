import io
import sys

import pytest

from app import cli
from app.llm import LLMError
from app.planner import PRODUCT_GAP
from app.reference import ReferenceUnavailable
from tests.fakes import FakeReader, StaticReference, good_draft, pipeline


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No real Comtrade, no real Claude, no developer .env."""
    monkeypatch.setattr(cli, "load_env", lambda: None)
    monkeypatch.setattr(cli, "ReferenceStore", StaticReference)


def use(monkeypatch, *outcomes, **kwargs):
    p, fetcher, gen, reader = pipeline(*outcomes, **kwargs)
    built = []

    def fake_default_pipeline(*, use_llm=True):
        built.append(use_llm)
        if not use_llm:
            p.reader = None
        return p

    monkeypatch.setattr(cli, "default_pipeline", fake_default_pipeline)
    return built, fetcher, gen


def test_check_data_shows_lookups(capsys):
    assert cli.main(["--check-data"]) == 0
    out = capsys.readouterr().out
    assert "21 products" in out
    assert "'fresh mangoes' -> 080450" in out
    assert "ARE -> United Arab Emirates (Comtrade code 784)" in out


def test_check_data_reports_when_comtrade_is_unreachable(monkeypatch, capsys):
    monkeypatch.setattr(cli, "ReferenceStore", lambda: StaticReference(error=ReferenceUnavailable("down")))
    assert cli.main(["--check-data"]) == 1
    assert "error: down" in capsys.readouterr().err


def test_facts_only_never_builds_claude(monkeypatch, capsys):
    built, fetcher, gen = use(monkeypatch)
    assert cli.main(["--facts-only", "export mangoes to United Arab Emirates"]) == 0
    out = capsys.readouterr().out
    assert built == [False] and gen.calls == []
    assert "Target market: United Arab Emirates" in out
    assert "[f1] Test exports: 50 USD million (2024)" in out


def test_facts_only_shows_gaps_for_unknown_product(monkeypatch, capsys):
    use(monkeypatch)
    assert cli.main(["--facts-only", "export handmade widgets"]) == 0
    out = capsys.readouterr().out
    assert "No facts fetched." in out and PRODUCT_GAP in out


def test_answer_flags(monkeypatch, capsys):
    _, fetcher, _ = use(monkeypatch)
    assert cli.main(["--facts-only", "--product", "100630", "--market", "GBR", "export my goods"]) == 0
    assert (fetcher.calls[0].product.code, fetcher.calls[0].focus_partner.key) == ("100630", "GBR")


def test_unknown_answer_is_an_error(monkeypatch, capsys):
    use(monkeypatch)
    assert cli.main(["--facts-only", "--market", "ATL", "export mangoes"]) == 1
    assert "unknown country 'ATL'" in capsys.readouterr().err


def test_full_run_prints_rendered_plan(monkeypatch, capsys):
    built, *_ = use(monkeypatch, good_draft())
    assert cli.main(["export mangoes to United Arab Emirates"]) == 0
    out = capsys.readouterr().out
    assert built == [True]
    assert "Exports were 50 USD million (2024) [f1]." in out


def test_plan_shows_summary_first_action_done_when_and_needs(monkeypatch, capsys):
    draft = good_draft()
    draft.summary = "Exports were {f1}, so start small."
    draft.steps[0].first_action = "Call two importers."
    draft.steps[0].done_when = "You have a price."
    draft.steps[0].needs = ["Importer list", "Price sheet"]
    use(monkeypatch, draft)
    assert cli.main(["export mangoes to United Arab Emirates"]) == 0
    out = capsys.readouterr().out
    assert "Exports were 50 USD million (2024) [f1], so start small." in out
    assert "   First: Call two importers." in out
    assert "   Done when: You have a price." in out
    assert "   You'll need: Importer list; Price sheet" in out


def test_questions_lists_official_choices(monkeypatch, capsys):
    use(monkeypatch)
    assert cli.main(["--questions", "export basmati rice to United Kingdom"]) == 0
    out = capsys.readouterr().out
    assert "Status: needs_input" in out
    assert "Which of these is your product? (required, answer with --product)" in out
    assert "100630" in out


def test_questions_ask_the_path_first(monkeypatch, capsys):
    use(monkeypatch, reader=FakeReader(direction="unknown", product="papad"))
    assert cli.main(["--questions", "papad business"]) == 0
    out = capsys.readouterr().out
    assert "Where do you want to sell? (required, answer with --direction)" in out
    assert "local      In my city or town" in out


def test_out_of_scope_exits_non_zero(monkeypatch, capsys):
    use(monkeypatch, reader=FakeReader(in_scope=False, reason="We only plan businesses."))
    assert cli.main(["write me a poem"]) == 1
    assert "Out of scope: We only plan businesses." in capsys.readouterr().err


def test_generator_failure_exits_non_zero(monkeypatch, capsys):
    use(monkeypatch, LLMError("no key"))
    assert cli.main(["export mangoes"]) == 1
    assert "error: no key" in capsys.readouterr().err


def test_query_is_required_unless_checking_data(capsys):
    with pytest.raises(SystemExit):
        cli.main([])


def test_facts_only_lists_close_products_to_pick_from(monkeypatch, capsys):
    use(monkeypatch)
    assert cli.main(["--facts-only", "export basmati rice to United Kingdom"]) == 0
    out = capsys.readouterr().out
    assert "Several products fit. Pick one with --product CODE:" in out
    assert "  100630  Cereals; rice, semi-milled or wholly milled" in out


HYPHENATED = good_draft("Get a pre\u2011export inspection; exports were {f1}.")  # non-breaking hyphen


def test_output_file_is_utf8(monkeypatch, capsys, tmp_path):
    use(monkeypatch, HYPHENATED)
    target = tmp_path / "plan.txt"
    assert cli.main(["-o", str(target), "export mangoes to United Arab Emirates"]) == 0
    assert "pre\u2011export" in target.read_text(encoding="utf-8")
    assert f"Saved to {target}" in capsys.readouterr().out


def test_a_narrow_console_encoding_never_crashes(monkeypatch):
    use(monkeypatch, HYPHENATED)
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="cp1252"))  # Windows, redirected
    assert cli.main(["export mangoes to United Arab Emirates"]) == 0
    sys.stdout.flush()
    assert b"pre?export" in raw.getvalue()
