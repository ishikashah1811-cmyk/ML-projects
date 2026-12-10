import pytest

from app.intake import PRODUCT_QUESTION, questions_for
from app.llm import BadOutputError, LLMError, RateLimitError, RefusalError
from app.planner import Answers, build_intent
from app.products import (
    CHOOSE_PROMPT,
    MAX_PICKS,
    CodePicks,
    LLMProductFinder,
    SearchTerms,
    shortlist,
)
from app.reader import Reading
from app.reference import Product, ProductMatch, ReferenceData
from tests.fakes import REFERENCE, FakeReader, StaticReference, pipeline

# NOTE: a few real official descriptions (HS 2022), cut short; no trade figures.
CRAFTS = [
    Product("740721", "Copper; bars, rods and profiles, of copper-zinc base alloys (brass)"),
    Product("740821", "Copper; wire, of copper-zinc base alloys (brass)"),
    Product("830621", "Statuettes and other ornaments; of base metal plated with precious metal"),
    Product("830629", "Statuettes and other ornaments; of base metal other than plated with precious metal"),
    Product("442011", "Wood; statuettes and other ornaments, of tropical wood"),
    Product("392640", "Plastics; statuettes and other ornamental articles"),
    Product("711311", "Jewellery; of silver, whether or not plated or clad with other precious metal"),
    Product("711319", "Jewellery; of precious metal (excluding silver)"),
]
REF = ReferenceData([*REFERENCE.products, *CRAFTS], REFERENCE.reporters, REFERENCE.partners)
STATUE_TERMS = SearchTerms(terms=["statuettes and other ornaments of base metal"])


class ScriptedLLM:
    """Returns (or raises) the given outcomes in order and records each call."""

    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), []

    def parse(self, *, system, prompt, output_format, **kwargs):
        self.calls.append({"system": system, "prompt": prompt, "format": output_format})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        assert isinstance(outcome, output_format)
        return outcome


def picks(*codes):
    return CodePicks(codes=list(codes))


def find(text, *outcomes):
    llm = ScriptedLLM(*outcomes)
    return LLMProductFinder(llm, model="m").find(text, REF), llm


def codes(products):
    return [p.code for p in products]


# ---------- the shortlist: real codes only ----------

def test_the_words_of_the_tariff_find_what_the_users_words_miss():
    assert "830629" not in codes(shortlist(["brass statues"], REF))
    found = codes(shortlist(["brass statues", "statuettes and other ornaments of base metal"], REF))
    assert {"740721", "830629", "830621"} <= set(found)


def test_each_text_gets_its_best_results_in_before_the_list_is_cut():
    found = codes(shortlist(["brass statues", "statuettes and other ornaments of base metal"], REF, limit=2))
    assert len(found) == 2 and found[1].startswith("8306")


# ---------- the model picks from the shortlist ----------

def test_the_model_chooses_from_real_codes_and_the_user_confirms():
    match, llm = find("brass statues", STATUE_TERMS, picks("830629"))
    assert (match.product, codes(match.candidates)) == (None, ["830629"])
    assert llm.calls[0]["format"] is SearchTerms and llm.calls[1]["format"] is CodePicks
    shown = llm.calls[1]["prompt"]
    assert "<product>brass statues</product>" in shown
    assert "830629: Statuettes and other ornaments; of base metal other than plated" in shown
    assert "740721: Copper; bars" in shown  # the material is on the list; the prompt says why it is wrong
    assert "brass bars are not brass statues" in CHOOSE_PROMPT


def test_codes_that_are_not_on_the_shortlist_are_dropped():
    # 830690 is not a code; 080450 is real but was not found for these words.
    match, _ = find("brass statues", STATUE_TERMS, picks("830690", "080450", "8306.29", "830621"))
    assert codes(match.candidates) == ["830629", "830621"]


def test_at_most_three_picks_are_offered():
    match, _ = find("brass statues", STATUE_TERMS,
                    picks("830629", "830621", "442011", "392640", "740721"))
    assert len(match.candidates) == MAX_PICKS


def test_none_fits_means_ask_again():
    match, _ = find("brass statues", STATUE_TERMS, picks())
    assert (match.product, match.candidates) == (None, ())


