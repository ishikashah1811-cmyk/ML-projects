"""The checks for wrong advice (app/advice.py) and how the verifier repairs a sentence that
breaks a rule in one clause only."""

import pytest

from app.advice import Context, prompt_rules, wrong_advice
from app.draft import DraftAssessment, DraftStep, PlanDraft
from app.schemas import Fact
from app.verifier import VerificationReport, keep_sentences, problems, trimmed, verify

# NOTE: made-up test data, not real trade figures.
FACTS = {
    "f1": Fact(id="f1", label="India's exports of jute bags (HS 630510) to all countries", value=40.0,
               unit="USD million", source_name="Test", url="https://example.com/a", data_period="2025",
               retrieved_at="2026-10-20T10:00:00Z", tags={"product": "630510", "partner": "all countries"}),
    "f2": Fact(id="f2", label="India's exports of jute bags (HS 630510) to all countries", value=30.0,
               unit="USD million", source_name="Test", url="https://example.com/b", data_period="2024",
               retrieved_at="2026-10-20T10:00:00Z", tags={"product": "630510", "partner": "all countries"}),
}
EXPORT = Context(direction="export")


def step(id, description, first_action="", title="Do it", kind="legal"):
    return DraftStep(id=id, title=title, kind=kind, description=description, first_action=first_action)


def plan(*steps, direction="export", services=False, **kw):
    data = {"title": "Jute bags to Germany", "steps": list(steps) or [step("s1", "Find buyers.")],
            "insufficient_data": []}
    data.update(kw)
    return verify(PlanDraft(**data), FACTS, query="export jute bags", direction=direction, services=services)


def keep(text, context=EXPORT):
    report = VerificationReport()
    return keep_sentences(text, FACTS, "test", report, context=context), report


# ---------- wrong_advice ----------

def test_bis_counts_only_in_an_export_plan():
    text = "Get BIS certification for your helmets."
    assert wrong_advice(text, EXPORT)
    assert wrong_advice(text, Context(direction="import")) is None
    assert wrong_advice(text, Context(direction="national")) is None
    assert wrong_advice("BIS certification does not apply to exports.", EXPORT) is None


def test_iec_for_services():
    assert wrong_advice("You need an IEC to export services.")
    assert wrong_advice("An IEC is mandatory.", Context(direction="export", services=True))
    assert wrong_advice("An IEC is mandatory.") is None  # goods: true for most exporters
    assert wrong_advice("You need an IEC only if you claim Foreign Trade Policy benefits for services.") is None
    assert wrong_advice("You need an IEC to export goods, not services.") is None


@pytest.mark.parametrize("text", [
    "There is no export ban on onions right now.",
    "Onion exports are not restricted.",
    "Rice is freely exportable.",
    "You are free to export onions.",
    "The ban was lifted, so you can ship.",
])
def test_a_trade_called_free_of_bans(text):
    assert "DGFT" in wrong_advice(text)


@pytest.mark.parametrize("text", [
    "Check that no export ban applies to onions before you sign.",
    "Confirm on the DGFT site whether onion exports are restricted.",
])
def test_checking_for_a_ban_is_fine(text):
    assert wrong_advice(text) is None


def test_demand_needs_a_figure():
    assert wrong_advice("There is steady demand for papad in Indore.")
    assert wrong_advice("There is steady demand for papad in Indore.", cites_fact=True) is None
    assert wrong_advice("Test whether there is demand for papad in Indore.") is None


def test_a_market_size_needs_figures_the_plan_has():
    text = "There is a sizable online market for Banarasi sarees."
    assert wrong_advice(text, Context(direction="national"))
    assert wrong_advice(text, Context(direction="export")) is None  # the take, backed by the figures
    assert wrong_advice("Check whether there is a large market for sarees online.",
                        Context(direction="national")) is None


def test_a_reason_for_a_change():
    assert wrong_advice("Imports fell, which signals weaker demand.")
    assert wrong_advice("Exports rose, so plan your stock.") is None
    assert wrong_advice("Strong competition keeps prices low.") is None  # no change in the figures


# ---------- problems: codes and digits ----------

def test_the_product_code_may_be_written():
    assert problems("Write HS code 630510 on the invoice.", FACTS) == []
    assert problems("Write HS code 630590 on the invoice.", FACTS)
    assert problems("Write HS code 630510 on the invoice.", {})


