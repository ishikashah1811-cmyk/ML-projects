import pytest

from app.catalog import COUNTRY_BY_KEY, find_countries, find_product
from app.planner import PRODUCT_GAP, TradeQuery, intent_gaps, parse_query, trade_queries

INDIA = COUNTRY_BY_KEY["india"]
UAE = COUNTRY_BY_KEY["uae"]


# ---------- catalog ----------

@pytest.mark.parametrize(
    "text,key",
    [("I grow Alphonso mangoes", "mango"), ("basmati rice to Iran", "rice"),
     ("whole black pepper", "black_pepper"), ("cotton T-shirts", "cotton_tshirt"),
     ("Kaju processing unit", "cashew")],
)
def test_find_product(text, key):
    assert find_product(text).key == key


@pytest.mark.parametrize("text", ["the price is right", "a steady team", "bell peppers", ""])
def test_find_product_needs_whole_words(text):
    assert find_product(text) is None


def test_longest_alias_wins():
    # "basmati rice" and "rice" are the same product; "black pepper" must not lose to nothing
    assert find_product("non-basmati rice").key == "rice"
    assert find_product("black pepper and peppercorns").key == "black_pepper"


def test_find_countries_in_order_of_mention():
    found = [c.key for c, _ in find_countries("Ship from Kerala via Dubai to London and Doha")]
    assert found == ["uae", "uk", "qatar"]


def test_country_alias_is_not_matched_inside_words():
    assert find_countries("a woman in a showroom") == []


# ---------- parse_query ----------

def test_export_to_city_defaults_home_to_india():
    intent = parse_query("I want to start a mango export business to Dubai")
    assert intent.direction == "export"
    assert intent.home == INDIA
    assert intent.counterpart == UAE
    assert intent.product.hs_code == "080450"


def test_export_from_named_country():
    intent = parse_query("Exporting basmati rice from Pakistan to the UK")
    assert intent.home.key == "pakistan"
    assert intent.counterpart.key == "uk"


def test_export_with_only_home_country_has_no_counterpart():
    intent = parse_query("How do I export Indian turmeric?")
    assert intent.home == INDIA
    assert intent.counterpart is None


def test_import_from_supplier():
    intent = parse_query("I want to import cashew nuts from Vietnam")
    assert intent.direction == "import"
    assert intent.home == INDIA
    assert intent.counterpart.key == "vietnam"


def test_import_into_named_home():
    intent = parse_query("Importing tea into the UK from India")
    assert intent.home.key == "uk"
    assert intent.counterpart == INDIA


def test_unknown_product_is_a_gap_not_a_guess():
    intent = parse_query("I want to export handmade widgets to Japan")
    assert intent.product is None
    assert trade_queries(intent) == []
    assert intent_gaps(intent) == [PRODUCT_GAP]


def test_trade_queries_for_known_product():
    intent = parse_query("export mangoes to Dubai")
    assert trade_queries(intent) == [TradeQuery(INDIA, "export", intent.product, UAE)]
    assert intent_gaps(intent) == []