def test_nothing_on_the_list_shares_a_word_so_the_model_is_not_asked_to_choose():
    match, llm = find("software services", SearchTerms(terms=["computer programming"]))
    assert (match.product, match.candidates, len(llm.calls)) == (None, (), 1)


def test_taken_without_asking_only_when_the_word_search_agrees():
    match, _ = find("fresh mangoes", SearchTerms(terms=["guavas, mangoes, fresh"]), picks("080450"))
    assert match.product.code == "080450" and match.candidates == ()
    # Two picks: the model is not sure, so the user chooses even though the search agrees.
    match, _ = find("fresh mangoes", SearchTerms(terms=["fruit, fresh"]), picks("080450", "080430"))
    assert match.product is None and codes(match.candidates) == ["080450", "080430"]


@pytest.mark.parametrize("error", [LLMError("down"), RateLimitError("limit"), BadOutputError("cut off"),
                                   RefusalError("no")])
def test_when_the_model_cannot_be_asked_the_caller_falls_back(error):
    assert find("brass statues", error)[0] is None
    assert find("brass statues", STATUE_TERMS, error)[0] is None


def test_answers_are_cached_so_intake_and_plan_ask_once():
    llm = ScriptedLLM(STATUE_TERMS, picks("830629"))
    finder = LLMProductFinder(llm, model="m")
    first = finder.find("Brass  statues", REF)
    assert finder.find("brass statues", REF) == first and len(llm.calls) == 2


# ---------- in the planner ----------

class FixedFinder:
    def __init__(self, match):
        self.match, self.calls = match, []

    def find(self, text, ref):
        self.calls.append(text)
        return self.match


def reading(**fields) -> Reading:
    base = {"in_scope": True, "reason": "", "direction": "export", "product": "",
            "home_country": "", "counterpart_country": ""}
    return Reading(**{**base, **fields})


def test_the_finder_is_not_asked_when_the_search_and_the_reader_agree():
    finder = FixedFinder(None)
    i = build_intent("q", reading(product="fresh mangoes", hs_code="080450"), REF, finder=finder)
    assert i.product.code == "080450" and finder.calls == []


def test_the_finders_choice_replaces_the_word_search():
    statues = REF.product("830629")
    finder = FixedFinder(find("x", STATUE_TERMS, picks("830629"))[0])
    i = build_intent("q", reading(product="brass statues", hs_code="830690"), REF, finder=finder)
    assert (i.product, i.product_candidates, finder.calls) == (None, (statues,), ["brass statues"])
    q = questions_for(i, REF)[0]
    assert q.id == "product" and [o.value for o in q.options] == ["830629", "other"]


def test_without_the_model_the_word_search_stands():
    i = build_intent("q", reading(product="brass statues"), REF, finder=FixedFinder(None))
    assert i.product is None and "740721" in codes(i.product_candidates)


def test_nothing_fits_asks_for_a_description():
    i = build_intent("q", reading(product="brass statues"), REF, finder=FixedFinder(ProductMatch(None, ())))
    assert (i.product, i.product_candidates) == (None, ())
    assert questions_for(i, REF)[0].text == PRODUCT_QUESTION


def test_a_category_is_asked_about_first_then_the_answer_is_found():
    finder = FixedFinder(None)
    i = build_intent("q", reading(product="handicrafts", product_kind="category"), REF, finder=finder)
    assert finder.calls == [] and i.product is None
    build_intent("q", reading(product="handicrafts", product_kind="category"), REF,
                 Answers(product_query="brass statues"), finder=finder)
    assert finder.calls == ["brass statues"]


def test_a_chosen_code_needs_no_finder():
    finder = FixedFinder(None)
    i = build_intent("q", reading(product="brass statues"), REF, Answers(product="830629"), finder=finder)
    assert i.product.code == "830629" and finder.calls == []


def test_the_pipeline_asks_its_finder():
    finder = FixedFinder(find("x", STATUE_TERMS, picks("830629", "830621"))[0])
    p, *_ = pipeline(reader=FakeReader(product="brass statues", direction="export"),
                     reference=StaticReference(REF), finder=finder)
    intake = p.intake("Export brass statues")
    assert intake.status == "needs_input" and finder.calls == ["brass statues"]
    assert [o.value for o in intake.questions[0].options] == ["830629", "830621", "other"]
