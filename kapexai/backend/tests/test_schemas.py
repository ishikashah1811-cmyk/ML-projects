import json
import math

import pytest
from pydantic import ValidationError

from app.schemas import DEFAULT_DISCLAIMER, Claim, Fact, Plan, extract_fact_ids, short_number

# NOTE: all values below are made-up test data, not real trade figures.


def make_fact(**overrides) -> dict:
    data = {
        "id": "f1",
        "label": "Test export value",
        "value": 123.45,
        "unit": "USD million",
        "source_name": "Test Source",
        "url": "https://example.com/data",
        "data_period": "2024",
        "retrieved_at": "2026-10-20T10:00:00Z",
    }
    data.update(overrides)
    return data


def make_plan(**overrides) -> dict:
    data = {
        "query": "I want to start a mango export business",
        "title": "Mango export path",
        "steps": [
            {"id": "s1", "title": "Research market", "kind": "research",
             "description": "Exports were {f1}."},
            {"id": "s2", "title": "Get IEC", "kind": "legal",
             "description": "Register for an importer-exporter code.", "depends_on": ["s1"]},
        ],
        "frameworks": [
            {"framework": "swot", "title": "SWOT", "groups": [
                {"heading": "Strengths", "claims": [{"text": "Large base: {f1}."}]},
            ]},
        ],
        "facts": {"f1": make_fact()},
    }
    data.update(overrides)
    return data


# ---------- Fact ----------

def test_valid_fact_round_trips_through_json():
    fact = Fact.model_validate(make_fact())
    again = Fact.model_validate_json(fact.model_dump_json())
    assert again == fact


def test_numeric_string_is_coerced_to_float():
    assert Fact.model_validate(make_fact(value="42.5")).value == 42.5


@pytest.mark.parametrize("bad", ["N/A", "lots", "", None])
def test_non_numeric_value_rejected(bad):
    with pytest.raises(ValidationError):
        Fact.model_validate(make_fact(value=bad))


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_nan_and_inf_rejected(bad):
    with pytest.raises(ValidationError):
        Fact.model_validate(make_fact(value=bad))


@pytest.mark.parametrize("bad", ["not a url", "ftp://example.com", "", "example.com"])
def test_bad_url_rejected(bad):
    with pytest.raises(ValidationError):
        Fact.model_validate(make_fact(url=bad))


@pytest.mark.parametrize("field", ["source_name", "unit", "label", "data_period"])
def test_empty_required_text_rejected(field):
    with pytest.raises(ValidationError):
        Fact.model_validate(make_fact(**{field: "   "}))


@pytest.mark.parametrize("bad", ["F1", "has space", "", "f-1"])
def test_bad_id_rejected(bad):
    with pytest.raises(ValidationError):
        Fact.model_validate(make_fact(id=bad))


def test_missing_source_rejected():
    data = make_fact()
    del data["source_name"]
    with pytest.raises(ValidationError):
        Fact.model_validate(data)


def test_whitespace_is_stripped():
    assert Fact.model_validate(make_fact(unit="  USD million  ")).unit == "USD million"


def test_negative_values_allowed():
    # growth rates can be negative
    assert Fact.model_validate(make_fact(value=-3.2, unit="%")).value == -3.2


@pytest.mark.parametrize(
    "value,expected",
    [(1234.5, "1,234.5 USD million (2024)"), (100, "100 USD million (2024)"),
     (0.05, "0.05 USD million (2024)"), (0, "0 USD million (2024)")],
)
def test_display_formatting(value, expected):
    assert Fact.model_validate(make_fact(value=value)).display() == expected


@pytest.mark.parametrize(
    "value,expected",
    # Same cases as frontend/tests/plan.test.ts ("shortNumber matches the backend's short_number()")
    [(27006969.36, "27 million"), (159477262.93, "159.5 million"), (1.2e9, "1.2 billion"),
     (2450000, "2.5 million"), (-27006969.36, "-27 million"), (999999, "999,999"),
     (999950000, "1 billion"), (1e12, "1 trillion"), (3.5e15, "3,500,000,000,000,000"),
     (2.675, "2.68")],
)
def test_short_number(value, expected):
    assert short_number(value) == expected


def test_display_is_short_and_exact_keeps_every_digit():
    fact = Fact.model_validate(make_fact(value=27006969.36, unit="USD"))
    assert fact.display() == "27 million USD (2024)"
    assert fact.exact() == "27,006,969.36 USD (2024)"


# ---------- placeholders ----------

def test_extract_fact_ids_dedupes_and_keeps_order():
    assert extract_fact_ids("{f2} then {f1} then {f2}") == ["f2", "f1"]


def test_claim_fact_ids_come_from_text():
    assert Claim(text="Duty is {f7}, volume {f3}.").fact_ids == ["f7", "f3"]


# ---------- Plan ----------

def test_valid_plan():
    plan = Plan.model_validate(make_plan())
    assert [s.id for s in plan.steps] == ["s1", "s2"]
    assert plan.steps[0].fact_ids == ["f1"]
    assert plan.disclaimers == [DEFAULT_DISCLAIMER]


