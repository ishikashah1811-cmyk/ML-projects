import pytest

from app.draft import DraftClaimGroup, DraftFramework, DraftStep, PlanDraft
from app.schemas import Fact
from app.verifier import DEFAULT_TITLE, VerificationError, problems, verify

# NOTE: all values below are made-up test data, not real trade figures.

FACTS = {
    "f1": Fact(id="f1", label="Test exports", value=50.0, unit="USD million", source_name="Test",
               url="https://example.com/a", data_period="2024", retrieved_at="2026-10-20T10:00:00Z"),
    "f2": Fact(id="f2", label="Test exports to UAE", value=20.0, unit="USD million",
               source_name="Test", url="https://example.com/b", data_period="2024",
               retrieved_at="2026-10-20T10:00:00Z"),
}


def step(id, description="Do the thing.", depends_on=(), title="Do it", kind="research"):
    return DraftStep(id=id, title=title, kind=kind, description=description, depends_on=list(depends_on))


def draft(steps=None, **kw):
    data = {
        "title": "Mango export path",
        "steps": steps if steps is not None else [
            step("s1", "Exports were {f1}, and {f2} went to the UAE."),
            step("s2", "Register as an exporter.", ["s1"], kind="legal"),
        ],
        "insufficient_data": [],
    }
    data.update(kw)
    return PlanDraft(**data)


def run(d=None, **kw):
    return verify(d or draft(), FACTS, query="export mangoes", **kw)


def reasons(report):
    return [i.reason for i in report.issues]


# ---------- problems() ----------

@pytest.mark.parametrize("text", [
    "Exports were {f1}.", "Start with a small trial shipment.", "Get three quotes from forwarders.",
    "Aim for B2B buyers.", "Sell D2C on Instagram (b2c too).", "B2B पोर्टल पर खरीदार खोजें।",
])
def test_clean_text_has_no_problems(text):
    assert problems(text, FACTS) == []


@pytest.mark.parametrize("text", [
    "Exports were 50 million dollars.", "Margins are around 20%.", "Duty is five percent.",
    "The market is worth two billion.", "Budget a few lakh rupees.", "Costs run in the crores.",
    "Reach 2B buyers.", "Use B2B2C partners.", "Aim for B2B buyers in 5 cities.", "Sell on 4G-ready apps.",
])
def test_typed_numbers_are_caught(text):
    assert any("number not backed" in r for r in problems(text, FACTS))


@pytest.mark.parametrize("text, kind, words", [
    ("Udyam registration often takes a few weeks.", "time", "a few weeks"),
    ("The certificate is issued within a day.", "time", "within a day"),
    ("Your IEC is valid for ten years.", "time", "ten years"),
    ("Expect two to three working days for clearance.", "time", "two to three working days"),
    ("It takes about a month to get approval.", "time", "takes about a month"),
    ("You can apply free of cost on the portal.", "price", "free of cost"),
    ("Udyam registration is free.", "price", "is free"),
    ("Mangoes enter the UAE duty-free.", "price", "duty-free"),
    ("The board charges a nominal fee.", "price", "nominal fee"),
    ("There are no fees to apply.", "price", "no fees"),
    ("Customs clearance usually happens within hours.", "time", "within hours"),
    ("The RCMC is issued the same day you apply.", "time", "issued the same day"),
    ("You can get the IEC overnight.", "time", "get the IEC overnight"),
    ("Your registration is approved within days.", "time", "approved within days"),
    ("Fresh mangoes attract no customs duty in the UAE.", "price", "no customs duty"),
    ("The GST rate on fresh mangoes is nil.", "price", "nil"),
    ("The IEC is cheap to get.", "price", "is cheap"),
    ("IEC costs five hundred rupees.", "number", "hundred"),
    ("Penalties can reach ten times the unpaid duty.", "number", "ten times the"),
    ("Air freight costs twice as much as sea freight.", "number", "twice as"),
])
def test_times_and_prices_in_words_are_caught(text, kind, words):
    assert problems(text, FACTS) == [f"{kind} not backed by a fact ('{words}')"]


