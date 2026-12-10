import pytest

from app.figures import misdescribed, named_partners
from app.schemas import Fact
from app.verifier import problems

# NOTE: made-up test values.


def fact(id, partner, flow="export", period="2025", value=10e6):
    return Fact(id=id, label=f"Value of India's {flow}s to {partner}", value=value, unit="USD",
                source_name="Test", url="https://example.com", data_period=period,
                retrieved_at="2026-12-10T10:00:00Z",
                tags={"measure": "trade_value", "reporter": "India", "flow": flow,
                      "product": "080450", "partner": partner})


EXPORTS = {
    "f1": fact("f1", "all countries"),
    "f2": fact("f2", "all countries", period="2024", value=9e6),
    "f4": fact("f4", "USA"),
    "f5": fact("f5", "United Arab Emirates"),
}
IMPORTS = {"f1": fact("f1", "Viet Nam", flow="import"), "f2": fact("f2", "all countries", flow="import")}


@pytest.mark.parametrize("text", [
    "India's exports to the USA were {f4}.",
    "The USA is the biggest buyer, at {f4}, ahead of the UAE at {f5}.",
    "The UAE ({f5}) is close behind America.",
    "Exports to the United Arab Emirates were {f5}, so importers there know Indian mangoes.",
    "Your target market took {f5}.",
    "Indian exports to all countries were {f1}.",
    "Talk to us before you ship {f4} worth to the USA.",  # "us" is not the US
])
def test_figures_told_as_they_are_pass(text):
    assert problems(text, EXPORTS) == []


@pytest.mark.parametrize("text, reason", [
    ("The USA imported {f4} of Indian mangoes.",
     "says 'imported', but the figures it cites are India's exports, as India reports them"),
    ("UAE importers bought {f5}.",
     "says 'importers', but the figures it cites are India's exports, as India reports them"),
    ("Dubai buyers took {f4}.", "names United Arab Emirates, but the figures it cites are for USA"),
    ("The UK is your best bet, at {f5}.", None),  # no UK figure in the plan: not judged
])
def test_figures_told_wrongly_are_caught(text, reason):
    assert problems(text, EXPORTS) == ([reason] if reason else [])


@pytest.mark.parametrize("text", ["India exported {f5} to the UAE last year.",
                                  "This year exports reached {f1}."])
def test_a_year_relative_to_today_is_caught(text):
    [reason] = problems(text, EXPORTS)
    assert "but each figure shows its own year" in reason


def test_a_relative_year_without_a_figure_is_advice():
    assert problems("Plan this year's shipments before the season.", EXPORTS) == []


def test_imports_told_as_the_suppliers_exports_are_caught():
    assert problems("Viet Nam exported {f1} of cashews to India.", IMPORTS) == [
        "says 'exported', but the figures it cites are India's imports, as India reports them"]
    assert problems("India imported {f1} of cashews from Vietnam.", IMPORTS) == []


def test_untagged_facts_are_not_judged():
    plain = {k: f.model_copy(update={"tags": {}}) for k, f in EXPORTS.items()}
    assert misdescribed("Dubai imported", ["f4"], plain) is None


def test_country_names_and_their_other_names():
    partners = {"USA", "United Arab Emirates", "United Kingdom", "Viet Nam"}
    assert named_partners("Sell to the U.S. and Britain", partners) == {"USA", "United Kingdom"}
    assert named_partners("Ask us about Vietnamese buyers", partners) == {"Viet Nam"}
    assert named_partners("A warehouse in Abu Dhabi", partners) == {"United Arab Emirates"}
