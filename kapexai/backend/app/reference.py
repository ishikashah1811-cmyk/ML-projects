"""Official code lists from UN Comtrade: HS product codes, reporter and partner countries.

Nothing here is typed in by hand. The lists are downloaded from Comtrade's public reference
files the first time they are needed and cached on disk (a week by default). If Comtrade
cannot be reached, an older cached copy is used rather than failing.
"""

import json
import logging
import math
import os
import re
import threading
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://comtradeapi.un.org/files/v1/app/reference"
# Products are HS 2022 (H6) codes: countries report the years we fetch in that edition. Comtrade's
# combined HS.json also lists codes from older editions, such as 080130 for cashew nuts (split in
# 2007), which return no figures for those years.
FILES = {"products": "H6.json", "reporters": "Reporters.json", "partners": "partnerAreas.json"}
DEFAULT_CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
DEFAULT_TTL_HOURS = 168
# Comtrade partner codes that are not countries: World, Bunkers, Free Zones, Special
# Categories, Areas n.e.s. Part of Comtrade's data format, not reference data.
NON_COUNTRY_CODES = frozenset({0, 837, 838, 839, 899})

# A product match must share at least one word with this few products or fewer,
# so that words like "fresh" or "other" alone never pick a product.
SPECIFIC_WORD_MAX_PRODUCTS = 25
# Candidates scoring within this share of the best one are too close to call: ask the user.
AMBIGUOUS_SHARE = 0.8


class ReferenceUnavailable(RuntimeError):
    """The code lists could not be downloaded and there is no cached copy."""


@dataclass(frozen=True)
class Product:
    code: str
    """Six-digit HS subheading, e.g. '080450'."""
    description: str
    """Comtrade's official description."""


@dataclass(frozen=True)
class Country:
    code: int
    """Comtrade reporter/partner code (UN M49, with a few Comtrade-specific codes)."""
    name: str
    iso3: str | None = None
    iso2: str | None = None

    @property
    def key(self) -> str:
        """What clients send back in answers: the ISO alpha-3 code where there is one."""
        return self.iso3 or str(self.code)


# ---------- parsing Comtrade's reference files ----------

_HS6 = re.compile(r"^\d{6}$")


def _rows(payload: object) -> list[dict]:
    rows = payload.get("results") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ReferenceUnavailable("unexpected shape of a Comtrade reference file")
    return [row for row in rows if isinstance(row, dict)]


def parse_products(payload: object) -> list[Product]:
    """Six-digit HS subheadings. Chapters, headings and totals are skipped."""
    out = []
    for row in _rows(payload):
        code = str(row.get("id", "")).strip()
        if not _HS6.match(code):
            continue
        text = str(row.get("text") or "").strip()
        # Comtrade writes "080450 - Fruit, edible; guavas, mangoes and mangosteens, ..."
        if text.startswith(code) and " - " in text:
            text = text.split(" - ", 1)[1].strip()
        if text:
            out.append(Product(code, text))
    return out


def _iso(value: object, length: int) -> str | None:
    value = str(value or "").strip().upper()
    return value if re.fullmatch(rf"[A-Z]{{{length}}}", value) else None


def parse_countries(payload: object, prefix: str) -> list[Country]:
    """Countries from Reporters.json (prefix 'reporter') or partnerAreas.json ('partner').

    Comtrade capitalises field names differently between files, so keys are compared
    case-insensitively. Groups, expired entries and non-country areas are skipped.
    """
    out = []
    for row in _rows(payload):
        r = {str(k).lower(): v for k, v in row.items()}
        if r.get("isgroup") in (True, "true", "True", 1, "1") or r.get("entryexpireddate"):
            continue
        try:
            code = int(r.get(f"{prefix}code", r.get("id")))
        except (TypeError, ValueError):
            continue
        name = str(r.get(f"{prefix}desc") or r.get("text") or "").strip()
        if code in NON_COUNTRY_CODES or not name:
            continue
        out.append(Country(code, name, _iso(r.get(f"{prefix}codeisoalpha3"), 3),
                           _iso(r.get(f"{prefix}codeisoalpha2"), 2)))
    return out


# ---------- product search ----------

_WORD = re.compile(r"[a-z]+")
# Grammar words carry no meaning about a product, whatever their count in the list.
STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "into", "that", "this", "than", "not", "whether",
    "are", "was", "were", "has", "have", "its", "their", "which", "such", "but", "nor",
})