@pytest.mark.parametrize("text", [
    "Get three quotes from forwarders.", "Plan your first week of deliveries.",
    "Ship within days of harvest.", "Use the India-UAE free trade agreement.",
    "Offer a free sample to new buyers.", "Feel free to ask the board.", "Apply well before the season.",
    "Keep your costs low.", "Check the current fee on the DGFT website.",
    "Reply to buyer enquiries the same day.", "File a nil return if you had no sales that month.",
    "Call the importer three times before you give up.", "Get fruit to Dubai within days of picking.",
    "Choose affordable packaging.",
])
def test_instructions_without_a_time_or_price_pass(text):
    assert problems(text, FACTS) == []


def test_a_year_is_backed_by_a_cited_figure_for_that_year():
    year = FACTS["f1"].data_period
    assert problems(f"Exports were {{f1}} in {year}.", FACTS) == []
    other = str(int(year) - 1)
    assert problems(f"Exports were {{f1}} in {other}.", FACTS) == [f"number not backed by a fact ('{other[0]}')"]
    assert problems(f"Exports grew in {year}.", FACTS)  # no figure cited: nothing backs it


@pytest.mark.parametrize("text, words", [
    ("An IEC is mandatory for any export from India.", "mandatory for any"),
    ("It is required for all imports.", "required for all"),
    ("These IDs are needed for any export activity.", "needed for any"),
    ("All food exporters must register with APEDA.", "All food exporters must"),
    ("Every business needs GST registration.", "Every business needs"),
    ("No exporter can ship without an RCMC.", "No exporter can"),
    ("You always need a letter of credit to export.", "always need"),
    ("Mangoes must be given hot-water treatment before export to all countries.",
     "must be given hot-water treatment before export to all countries"),
])
def test_rules_stated_for_every_case_are_caught(text, words):
    assert problems(text, FACTS) == [
        f"a rule stated for every case ('{words}'): rules have exceptions, so say who needs it"]


@pytest.mark.parametrize("text", [
    "You need an IEC to export goods from India.", "Get all the documents your buyer needs.",
    "List all costs for each tiffin.", "Check whether your product needs BIS certification.",
    "You must label each carton.", "Always check the rules for your product.",
])
def test_rules_for_this_business_pass(text):
    assert problems(text, FACTS) == []


def test_unknown_fact_is_caught():
    assert problems("Exports were {f9}.", FACTS) == ["unknown fact f9"]


@pytest.mark.parametrize("text", ["Exports were {F1}.", "Exports were { f1 }.", "Exports were {f1."])
def test_malformed_placeholders_are_caught(text):
    assert problems(text, FACTS)


def test_placeholder_digits_do_not_count_as_typed_numbers():
    assert problems("{f1} then {f2}.", FACTS) == []


def test_placeholders_can_be_forbidden():
    assert problems("Exports of {f1}", FACTS, placeholders_allowed=False)


# ---------- steps ----------

def test_clean_draft_passes_unchanged():
    plan, report = run()
    assert report.clean
    assert plan.title == "Mango export path"
    assert [s.id for s in plan.steps] == ["s1", "s2"]
    assert plan.steps[1].depends_on == ["s1"]
    assert plan.facts == FACTS
    assert plan.render(plan.steps[0].description).startswith("Exports were 50 USD million (2024)")


def test_sentence_with_typed_number_is_dropped_rest_kept():
    plan, report = run(draft([step("s1", "Exports were {f1}. Margins are about 30%. Talk to buyers.")]))
    assert plan.steps[0].description == "Exports were {f1}. Talk to buyers."
    assert report.issues[0].text == "Margins are about 30%."