def test_a_code_spelled_out_is_still_a_number():
    assert "six three zero" in problems("Use HS code six three zero five one zero.", FACTS)[0]
    assert problems("Get one or two quotes.", FACTS) == []


# ---------- trimming a clause ----------

@pytest.mark.parametrize(("text", "kept"), [
    ("Apply for an IEC, which is mandatory for any export from India.", "Apply for an IEC."),
    ("Apply for an IEC from DGFT; it is required for any importer in India.", "Apply for an IEC from DGFT."),
    ("Apply for an IEC, the mandatory registration for any Indian exporter, needed for customs clearance.",
     "Apply for an IEC."),
    ("Exports rose from {f2} to {f1}, showing rising global demand.", "Exports rose from {f2} to {f1}."),
    ("Get the IEC, which usually takes about two weeks.", "Get the IEC."),
])
def test_a_bad_clause_is_cut_and_the_rest_kept(text, kept):
    out, report = keep(text)
    assert out == kept
    assert not report.lost
    assert report.issues[0].reason.startswith("clause removed")


@pytest.mark.parametrize("text", [
    # A condition changes what the rest says: the whole sentence goes.
    "You can export onions, but only at the minimum export price of four hundred dollars.",
    # What is left would not be a sentence.
    "Indian jute bags, which are mandatory for any shop in Germany, sell well.",
    # The rule is broken in the main clause.
    "An IEC is mandatory for any export from India.",
    # The clause cites the figure that the rest rests on.
    "Germany buys a lot of these bags, which are mandatory for any shop there ({f1}).",
])
def test_no_cut_when_it_would_change_the_meaning(text):
    out, report = keep(text)
    assert out == ""
    assert report.lost


def test_trimmed_returns_none_when_no_head_passes():
    assert trimmed("BIS certification is needed, which you can get online.", lambda t: "BIS" not in t) is None


# ---------- steps and headlines ----------

def test_a_step_that_loses_its_description_is_told_by_its_first_action():
    p, report = plan(step("s1", "An IEC is mandatory for any export from India.",
                          first_action="Apply for an IEC on the DGFT website.", title="Get your IEC"))
    [s] = p.steps
    assert (s.title, s.description, s.first_action) == ("Get your IEC", "Apply for an IEC on the DGFT website.", "")
    assert "description replaced by the step's first action" in [i.reason for i in report.issues]


def test_a_step_with_nothing_left_is_still_dropped():
    p, _ = plan(step("s1", "Find buyers."),
                step("s2", "Get BIS certification for export.", first_action="Contact BIS."))
    assert [s.id for s in p.steps] == ["s1"]


def test_bis_in_an_import_plan_stays():
    p, _ = plan(step("s1", "Check whether your panels need BIS certification."), direction="import")
    assert p.steps[0].description == "Check whether your panels need BIS certification."


def test_a_service_plan_drops_iec_called_required():
    p, report = plan(step("s1", "Find clients."), step("s2", "An IEC is required for you.",
                                                       first_action="Read the DGFT page on IEC."),
                     services=True)
    assert p.steps[1].description == "Read the DGFT page on IEC."
    assert any("Foreign Trade Policy" in i.reason for i in report.issues)


@pytest.mark.parametrize(("verdict", "headline", "shown"), [
    ("promising_if", "Promising_if – exports were {f1}, if you find a buyer.",
     "Exports were {f1}, if you find a buyer."),
    ("promising_if", "Promising_if you can find a buyer: exports were {f1}.",
     "Promising if you can find a buyer: exports were {f1}."),
    ("unclear", "Unclear: we need the duty rate first.", "We need the duty rate first."),
])
def test_the_verdict_code_name_is_taken_out_of_the_headline(verdict, headline, shown):
    a = DraftAssessment(verdict=verdict, headline=headline, reasons=[], risks=[])
    p, _ = plan(assessment=a)
    assert p.assessment.headline == shown


# ---------- the rules in the prompts ----------

def test_a_local_plan_is_not_told_about_export_rules():
    local = prompt_rules("local")
    assert "demand" in local
    assert "DGFT" not in local and "BIS" not in local and "EEFC" not in local


def test_trade_plans_get_the_rules_for_their_path():
    assert "EEFC" in prompt_rules("export") and "DGFT" in prompt_rules("export")
    assert "EEFC" not in prompt_rules("import") and "DGFT" in prompt_rules("import")

