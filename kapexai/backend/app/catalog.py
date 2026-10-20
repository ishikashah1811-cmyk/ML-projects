"""Lookup tables that turn words in a query into trade codes.

Codes come from these tables, never from the LLM. Product codes are Harmonized System
subheadings (6 digits) or headings (4 digits). Country codes are the reporter/partner
codes UN Comtrade uses: UN M49, except where Comtrade has its own code (India 699,
USA 842, France 251, Switzerland 757).
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    key: str
    name: str
    hs_code: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class Country:
    key: str
    name: str
    comtrade_code: int
    aliases: tuple[str, ...]


PRODUCTS: tuple[Product, ...] = (
    Product("mango", "guavas, mangoes and mangosteens", "080450",
            ("mango", "mangoes", "mangos", "alphonso", "kesar", "guava", "guavas", "mangosteen")),
    Product("rice", "milled rice", "100630",
            ("rice", "basmati", "basmati rice", "non-basmati rice")),
    Product("tea", "tea", "0902", ("tea", "darjeeling tea", "assam tea", "green tea")),
    Product("coffee", "coffee", "0901", ("coffee", "coffee beans")),
    Product("turmeric", "turmeric", "091030", ("turmeric", "haldi")),
    Product("black_pepper", "pepper, whole", "090411",
            ("black pepper", "peppercorn", "peppercorns")),
    Product("onion", "onions and shallots, fresh or chilled", "070310",
            ("onion", "onions", "shallot", "shallots")),
    Product("banana", "bananas", "080390", ("banana", "bananas")),
    Product("grapes", "fresh grapes", "080610", ("grape", "grapes", "table grapes")),
    Product("cashew", "shelled cashew nuts", "080132",
            ("cashew", "cashews", "cashew nut", "cashew nuts", "kaju")),
    Product("shrimp", "frozen shrimps and prawns", "030617",
            ("shrimp", "shrimps", "prawn", "prawns")),
    Product("cotton_tshirt", "cotton T-shirts", "610910",
            ("t-shirt", "t-shirts", "tshirt", "tshirts", "tee shirts")),
    Product("honey", "natural honey", "040900", ("honey",)),
    Product("carpet", "knotted carpets", "5701", ("carpet", "carpets", "rug", "rugs")),
)

COUNTRIES: tuple[Country, ...] = (
    Country("india", "India", 699, ("india", "indian", "bharat")),
    Country("pakistan", "Pakistan", 586, ("pakistan",)),
    Country("bangladesh", "Bangladesh", 50, ("bangladesh",)),
    Country("sri_lanka", "Sri Lanka", 144, ("sri lanka",)),
    Country("nepal", "Nepal", 524, ("nepal",)),
    Country("china", "China", 156, ("china", "chinese")),
    Country("japan", "Japan", 392, ("japan", "japanese")),
    Country("south_korea", "Republic of Korea", 410, ("south korea", "korea")),
    Country("singapore", "Singapore", 702, ("singapore",)),
    Country("malaysia", "Malaysia", 458, ("malaysia",)),
    Country("thailand", "Thailand", 764, ("thailand",)),
    Country("vietnam", "Viet Nam", 704, ("vietnam", "viet nam")),
    Country("indonesia", "Indonesia", 360, ("indonesia",)),
    Country("hong_kong", "Hong Kong, China", 344, ("hong kong",)),
    Country("uae", "United Arab Emirates", 784,
            ("uae", "united arab emirates", "emirates", "dubai", "abu dhabi", "sharjah")),
    Country("saudi_arabia", "Saudi Arabia", 682, ("saudi arabia", "saudi", "riyadh", "jeddah")),
    Country("qatar", "Qatar", 634, ("qatar", "doha")),
    Country("oman", "Oman", 512, ("oman", "muscat")),
    Country("kuwait", "Kuwait", 414, ("kuwait",)),
    Country("bahrain", "Bahrain", 48, ("bahrain",)),
    Country("uk", "United Kingdom", 826, ("uk", "united kingdom", "britain", "england", "london")),
    Country("germany", "Germany", 276, ("germany", "german")),
    Country("france", "France", 251, ("france",)),
    Country("netherlands", "Netherlands", 528, ("netherlands", "holland", "dutch")),
    Country("italy", "Italy", 380, ("italy", "italian")),
    Country("spain", "Spain", 724, ("spain",)),
    Country("switzerland", "Switzerland", 757, ("switzerland", "swiss")),
    Country("russia", "Russian Federation", 643, ("russia", "russian federation")),
    Country("usa", "USA", 842, ("usa", "u.s.a.", "u.s.", "united states", "america")),
    Country("canada", "Canada", 124, ("canada",)),
    Country("mexico", "Mexico", 484, ("mexico",)),
    Country("brazil", "Brazil", 76, ("brazil",)),
    Country("australia", "Australia", 36, ("australia",)),
    Country("egypt", "Egypt", 818, ("egypt",)),
    Country("kenya", "Kenya", 404, ("kenya",)),
    Country("nigeria", "Nigeria", 566, ("nigeria",)),
    Country("south_africa", "South Africa", 710, ("south africa",)),
)

PRODUCT_BY_KEY = {p.key: p for p in PRODUCTS}
COUNTRY_BY_KEY = {c.key: c for c in COUNTRIES}
COUNTRY_BY_CODE = {c.comtrade_code: c for c in COUNTRIES}


@dataclass(frozen=True)
class Match:
    """Where an alias was found in the text."""

    start: int
    end: int


def _alias_pattern(alias: str) -> re.Pattern:
    # Word boundaries that also work when the alias starts or ends with punctuation ("u.s.").
    return re.compile(rf"(?<![\w-]){re.escape(alias)}(?![\w-])", re.IGNORECASE)


def _find(text: str, aliases: tuple[str, ...]) -> Match | None:
    """Earliest match of any alias; at the same position the longest alias wins."""
    best: Match | None = None
    for alias in aliases:
        m = _alias_pattern(alias).search(text)
        if m is None:
            continue
        cand = Match(m.start(), m.end())
        if best is None or (cand.start, -cand.end) < (best.start, -best.end):
            best = cand
    return best


def find_product(text: str) -> Product | None:
    """The product whose longest alias appears in `text`, or None."""
    best: tuple[int, Product] | None = None
    for product in PRODUCTS:
        for alias in product.aliases:
            if _alias_pattern(alias).search(text) and (best is None or len(alias) > best[0]):
                best = (len(alias), product)
    return best[1] if best else None


def find_countries(text: str) -> list[tuple[Country, Match]]:
    """Every country mentioned in `text`, in order of first mention."""
    found = []
    for country in COUNTRIES:
        m = _find(text, country.aliases)
        if m is not None:
            found.append((country, m))
    return sorted(found, key=lambda pair: pair[1].start)