def test_sentence_with_unknown_fact_is_dropped():
    plan, report = run(draft([step("s1", "Duty is {f7}. Check the tariff schedule.")]))
    assert plan.steps[0].description == "Check the tariff schedule."
    assert reasons(report) == ["unknown fact f7"]


def test_step_with_no_surviving_sentence_is_dropped_and_dependents_relinked():
    steps = [
        step("s1", "Research the market."),
        step("s2", "Freight costs about 2 dollars a kilo.", ["s1"]),
        step("s3", "Book a shipment.", ["s2"]),
    ]
    plan, report = run(draft(steps))
    assert [s.id for s in plan.steps] == ["s1", "s3"]
    assert plan.steps[1].depends_on == ["s1"]  # inherited through the dropped s2
    assert "step dropped" in reasons(report)[-1]


def test_chain_of_dropped_steps_is_looked_through():
    steps = [
        step("s1", "Research."),
        step("s2", "Costs 5.", ["s1"]),
        step("s3", "Costs 6.", ["s2"]),
        step("s4", "Ship.", ["s3"]),
    ]
    plan, _ = run(draft(steps))
    assert plan.steps[-1].depends_on == ["s1"]


def test_all_steps_dropped_raises():
    with pytest.raises(VerificationError) as exc:
        run(draft([step("s1", "Exports were 50 million.")]))
    assert exc.value.report.issues


def test_step_title_with_data_falls_back_by_kind():
    plan, report = run(draft([step("s1", "Get quotes.", title="Get 3 quotes", kind="logistics")]))
    assert plan.steps[0].title == "Logistics"
    assert not report.clean


def test_step_title_with_placeholder_falls_back():
    plan, _ = run(draft([step("s1", "Exports were {f1}.", title="Exports of {f1}")]))
    assert plan.steps[0].title == "Research"


@pytest.mark.parametrize(
    "raw,clean", [("S1", "s1"), ("Step 1", "step_1"), ("get-iec", "get_iec"), ("!!", "s1")]
)
def test_step_ids_are_cleaned(raw, clean):
    plan, _ = run(draft([step(raw)]))
    assert plan.steps[0].id == clean


def test_dependencies_follow_cleaned_ids():
    plan, report = run(draft([step("Step 1"), step("Step 2", depends_on=["Step 1"])]))
    assert plan.steps[1].depends_on == ["step_1"]


def test_dependency_written_in_other_case_still_resolves():
    plan, _ = run(draft([step("S1"), step("S2", depends_on=["s1"])]))
    assert plan.steps[1].depends_on == ["s1"]


def test_duplicate_ids_are_made_unique():
    plan, _ = run(draft([step("s1"), step("s1")]))
    assert [s.id for s in plan.steps] == ["s1", "s1_2"]


def test_unknown_and_self_dependencies_removed():
    plan, report = run(draft([step("s1", depends_on=["s1"]), step("s2", depends_on=["ghost", "s1"])]))
    assert plan.steps[0].depends_on == []
    assert plan.steps[1].depends_on == ["s1"]
    assert sorted(reasons(report)) == ["dependency on itself removed", "dependency on unknown step removed"]


def test_cycle_is_broken_at_the_forward_edge():
    # s1 -> s3 -> s2 -> s1. Only s1 -> s3 points forward in the list.
    steps = [step("s1", depends_on=["s3"]), step("s2", depends_on=["s1"]), step("s3", depends_on=["s2"])]
    plan, report = run(draft(steps))
    assert [s.depends_on for s in plan.steps] == [[], ["s1"], ["s2"]]
    assert reasons(report) == ["circular dependency removed"]


def test_two_separate_cycles_are_both_broken():
    steps = [step("a", depends_on=["b"]), step("b", depends_on=["a"]),
             step("c", depends_on=["d"]), step("d", depends_on=["c"])]
    plan, report = run(draft(steps))
    assert [s.depends_on for s in plan.steps] == [[], ["a"], [], ["c"]]


