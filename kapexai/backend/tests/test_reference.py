import json

import httpx
import pytest

from app.reference import (
    FILES,
    Product,
    ProductIndex,
    ReferenceStore,
    ReferenceUnavailable,
    parse_countries,
    parse_products,
    words,
)
from tests.fakes import FIXTURES, REFERENCE

FIXTURE_FILES = {name: (FIXTURES / "reference" / name).read_text() for name in FILES.values()}


# ---------- parsing ----------

def test_only_six_digit_products_are_kept_with_clean_descriptions():
    codes = [p.code for p in REFERENCE.products]
    assert all(len(c) == 6 and c.isdigit() for c in codes)
    assert "0804" not in codes and "TOTAL" not in codes
    assert REFERENCE.product("080450") == Product(
        "080450", "Fruit, edible; guavas, mangoes and mangosteens, fresh or dried")


def test_groups_expired_and_non_country_entries_are_skipped():
    names = {c.name for c in REFERENCE.reporters + REFERENCE.partners}
    assert not names & {"EU", "Fmr Sudan", "World", "Areas, nes"}
    assert {"India", "Qatar"} <= names


def test_partner_fields_are_read_whatever_their_capitalisation():
    (qatar,) = [c for c in REFERENCE.partners if c.name == "Qatar"]
    assert (qatar.code, qatar.iso3, qatar.iso2) == (634, "QAT", "QA")


def test_lists_are_sorted_by_name():
    assert [c.name for c in REFERENCE.reporters] == sorted(c.name for c in REFERENCE.reporters)


@pytest.mark.parametrize("payload", [{"results": "nope"}, "nope", {"data": []}])
def test_unexpected_shape_is_an_error(payload):
    with pytest.raises(ReferenceUnavailable):
        parse_products(payload)


def test_rows_with_bad_codes_are_skipped():
    payload = {"results": [{"id": "x", "text": "Nowhere"}, {"id": 1, "text": ""}, "junk"]}
    assert parse_countries(payload, "reporter") == []


# ---------- product search ----------

@pytest.mark.parametrize("text,code", [
    ("fresh mangoes", "080450"), ("dried lentils", "071340"),
    ("milled rice", "100630"), ("natural honey", "040900"), ("frozen shrimp", "030617"),
])
def test_clear_matches(text, code):
    match = REFERENCE.product_index.match(text)
    assert match.product.code == code and match.candidates == ()


@pytest.mark.parametrize("text,code", [
    # A user got a lentil plan for papad: the match rested on "lentil" alone.
    ("lentil papad", "071340"), ("mango pickle", "080450"), ("Alphonso mangoes", "080450"),
    ("I want to export mangoes to Dubai", "080450"),
])
def test_a_word_the_list_never_uses_makes_a_match_unsure(text, code):
    match = REFERENCE.product_index.match(text)
    assert match.product is None
    assert [p.code for p in match.candidates] == [code]


@pytest.mark.parametrize("text,codes", [
    # "rice papers" (190590) shares the word, as in the real list.
    ("basmati rice", ["100610", "100620", "100630", "100640", "190590"]),
    ("cashew nuts", ["080131", "080132"]),
])
def test_close_matches_become_candidates(text, codes):
    match = REFERENCE.product_index.match(text)
    assert match.product is None
    assert sorted(p.code for p in match.candidates) == codes


@pytest.mark.parametrize("text", ["handmade widgets", "", "the and of"])
def test_no_match(text):
    match = REFERENCE.product_index.match(text)
    assert match.product is None and match.candidates == ()


def test_common_words_alone_never_pick_a_product():
    # "fresh" is in seven fixture products: common when the limit is two
    assert ProductIndex(REFERENCE.products, specific_max=2).match("something fresh").candidates == ()
    assert ProductIndex(REFERENCE.products, specific_max=2).match("fresh mangoes").product.code == "080450"