def test_plan_round_trips_through_json():
    plan = Plan.model_validate(make_plan())
    again = Plan.model_validate_json(plan.model_dump_json())
    assert again == plan


def test_computed_fact_ids_appear_in_output_json():
    out = json.loads(Plan.model_validate(make_plan()).model_dump_json())
    assert out["steps"][0]["fact_ids"] == ["f1"]


def test_unknown_fact_in_step_rejected():
    plan = make_plan()
    plan["steps"][0]["description"] = "Exports were {f99}."
    with pytest.raises(ValidationError, match="f99"):
        Plan.model_validate(plan)


def test_unknown_fact_in_framework_rejected():
    plan = make_plan()
    plan["frameworks"][0]["groups"][0]["claims"][0]["text"] = "Big: {nope}."
    with pytest.raises(ValidationError, match="nope"):
        Plan.model_validate(plan)


def test_facts_key_must_match_fact_id():
    plan = make_plan(facts={"f1": make_fact(id="other")})
    with pytest.raises(ValidationError, match="does not match"):
        Plan.model_validate(plan)


def test_duplicate_step_ids_rejected():
    plan = make_plan()
    plan["steps"][1]["id"] = "s1"
    plan["steps"][1]["depends_on"] = []
    with pytest.raises(ValidationError, match="duplicate step ids"):
        Plan.model_validate(plan)


def test_unknown_dependency_rejected():
    plan = make_plan()
    plan["steps"][1]["depends_on"] = ["ghost"]
    with pytest.raises(ValidationError, match="ghost"):
        Plan.model_validate(plan)


def test_self_dependency_rejected():
    plan = make_plan()
    plan["steps"][0]["depends_on"] = ["s1"]
    with pytest.raises(ValidationError, match="itself"):
        Plan.model_validate(plan)


def test_circular_dependency_rejected():
    plan = make_plan()
    plan["steps"][0]["depends_on"] = ["s2"]  # s1 -> s2 -> s1
    with pytest.raises(ValidationError, match="circular"):
        Plan.model_validate(plan)


def test_invalid_step_kind_rejected():
    plan = make_plan()
    plan["steps"][0]["kind"] = "vibes"
    with pytest.raises(ValidationError):
        Plan.model_validate(plan)


def test_empty_steps_rejected():
    with pytest.raises(ValidationError):
        Plan.model_validate(make_plan(steps=[]))


def test_plan_without_facts_is_fine_if_nothing_is_referenced():
    plan = make_plan(frameworks=[], facts={})
    plan["steps"][0]["description"] = "Talk to local exporters."
    assert Plan.model_validate(plan).facts == {}


def test_insufficient_data_is_carried_through():
    plan = Plan.model_validate(make_plan(insufficient_data=["Freight rates to Dubai"]))
    assert plan.insufficient_data == ["Freight rates to Dubai"]


def test_render_swaps_placeholder_for_real_value():
    plan = Plan.model_validate(make_plan())
    assert plan.render(plan.steps[0].description) == "Exports were 123.45 USD million (2024)."


def test_render_leaves_text_without_placeholders_alone():
    plan = Plan.model_validate(make_plan())
    assert plan.render("No data here.") == "No data here."


# ---------- JSON schema (what we hand to the LLM as a tool schema) ----------

def test_plan_json_schema_is_serializable_and_lists_core_fields():
    schema = Plan.model_json_schema()
    json.dumps(schema)
    for field in ("query", "title", "steps", "frameworks", "facts"):
        assert field in schema["properties"]


def test_computed_fact_ids_not_in_schema_the_llm_sees():
    schema = Plan.model_json_schema()  # validation mode: what the LLM must produce
    assert "fact_ids" not in schema["$defs"]["Step"]["properties"]
    assert "fact_ids" not in schema["$defs"]["Claim"]["properties"]


@pytest.mark.parametrize("where", ["summary", "first_action", "done_when"])
def test_unknown_fact_in_new_text_fields_rejected(where):
    plan = make_plan()
    if where == "summary":
        plan["summary"] = "Exports were {f99}."
    else:
        plan["steps"][0][where] = "Exports were {f99}."
    with pytest.raises(ValidationError, match="f99"):
        Plan.model_validate(plan)


def test_new_fields_are_optional_and_step_facts_cover_them():
    plan = Plan.model_validate(make_plan())
    assert (plan.summary, plan.steps[1].first_action, plan.steps[1].needs) == ("", "", [])
    data = make_plan()
    data["steps"][1]["done_when"] = "Done once exports pass {f1}."
    assert Plan.model_validate(data).steps[1].fact_ids == ["f1"]


def test_unknown_fact_in_assessment_rejected():
    plan = make_plan()
    plan["assessment"] = {"verdict": "hard", "headline": "Small market: {gone}.", "reasons": [], "risks": []}
    with pytest.raises(ValidationError, match="gone"):
        Plan.model_validate(plan)


def test_plan_without_assessment_still_validates():
    # Plans from before assessments existed, and plans whose assessment was dropped.
    assert Plan.model_validate(make_plan()).assessment is None


def test_every_verdict_has_a_label():
    from typing import get_args

    from app.schemas import VERDICT_LABELS, Verdict
    assert list(VERDICT_LABELS) == list(get_args(Verdict))
