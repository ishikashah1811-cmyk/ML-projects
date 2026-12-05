import pytest

from app.intake import questions_for, understood
from app.planner import NOT_SURE, OTHER_PRODUCT, Answers, build_intent
from app.reader import Reading
from tests.fakes import REFERENCE


def reading(**fields) -> Reading:
    base = {"in_scope": True, "reason": "", "direction": "export", "product": "",
            "home_country": "", "counterpart_country": ""}
    return Reading(**{**base, **fields})


def ask(answers=None, **fields):
    intent = build_intent("q", reading(**fields), REFERENCE, answers)
    return intent, questions_for(intent, REFERENCE, answers)


def ids(questions):
    return [(q.id, q.kind, q.required) for q in questions]


def test_clear_request_needs_no_questions():
    _, qs = ask(product="fresh mangoes", home_country="IND", counterpart_country="ARE")
    assert qs == []


def test_close_products_are_a_required_choice_from_the_official_list():
    _, qs = ask(product="basmati rice", home_country="IND", counterpart_country="GBR")
    assert ids(qs) == [("product", "choice", True)]
    values = [o.value for o in qs[0].options]
    assert values == ["100610", "100620", "100630", "100640", "190590", OTHER_PRODUCT]
    assert qs[0].options[2].label == (
        "Cereals; rice, semi-milled or wholly milled, whether or not polished or glazed (HS 100630)")


def test_unmatched_product_asks_for_a_description():
    _, qs = ask(product="handmade widgets", home_country="IND", counterpart_country="JPN")
    assert ids(qs) == [("product_query", "text", True)]
    assert qs[0].options == []


def test_the_home_country_is_never_asked():
    _, qs = ask(product="fresh mangoes", counterpart_country="ARE")
    assert qs == []


def test_where_to_sell_is_asked_first_and_alone():
    _, qs = ask(direction="unknown", product="papad")
    assert ids(qs) == [("direction", "choice", True)]
    assert [o.value for o in qs[0].options] == ["local", "national", "export", "import"]


@pytest.mark.parametrize("direction", ["local", "national"])
def test_local_and_national_need_no_more_questions(direction):
    _, qs = ask(direction=direction, product="lentil papad")
    assert qs == []


def test_once_answered_export_asks_its_own_questions():
    _, qs = ask(Answers(direction="export"), direction="unknown", product="lentil papad", hs_code="190590")
    assert ids(qs) == [("product", "choice", True), ("market", "choice", False)]


def test_missing_market_is_optional_and_excludes_home():
    _, qs = ask(product="fresh mangoes", home_country="IND")
    (market,) = qs
    assert (market.id, market.required, market.default) == ("market", False, NOT_SURE)
    assert market.text == "Which country do you want to sell to?"
    values = [o.value for o in market.options]
    assert values[0] == NOT_SURE and "IND" not in values and "QAT" in values  # partners, not just reporters


def test_import_asks_where_to_buy_from():
    _, qs = ask(direction="import", product="cashew nuts", home_country="IND")
    market = [q for q in qs if q.id == "market"][0]
    assert market.text == "Which country do you want to buy from?"
    assert "suppliers" in market.options[0].label


def test_answered_questions_are_not_asked_again():
    answers = Answers(product=OTHER_PRODUCT, market=NOT_SURE, home="IND")
    _, qs = ask(answers, product="handmade widgets")
    assert qs == []


def test_product_query_that_still_does_not_match_is_asked_again():
    _, qs = ask(Answers(product_query="more widgets"), home_country="IND", counterpart_country="JPN")
    assert ids(qs) == [("product_query", "text", True)]


def test_unmatched_product_can_be_skipped_after_describing_it():
    # The website's way out for a service business, which never matches a goods code.
    intent, qs = ask(Answers(product_query="marketing services", product=OTHER_PRODUCT),
                     product="digital marketing services", home_country="IND", counterpart_country="ARE")
    assert qs == []
    assert intent.product is None and intent.product_declined


def test_understood():
    intent, _ = ask(product="fresh mangoes", counterpart_country="ARE")
    u = understood(intent)
    assert (u.direction, u.home.key, u.home_assumed) == ("export", "IND", False)
    assert (u.product.key, u.counterpart.name, u.product_words) == ("080450", "United Arab Emirates",
                                                                    "fresh mangoes")


def test_understood_with_nothing_known():
    intent, _ = ask()
    u = understood(intent)
    assert u.product is None and u.counterpart is None and u.product_words == ""


def test_understood_for_a_local_business():
    intent, _ = ask(direction="local", product="papad", city="Indore")
    u = understood(intent)
    assert (u.direction, u.product, u.product_words, u.city) == ("local", None, "papad", "Indore")