def test_words_are_stemmed_the_same_way_on_both_sides():
    assert words("Mangoes, berries and dates") == {"mango", "berry", "date"}
    assert words("T-shirts of glasses") == {"shirt", "glass"}


# ---------- countries ----------

@pytest.mark.parametrize("key", ["ARE", "are", "AE", "784", "United Arab Emirates", "united  arab emirates"])
def test_country_lookup(key):
    assert REFERENCE.country(key).code == 784


@pytest.mark.parametrize("key", ["EUR", "SDN", "W00", "atlantis", ""])
def test_unknown_country(key):
    assert REFERENCE.country(key) is None


def test_countries_in_text_in_order():
    found = REFERENCE.countries_in("rice from Pakistan to the United Kingdom, maybe Viet Nam")
    assert [c.name for c, _ in found] == ["Pakistan", "United Kingdom", "Viet Nam"]


def test_country_names_match_whole_words_only():
    assert REFERENCE.countries_in("Indiana and Omaha") == []


# ---------- download and cache ----------

def serving(files: dict[str, str] | None = None, status: int = 200, seen: list | None = None):
    files = FIXTURE_FILES if files is None else files

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(str(request.url))
        name = request.url.path.rsplit("/", 1)[-1]
        if status != 200 or name not in files:
            return httpx.Response(status if status != 200 else 404)
        return httpx.Response(200, text=files[name])

    return httpx.Client(transport=httpx.MockTransport(handler))


def store(tmp_path, client, **kwargs):
    return ReferenceStore(client, cache_dir=tmp_path, base_url="https://ref.example/files", **kwargs)


def test_downloads_once_and_caches(tmp_path):
    seen = []
    data = store(tmp_path, serving(seen=seen)).get()
    assert len(data.products) == len(REFERENCE.products)
    assert sorted(seen) == sorted(f"https://ref.example/files/{f}" for f in FILES.values())
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(FILES.values())


def test_fresh_cache_is_used_without_downloading(tmp_path):
    store(tmp_path, serving()).get()
    seen = []
    store(tmp_path, serving(seen=seen)).get()
    assert seen == []


def test_stale_cache_is_refreshed(tmp_path):
    store(tmp_path, serving()).get()
    seen = []
    store(tmp_path, serving(seen=seen), clock=lambda: 10**12).get()
    assert len(seen) == len(FILES)


def test_stale_cache_is_used_when_comtrade_is_down(tmp_path):
    store(tmp_path, serving()).get()
    data = store(tmp_path, serving(status=503), clock=lambda: 10**12).get()
    assert data.country("IND").code == 699


def test_no_cache_and_comtrade_down_is_an_error(tmp_path):
    with pytest.raises(ReferenceUnavailable):
        store(tmp_path, serving(status=503)).get()


def test_bad_download_is_not_cached(tmp_path):
    with pytest.raises(ReferenceUnavailable):
        store(tmp_path, serving({**FIXTURE_FILES, "H6.json": '{"oops": 1}'})).get()
    assert not (tmp_path / "H6.json").exists()


def test_unreadable_cache_is_downloaded_again(tmp_path):
    for name in FILES.values():
        (tmp_path / name).write_text("not json")
    assert store(tmp_path, serving()).get().product("080450")
    assert json.loads((tmp_path / "H6.json").read_text())["results"]


def test_settings_come_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("COMTRADE_REFERENCE_URL", "https://mirror.example/ref/")
    monkeypatch.setenv("KAPEXAI_CACHE_DIR", str(tmp_path / "c"))
    monkeypatch.setenv("KAPEXAI_REFERENCE_TTL_HOURS", "1")
    s = ReferenceStore(serving())
    assert (s.base_url, s.cache_dir, s.ttl_seconds) == ("https://mirror.example/ref", tmp_path / "c", 3600)


def test_unreadable_cache_and_comtrade_down_is_an_error(tmp_path):
    for name in FILES.values():
        (tmp_path / name).write_text("not json")
    with pytest.raises(ReferenceUnavailable):
        store(tmp_path, serving(status=503)).get()
