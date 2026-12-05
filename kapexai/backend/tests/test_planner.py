import pytest

from app.planner import (
    NOT_SURE,
    OTHER_PRODUCT,
    PRODUCT_GAP,
    Answers,
    TradeQuery,
    UnknownAnswer,
    build_intent,
    intent_gaps,
    trade_queries,
)
from app.reader import Reading
from tests.fakes import REFERENCE


def reading(**fields) -> Reading:
    base = {"in_scope": True, "reason": "", "direction": "export", "product": "",
            "home_country": "", "counterpart_country": ""}
    return Reading(**{**base, **fields})


def intent(answers=None, **fields):
    return build_intent("the query", reading(**fields), REFERENCE, answers)


# ---------- what the reader said ----------

def test_reading_is_looked_up_in_the_official_lists():
    i = intent(product="fresh mangoes", counterpart_country="ARE")
    assert (i.product.code, i.counterpart.name, i.home.name) == ("080450", "United Arab Emirates", "India")
    assert not i.home_assumed


def test_unknown_codes_from_the_reader_are_dropped_not_guessed():
    i = intent(product="fresh mangoes", counterpart_country="XYZ")
    assert i.counterpart is None


def test_the_home_is_always_india():
    assert intent(product="fresh mangoes").home.key == "IND"
    assert intent(product="fresh mangoes", home_country="PAK").home.key == "IND"  # the pipeline declines


def test_unknown_direction_is_local_until_asked():
    i = intent(direction="unknown", product="papad")
    assert (i.direction, i.direction_known, i.trade) == ("local", False, False)
    assert intent(Answers(direction="export"), direction="unknown").direction_known


@pytest.mark.parametrize("direction", ["local", "national"])
def test_local_and_national_plans_use_no_trade_data(direction):
    i = intent(direction=direction, product="lentil papad", counterpart_country="ARE", city="Pune")
    assert (i.product, i.product_candidates, i.counterpart) == (None, (), None)
    assert (i.product_words, i.city, i.trade) == ("lentil papad", "Pune", False)
    assert trade_queries(i) == [] and intent_gaps(i) == []


def test_counterpart_same_as_home_is_dropped():
    assert intent(home_country="IND", counterpart_country="IND").counterpart is None


def test_close_products_become_candidates():
    i = intent(product="basmati rice")
    assert i.product is None
    assert [p.code for p in i.product_candidates] == ["100610", "100620", "100630", "100640", "190590"]


def test_no_product_named_means_none_and_no_search_of_the_raw_query():
    i = build_intent("I want to export mangoes", reading(product=""), REFERENCE)
    assert i.product is None and i.product_candidates == ()


# ---------- answers ----------

def test_answers_override_the_reading():
    answers = Answers(product="100630", market="GBR", home="IND", direction="import", city="Surat")
    i = intent(answers, product="fresh mangoes", counterpart_country="ARE")
    assert (i.product.code, i.counterpart.key, i.home.key, i.direction) == ("100630", "GBR", "IND", "import")
    assert i.city == "Surat" and not i.home_assumed


def test_product_query_answer_is_searched():
    i = intent(Answers(product_query="milled rice"))
    assert i.product.code == "100630"


def test_other_and_not_sure():
    answers = Answers(product=OTHER_PRODUCT, market=NOT_SURE)
    i = intent(answers, product="fresh mangoes", counterpart_country="ARE")
    assert i.product is None and i.product_declined and i.counterpart is None


@pytest.mark.parametrize("answers", [Answers(product="999999"), Answers(market="ATL"), Answers(home="XYZ"),
                                     Answers(home="LKA")])
def test_answers_must_be_in_the_official_lists(answers):
    with pytest.raises(UnknownAnswer):
        intent(answers)


def test_answers_reject_unknown_fields():
    with pytest.raises(ValueError):
        Answers(colour="blue")


# ---------- what to fetch ----------

def test_trade_query_needs_product_and_home():
    i = intent(product="fresh mangoes", counterpart_country="ARE")
    assert trade_queries(i) == [TradeQuery(i.home, "export", i.product, i.counterpart)]
    assert intent_gaps(i) == []


def test_gaps_when_the_product_is_missing():
    i = intent()
    assert trade_queries(i) == []
    assert intent_gaps(i) == [PRODUCT_GAP]


# ---------- the reader's suggested HS code ----------

def codes(i):
    return i.product.code if i.product else None, [p.code for p in i.product_candidates]


def test_papad_is_not_planned_as_lentils():
    # The reported case: "lentil papad" matched lentils on one word. The reader's code for
    # papad is offered first, lentils second, and the user chooses.
    assert codes(intent(product="lentil papad")) == (None, ["071340"])
    assert codes(intent(product="lentil papad", hs_code="190590")) == (None, ["190590", "071340"])


def test_a_suggestion_alone_is_offered_not_taken():
    assert codes(intent(product="papad", hs_code="190590")) == (None, ["190590"])


def test_a_suggestion_that_agrees_with_an_unsure_match_is_taken():
    assert codes(intent(product="Alphonso mangoes", hs_code="080450")) == ("080450", [])


def test_a_suggestion_that_disagrees_with_a_clear_match_is_asked_about():
    assert codes(intent(product="fresh mangoes", hs_code="071340")) == (None, ["071340", "080450"])


@pytest.mark.parametrize("code", ["", "999999", "0804", "mangoes"])
def test_unknown_or_malformed_suggestions_are_ignored(code):
    assert codes(intent(product="fresh mangoes", hs_code=code)) == ("080450", [])


def test_the_users_answer_beats_any_suggestion():
    i = intent(Answers(product="071340"), product="lentil papad", hs_code="190590")
    assert codes(i) == ("071340", [])