def test_legit_forward_dependency_without_cycle_is_kept():
    plan, report = run(draft([step("s1", depends_on=["s2"]), step("s2")]))
    assert plan.steps[0].depends_on == ["s2"]
    assert report.clean


# ---------- plan title and insufficient data ----------

def test_plan_title_with_number_falls_back():
    plan, _ = run(draft(title="Export 500 tonnes"))
    assert plan.title == DEFAULT_TITLE


def test_code_gaps_kept_as_is_and_model_gaps_checked():
    gaps = ["UN Comtrade figures for 2022 to 2025"]  # code-made, may contain years
    d = draft(insufficient_data=["Freight rates to Dubai", "Duty of 10% on arrival", "{f1} breakdown",
                                 "freight rates to dubai", "  "])
    plan, report = run(d, gaps=gaps)
    assert plan.insufficient_data == ["UN Comtrade figures for 2022 to 2025", "Freight rates to Dubai"]
    assert len(report.issues) == 2


# ---------- frameworks ----------

def fw(groups, title="SWOT for mango exports", framework="swot"):
    return DraftFramework(framework=framework, title=title,
                          groups=[DraftClaimGroup(heading=h, claims=c) for h, c in groups])


def test_framework_claims_are_checked_one_by_one():
    d = draft(frameworks=[fw([("Strengths", ["Big base: {f1}.", "Grew 12% last year."])])])
    plan, report = run(d)
    (section,) = plan.frameworks
    assert [c.text for c in section.groups[0].claims] == ["Big base: {f1}."]
    assert section.title == "SWOT for mango exports"
    assert len(report.issues) == 1


def test_empty_groups_and_frameworks_are_dropped():
    d = draft(frameworks=[
        fw([("Strengths", ["Grew 12%."]), ("Weaknesses", ["Short shelf life."])]),
        fw([("Rivalry", ["About 5 big rivals in the market."])], framework="porter"),
    ])
    plan, _ = run(d)
    assert [f.framework for f in plan.frameworks] == ["swot"]
    assert [g.heading for g in plan.frameworks[0].groups] == ["Weaknesses"]


def test_bad_heading_drops_group_and_bad_title_falls_back():
    d = draft(frameworks=[fw([("Top 3 threats", ["Rivals are strong."]), ("Threats", ["Pests."])],
                             title="Porter's 5 forces", framework="porter")])
    plan, _ = run(d)
    assert plan.frameworks[0].title == "Porter's Five Forces"
    assert [g.heading for g in plan.frameworks[0].groups] == ["Threats"]


def test_lost_lists_what_the_user_will_not_see_but_not_repairs():
    steps = [step("s1", "Exports were {f1}. Expect 3 weeks of paperwork.", title="Step 1 of 5"),
             step("s2", "Apply under ISO 22000.", ["s1"])]
    plan, report = run(draft(steps))
    assert [i.text for i in report.lost] == ["Expect 3 weeks of paperwork.", "Apply under ISO 22000.",
                                             "Do it"]  # two sentences, then the step they emptied
    assert len(report.issues) > len(report.lost)  # the title fallback is a repair, not a loss
    assert [s.id for s in plan.steps] == ["s1"]


def test_summary_is_checked_sentence_by_sentence():
    plan, report = run(draft(summary="The UAE bought {f2}. That is about 40% of the total."))
    assert plan.summary == "The UAE bought {f2}."
    assert [i.where for i in report.lost] == ["summary"]


def test_first_action_and_done_when_are_checked_but_never_drop_the_step():
    s = step("s1", "Exports were {f1}.")
    s.first_action, s.done_when = "Call 3 importers.", "Orders exceed {f2}."
    plan, report = run(draft([s]))
    (kept,) = plan.steps
    assert (kept.first_action, kept.done_when) == ("", "Orders exceed {f2}.")
    assert [i.where for i in report.lost] == ["step 's1' first action"]