def _stem(word: str) -> str:
    """A tiny plural stemmer, applied to both sides: mangoes -> mango, berries -> berry."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("oes", "sses", "ches", "shes", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def words(text: str) -> set[str]:
    return {_stem(w) for w in _WORD.findall(text.lower()) if len(w) >= 3 and w not in STOPWORDS}


@dataclass(frozen=True)
class ProductMatch:
    product: Product | None
    """Set when one product clearly fits."""
    candidates: tuple[Product, ...]
    """Set when several fit about equally well: the user should choose."""


class ProductIndex:
    """Finds HS products whose official description shares the rarest words with a text."""

    def __init__(self, products: list[Product], specific_max: int = SPECIFIC_WORD_MAX_PRODUCTS) -> None:
        self.products = products
        self.specific_max = specific_max
        self._words = [words(p.description) for p in products]
        self._df = Counter(w for ws in self._words for w in ws)
        self._idf = {w: math.log(len(products) / n) + 1.0 for w, n in self._df.items()}
        self._by_word: dict[str, list[int]] = defaultdict(list)
        for i, ws in enumerate(self._words):
            for w in ws:
                self._by_word[w].append(i)

    def search(self, text: str, limit: int = 8) -> list[tuple[Product, float]]:
        query = {w for w in words(text) if w in self._df}
        specific = {w for w in query if self._df[w] <= self.specific_max}
        scores: Counter[int] = Counter()
        for w in query:
            for i in self._by_word[w]:
                scores[i] += self._idf[w]
        ranked = sorted((i for i in scores if self._words[i] & specific),
                        key=lambda i: (-scores[i], self.products[i].code))
        return [(self.products[i], scores[i]) for i in ranked[:limit]]

    def unknown_words(self, text: str) -> set[str]:
        """Words of `text` that no official description uses, such as "papad"."""
        return {w for w in words(text) if w not in self._df}

    def match(self, text: str, limit: int = 8) -> ProductMatch:
        found = self.search(text, limit)
        if not found:
            return ProductMatch(None, ())
        best = found[0][1]
        close = tuple(p for p, score in found if score >= AMBIGUOUS_SHARE * best)
        # A word the list never uses may be the product itself while the match rests on
        # another word ("lentil papad" is not lentils): too unsure to pick, so ask.
        if len(close) == 1 and not self.unknown_words(text):
            return ProductMatch(close[0], ())
        return ProductMatch(None, close)


# ---------- the loaded lists ----------

def _norm(name: str) -> str:
    name = name.casefold().replace("&", " and ")
    name = re.sub(r"[^a-z0-9 ]+", " ", name)
    name = re.sub(r"^the ", "", " ".join(name.split()))
    return name


class ReferenceData:
    def __init__(self, products: list[Product], reporters: list[Country], partners: list[Country]):
        self.products = products
        self.reporters = sorted(reporters, key=lambda c: c.name)
        self.partners = sorted(partners, key=lambda c: c.name)
        self.product_index = ProductIndex(products)
        self._products = {p.code: p for p in products}
        self._countries: dict[str, Country] = {}
        for country in [*reporters, *partners]:  # reporters first: their entry wins
            for key in (country.key, country.iso3, country.iso2, str(country.code), _norm(country.name)):
                if key:
                    self._countries.setdefault(key.casefold(), country)

    def product(self, code: str) -> Product | None:
        return self._products.get(code.strip())

    def country(self, key_or_name: str) -> Country | None:
        """By ISO alpha-3 or alpha-2 code, Comtrade code, or exact official name."""
        key = key_or_name.strip()
        return self._countries.get(key.casefold()) or self._countries.get(_norm(key))

    def countries_in(self, text: str) -> list[tuple[Country, int]]:
        """Countries whose official name appears in `text`, with where it appears. No LLM needed."""
        found: dict[int, tuple[Country, int]] = {}
        lowered = text.casefold()
        for country in [*self.reporters, *self.partners]:
            name = country.name.casefold()
            if len(name) < 4:
                continue
            m = re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", lowered)
            if m and (country.code not in found or m.start() < found[country.code][1]):
                found[country.code] = (country, m.start())
        return sorted(found.values(), key=lambda pair: pair[1])


class ReferenceStore:
    """Loads the code lists once per process: from the disk cache if fresh, else from Comtrade."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        base_url: str | None = None,
        cache_dir: Path | str | None = None,
        ttl_hours: float | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.client = client or httpx.Client(timeout=60)
        self.base_url = (base_url or os.environ.get("COMTRADE_REFERENCE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.cache_dir = Path(cache_dir or os.environ.get("KAPEXAI_CACHE_DIR") or DEFAULT_CACHE_DIR)
        self.ttl_seconds = 3600 * float(
            ttl_hours if ttl_hours is not None
            else os.environ.get("KAPEXAI_REFERENCE_TTL_HOURS", DEFAULT_TTL_HOURS)
        )
        self.clock = clock
        self._data: ReferenceData | None = None
        self._lock = threading.Lock()

    def get(self) -> ReferenceData:
        with self._lock:
            if self._data is None:
                self._data = ReferenceData(
                    parse_products(self._load("products")),
                    parse_countries(self._load("reporters"), "reporter"),
                    parse_countries(self._load("partners"), "partner"),
                )
                log.info("loaded %d products, %d reporters, %d partners", len(self._data.products),
                         len(self._data.reporters), len(self._data.partners))
            return self._data

    def _load(self, name: str) -> object:
        filename = FILES[name]
        cached = self.cache_dir / filename
        if cached.exists() and self.clock() - cached.stat().st_mtime < self.ttl_seconds:
            try:
                return json.loads(cached.read_text())
            except ValueError:
                log.warning("cached %s is unreadable; downloading it again", filename)

        url = f"{self.base_url}/{filename}"
        try:
            response = self.client.get(url)
            response.raise_for_status()
            payload = response.json()
            _rows(payload)  # check the shape before caching it
        except (httpx.HTTPError, ValueError, ReferenceUnavailable) as e:
            if cached.exists():
                try:
                    stale = json.loads(cached.read_text())
                except ValueError:
                    stale = None
                if stale is not None:
                    log.warning("could not refresh %s (%s); using the cached copy", url, e)
                    return stale
            raise ReferenceUnavailable(f"could not download {url}: {e}") from e

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(payload))
        return payload
