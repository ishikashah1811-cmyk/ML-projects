"""Do the words around a figure say what it measures? Checked by code, like the trends.

Every trade figure here is what India reported to UN Comtrade: its exports to a country, or its
imports from one. These slips turn a true figure into a false sentence:

- The flow turned round: "the USA imported {f4}" when f4 is India's exports to the USA. The
  USA reports its own imports, which are a different figure.
- The wrong country: "UAE buyers took {f4}" when f4 is for the USA.
- A year told relative to today: "exports last year were {f1}". The figure shows its own year,
  and a saved plan is read again later, when "last year" means another year.

The verifier drops a sentence that does any of them, and the plan or answer is written again with
the reason.
"""

import re
from collections.abc import Iterable, Mapping

from app.schemas import Fact

ALL_COUNTRIES = "all countries"

FLOW_WORDS = {
    "export": re.compile(r"\bexport(?:s|ed|ing|ers?)?\b|निर्यात", re.IGNORECASE),
    "import": re.compile(r"\bimport(?:s|ed|ing|ers?)?\b|आयात", re.IGNORECASE),
}
OTHER_FLOW = {"export": "import", "import": "export"}
RELATIVE_YEAR_RE = re.compile(r"\b(?:last|this|past|previous|current|next)\s+year\b", re.IGNORECASE)

# Other names people use for countries that Comtrade names differently. Short capital forms
# ("US", "UK") are matched with their case, so the word "us" is not the United States.
ALIASES: tuple[tuple[str, ...], ...] = (
    ("USA", "United States of America", "United States", "U.S.A.", "U.S.", "US", "America",
     "American", "Americans"),
    ("United Kingdom", "UK", "U.K.", "Britain", "British", "England"),
    ("United Arab Emirates", "UAE", "U.A.E.", "Emirates", "Emirati", "Dubai", "Abu Dhabi", "Sharjah"),
    ("Viet Nam", "Vietnam", "Vietnamese"),
    ("Saudi Arabia", "Saudi", "KSA"),
    ("Netherlands", "Dutch", "Holland"),
    ("Rep. of Korea", "Republic of Korea", "South Korea", "Korea", "Korean"),
    ("Russian Federation", "Russia", "Russian"),
    ("Türkiye", "Turkey", "Turkish"),
    ("China", "Chinese"),
    ("Germany", "German"),
    ("France", "French"),
    ("Japan", "Japanese"),
    ("Bangladesh", "Bangladeshi"),
    ("Nepal", "Nepalese", "Nepali"),
    ("Sri Lanka", "Sri Lankan"),
)
_GROUPS = {name.casefold(): group for group in ALIASES for name in group}


def _names(partner: str) -> tuple[str, ...]:
    return _GROUPS.get(partner.casefold(), (partner,))


def _pattern(name: str) -> re.Pattern:
    flags = 0 if name.isupper() and len(name.replace(".", "")) <= 3 else re.IGNORECASE
    return re.compile(rf"(?<![\w.]){re.escape(name)}(?![\w])", flags)


def named_partners(text: str, partners: Iterable[str]) -> set[str]:
    """Which of `partners` (Comtrade partner names) `text` names, by any of their names."""
    return {p for p in partners if any(_pattern(n).search(text) for n in _names(p))}


def misdescribed(text: str, ids: Iterable[str], facts: Mapping[str, Fact]) -> str | None:
    """Why the words of `text` misstate what its cited figures measure, or None.

    `text` is the sentence without its placeholders.
    """
    cited = [facts[i] for i in dict.fromkeys(ids) if i in facts]
    if cited and (when := RELATIVE_YEAR_RE.search(text)):
        return f"says '{when.group(0)}', but each figure shows its own year, and plans are read again later"
    flows = {f.tags["flow"] for f in cited if f.tags.get("flow") in FLOW_WORDS}
    if len(flows) == 1:
        own = flows.pop()
        other = FLOW_WORDS[OTHER_FLOW[own]].search(text)
        if other and not FLOW_WORDS[own].search(text):
            reporter = next((f.tags["reporter"] for f in cited if f.tags.get("reporter")), "India")
            return (f"says '{other.group(0)}', but the figures it cites are {reporter}'s {own}s, "
                    f"as {reporter} reports them")

    partners = {f.tags["partner"] for f in cited if f.tags.get("partner", ALL_COUNTRIES) != ALL_COUNTRIES}
    if partners:
        known = {f.tags["partner"] for f in facts.values()
                 if f.tags.get("partner", ALL_COUNTRIES) != ALL_COUNTRIES}
        named = named_partners(text, known)
        if named and not named & partners:
            return (f"names {', '.join(sorted(named))}, but the figures it cites are for "
                    f"{', '.join(sorted(partners))}")
    return None
