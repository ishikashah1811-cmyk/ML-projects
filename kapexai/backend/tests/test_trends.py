import pytest

from app.generator import describe_changes
from app.schemas import Fact
from app.trends import changes, cited_directions, contradiction
from app.verifier import keep_sentences, problems, VerificationReport

# NOTE: made-up test values, shaped like the report a user got: the total fell from 2024 to 2025.

TAGS = {"measure": "trade_value", "reporter": "India", "flow": "export", "product": "071340"}


def fact(id, value, period, partner="all countries", **tags):
    return Fact(id=id, label=f"Exports to {partner}", value=value, unit="USD", source_name="Test",
                url="https://example.com", data_period=period, retrieved_at="2026-12-05T10:00:00Z",
                tags={**TAGS, "partner": partner, **tags})


FACTS = {
    "f1": fact("f1", 93.4e6, "2025"),
    "f2": fact("f2", 148.7e6, "2024"),
    "f4": fact("f4", 37.1e6, "2025", partner="Bangladesh", focus="yes"),
    "f9": fact("f9", 5.0e6, "2025", partner="Malaysia"),
    "f8": fact("f8", 4.0e6, "2024", partner="Malaysia"),
}


def test_the_reported_sentence_is_caught():
    text = ("India's export value of the lentil product rose from {f2} to {f1}, "
            "showing strong growth.")
    assert any("went down" in r for r in problems(text, FACTS))


@pytest.mark.parametrize("text", [
    "Total exports fell from {f2} to {f1}.",
    "Total exports went from {f2} to {f1}.",
    "Exports declined to {f1}.",
    "Bangladesh is the biggest buyer, at {f4}.",
    "Exports fell to {f1}, but sales to Malaysia rose from {f8} to {f9}.",  # both words, both ways
    "Set up your business before you approach buyers in Bangladesh, the biggest at {f4}.",
])
def test_matching_or_unjudged_sentences_are_kept(text):
    assert problems(text, FACTS) == []


@pytest.mark.parametrize("text, word", [
    ("Exports grew to {f1}.", "grew"),  # one period: compared with the year before
    ("Exports increased from {f2} to {f1}.", "increased"),
    ("Exports are up from {f2} to {f1}.", "up from"),
    ("Sales to Malaysia dropped from {f8} to {f9}.", "dropped"),
    ("निर्यात {f2} से बढ़कर {f1} हो गया।", "बढ"),
])
def test_wrong_direction_is_caught(text, word):
    assert any(f"'{word}'" in r for r in problems(text, FACTS))


@pytest.mark.parametrize("text, word", [
    # The data has Bangladesh for one year only: no figure shows a change.
    ("Bangladesh grew into the biggest buyer at {f4}.", "grew"),
    ("Demand in Bangladesh is rising, with imports of {f4}.", "rising"),
])
def test_a_change_claimed_for_a_one_year_figure_is_caught(text, word):
    assert problems(text, FACTS) == [
        f"says '{word}', but the data has only one year for the figures it cites"]


def test_a_wrong_sentence_is_dropped_and_the_rest_kept():
    report = VerificationReport()
    kept = keep_sentences("Exports rose from {f2} to {f1}. Bangladesh buys the most, at {f4}.",
                          FACTS, "summary", report)
    assert kept == "Bangladesh buys the most, at {f4}."
    assert report.lost and "went down" in report.lost[0].reason


def test_untagged_facts_are_never_judged():
    plain = {k: f.model_copy(update={"tags": {}}) for k, f in FACTS.items()}
    assert cited_directions(["f1", "f2"], plain) == set()
    assert contradiction("rose", ["f1", "f2"], plain) is None


def test_changes_pair_each_series_by_period():
    found = {(c.first.id, c.last.id, c.direction) for c in changes(FACTS)}
    assert found == {("f2", "f1", "down"), ("f8", "f9", "up")}


def test_the_prompt_states_each_direction():
    text = describe_changes(FACTS)
    assert "{f2} (2024) to {f1} (2025): fell by 37.2%" in text
    assert "{f8} (2024) to {f9} (2025): rose by 25.0%" in text


def test_build_prompt_carries_the_changes():
    from app.generator import SYSTEM_PROMPT, build_prompt
    from app.planner import Intent

    intent = Intent(query="sell lentils", direction="export", home=None, home_assumed=False, product=None,
                    counterpart=None)
    prompt = build_prompt(intent, FACTS, [])
    assert "<changes>" in prompt and "fell by 37.2%" in prompt
    assert '("rose from {f2} to {f1}")' not in SYSTEM_PROMPT
