import pytest
from pydantic import ValidationError

from app.catalog import COUNTRY_BY_KEY
from app.intake import NOT_SURE, OTHER_PRODUCT, Answers, questions_for, resolve, understood


def ids(questions):
    return [(q.id, q.required) for q in questions]


# ---------- Answers ----------

@pytest.mark.parametrize("field,value", [("product", "unobtainium"), ("market", "atlantis"),
                                         ("home", "not_sure"), ("direction", "sideways")])
def test_unknown_answers_rejected(field, value):
    with pytest.raises(ValidationError):
        Answers(**{field: value})


def test_extra_answer_fields_rejected():
    with pytest.raises(ValidationError):
        Answers(colour="blue")


# ---------- resolve ----------

def test_no_answers_is_just_the_query():
    intent = resolve("export mangoes to Dubai")
    assert (intent.product.key, intent.counterpart.key, intent.home.key) == ("mango", "uae", "india")


def test_answers_fill_in_what_the_query_lacks():
    intent = resolve("I want to export my goods", Answers(product="rice", market="uk"))
    assert (intent.product.key, intent.counterpart.key) == ("rice", "uk")


def test_answers_override_the_query():
    intent = resolve("export mangoes from India to Dubai", Answers(product="tea", home="sri_lanka"))
    assert (intent.product.key, intent.home.key, intent.counterpart.key) == ("tea", "sri_lanka", "uae")
    assert not intent.home_assumed


def test_other_and_not_sure_mean_none():
    intent = resolve("export mangoes to Dubai", Answers(product=OTHER_PRODUCT, market=NOT_SURE))
    assert intent.product is None and intent.counterpart is None


def test_direction_answer_changes_how_countries_are_read():
    intent = resolve("cashew nuts and Vietnam", Answers(direction="import"))
    assert intent.direction == "import" and intent.counterpart.key == "vietnam"


def test_counterpart_equal_to_home_is_dropped():
    intent = resolve("export mangoes to Dubai", Answers(home="uae"))
    assert intent.home.key == "uae" and intent.counterpart is None


# ---------- questions ----------

def test_clear_query_needs_no_questions():
    assert questions_for(resolve("export mangoes from India to Dubai")) == []


def test_unknown_product_is_the_one_required_question():
    qs = questions_for(resolve("export handmade widgets from India to Japan"))
    assert ids(qs) == [("product", True)]
    values = [o.value for o in qs[0].options]
    assert "mango" in values and values[-1] == OTHER_PRODUCT


def test_missing_market_and_assumed_home_are_optional():
    qs = questions_for(resolve("export mangoes"))
    assert ids(qs) == [("market", False), ("home", False)]
    market, home = qs
    assert market.text == "Which country do you want to sell to?"
    assert market.default == NOT_SURE and "india" not in [o.value for o in market.options]
    assert home.default == "india"


def test_import_asks_where_to_buy_from():
    (market,) = [q for q in questions_for(resolve("import cashew nuts from abroad")) if q.id == "market"]
    assert market.text == "Which country do you want to buy from?"
    assert "suppliers" in market.options[0].label


def test_answered_questions_are_not_asked_again():
    answers = Answers(product=OTHER_PRODUCT, market=NOT_SURE, home="india")
    assert questions_for(resolve("export handmade widgets", answers), answers) == []


def test_home_named_in_query_is_not_assumed():
    assert not resolve("export Indian turmeric").home_assumed
    assert resolve("export turmeric").home_assumed


def test_country_options_are_sorted_by_name():
    (home,) = [q for q in questions_for(resolve("export mangoes")) if q.id == "home"]
    labels = [o.label for o in home.options]
    assert labels == sorted(labels) and len(labels) == len(COUNTRY_BY_KEY)


def test_understood_describes_the_intent():
    u = understood(resolve("export mangoes to Dubai"))
    assert (u.direction, u.home.key, u.home_assumed) == ("export", "india", True)
    assert (u.product.key, u.product.code) == ("mango", "080450")
    assert u.counterpart.name == "United Arab Emirates"


def test_understood_with_unknown_product():
    u = understood(resolve("export handmade widgets from India"))
    assert u.product is None and u.counterpart is None and u.home_assumed is False