def test_needs_drop_data_placeholders_and_repeats():
    s = step("s1")
    s.needs = ["Phytosanitary certificate", "Form 10", "Budget of {f1}", "phytosanitary certificate", " "]
    plan, report = run(draft([s]))
    assert plan.steps[0].needs == ["Phytosanitary certificate"]
    assert [i.text for i in report.lost] == ["Form 10", "Budget of {f1}"]


# ---------- assessment ----------

def assessment(verdict="promising", headline="Worth it: the UAE took {f2}.", reasons=(), risks=()):
    return {"verdict": verdict, "headline": headline, "reasons": list(reasons), "risks": list(risks)}


def test_assessment_is_kept_when_it_cites_a_fact():
    a = assessment(reasons=["Exports reached {f1}.", "The paperwork is standard."],
                   risks=["Fruit spoils fast."])
    plan, report = run(draft(assessment=a))
    assert plan.assessment.verdict == "promising"
    assert plan.assessment.headline == "Worth it: the UAE took {f2}."
    assert plan.assessment.reasons == ["Exports reached {f1}.", "The paperwork is standard."]
    assert plan.assessment.risks == ["Fruit spoils fast."]
    assert plan.assessment.fact_ids == ["f2", "f1"]
    assert report.clean


def test_no_assessment_is_fine():
    plan, report = run()
    assert plan.assessment is None and report.clean


def test_assessment_sentences_with_typed_numbers_or_unknown_facts_are_dropped():
    a = assessment(reasons=["Margins are 30%.", "Exports reached {f1}.", "See {f9}."],
                   risks=["Prices fell by half.", "Duties are 5 percent."])
    plan, report = run(draft(assessment=a))
    assert plan.assessment.reasons == ["Exports reached {f1}."]
    assert plan.assessment.risks == ["Prices fell by half."]  # small numbers in words are allowed
    assert {i.where for i in report.lost} == {"assessment reason", "assessment risk"}


def test_a_call_that_cites_no_fact_is_dropped():
    # "Promising" from general knowledge is exactly what KapexAI must not show.
    a = assessment(headline="Very promising: everyone loves mangoes.", reasons=["The Gulf is rich."])
    plan, report = run(draft(assessment=a))
    assert plan.assessment is None
    (issue,) = report.lost
    assert issue.where == "assessment" and "cites no fact" in issue.reason


def test_a_call_whose_only_fact_was_dropped_is_dropped():
    a = assessment(headline="Promising: margins are 40%.", reasons=["Buyers like brass ornaments."])
    plan, report = run(draft(assessment=a))
    assert plan.assessment is None
    assert [i.where for i in report.lost] == ["assessment headline", "assessment"]


def test_unclear_needs_no_fact():
    a = assessment(verdict="unclear", headline="We cannot judge this from trade data.",
                   reasons=["Services have no customs code."], risks=["Clients may pay late."])
    plan, _ = verify(draft(assessment=a, steps=[step("s1", "Talk to clients.")]), {}, query="agency")
    assert plan.assessment.verdict == "unclear"
    assert plan.assessment.reasons == ["Services have no customs code."]


def test_assessment_with_nothing_left_is_dropped():
    a = assessment(verdict="unclear", headline="It has 3 parts.", reasons=["Costs are 50 lakh."])
    plan, report = run(draft(assessment=a))
    assert plan.assessment is None
    assert "no headline or reason survived" in report.lost[-1].reason


@pytest.mark.parametrize("direction, kept", [("local", True), ("national", True), ("export", False),
                                             ("import", False)])
def test_only_trade_calls_must_cite_a_fact(direction, kept):
    a = assessment(headline="Promising if you price it right: home-made papad sells well.",
                   reasons=["Housing societies buy snacks in bulk."])
    plan, _ = verify(draft(assessment=a, steps=[step("s1", "Get your food licence.")]), {}, query="papad",
                     direction=direction)
    assert (plan.assessment is not None) == kept and plan.direction == direction
    assert ("customs" in plan.disclaimers[0]) == (direction in ("export", "import"))
