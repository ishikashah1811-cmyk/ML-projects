"""Which way the figures moved, worked out by code, so the words around them cannot say otherwise.

Facts of one series (same measure, reporter, flow, product and partner; see the fetchers' tags)
differ only in their period. The generator is told how each series changed, and the verifier
drops a sentence that says "rose" or "grew" about figures that fell, or the other way round.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from app.schemas import Fact

Direction = Literal["up", "down", "same"]

# Words that only describe a change over time. Kept narrow on purpose: words such as "expand",
# "drop off" or "contract" have other meanings in a plan's instructions.
RISE_RE = re.compile(
    r"\b(?:rose|rise[sn]?|rising|gr[eo]w(?:s|n|ing|th)?|increas(?:e|es|ed|ing)|jump(?:s|ed|ing)?|"
    r"climb(?:s|ed|ing)?|surg(?:e|es|ed|ing)|soar(?:s|ed|ing)?|rebound(?:s|ed|ing)?|"
    r"(?:went|gone|go|goes|going)\s+up|up\s+from)\b"
    # Hindi
    r"|बढ|वृद्धि|उछाल",
    re.IGNORECASE,
)
FALL_RE = re.compile(
    r"\b(?:fell|fallen|falling|(?:a|the)\s+fall|declin(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|"
    r"dropped|dropping|shr(?:ink|inks|ank|unk|inking)|slump(?:s|ed|ing)?|plung(?:e|es|ed|ing)|"
    r"slid|sliding|dipped|(?:went|gone|go|goes|going)\s+down|down\s+from)\b"
    # Hindi
    r"|घट|गिर",
    re.IGNORECASE,
)


def series_key(fact: Fact) -> tuple[tuple[str, str], ...] | None:
    """What a fact measures, without its period. None for facts no fetcher tagged."""
    if not fact.tags.get("measure"):
        return None
    return tuple(sorted((k, v) for k, v in fact.tags.items() if k != "focus"))


def direction(first: Fact, last: Fact) -> Direction:
    if last.value > first.value:
        return "up"
    if last.value < first.value:
        return "down"
    return "same"


@dataclass(frozen=True)
class Change:
    first: Fact
    last: Fact

    @property
    def direction(self) -> Direction:
        return direction(self.first, self.last)

    @property
    def fraction(self) -> float | None:
        """(last - first) / first, or None when first is zero."""
        return (self.last.value - self.first.value) / self.first.value if self.first.value else None


def changes(facts: Mapping[str, Fact]) -> list[Change]:
    """Each series' change from one period to the next, in the order the facts are listed."""
    series: dict[tuple, list[Fact]] = defaultdict(list)
    for fact in facts.values():
        if (key := series_key(fact)) is not None:
            series[key].append(fact)
    out = []
    for group in series.values():
        group = sorted(group, key=lambda f: f.data_period)
        out += [Change(a, b) for a, b in zip(group, group[1:]) if a.data_period != b.data_period]
    return out


def cited_directions(ids: Iterable[str], facts: Mapping[str, Fact]) -> set[Direction]:
    """How the series a text cites moved.

    Two periods of one series: from the earliest to the latest cited. One period: from the
    period before it, when the facts have one ("grew to {f1}" compares f1 with the year before).
    """
    cited: dict[tuple, list[Fact]] = defaultdict(list)
    for i in dict.fromkeys(ids):
        if (fact := facts.get(i)) is not None and (key := series_key(fact)) is not None:
            cited[key].append(fact)
    out: set[Direction] = set()
    for key, group in cited.items():
        group = sorted(group, key=lambda f: f.data_period)
        first, last = group[0], group[-1]
        if first.data_period == last.data_period:
            earlier = [f for f in facts.values()
                       if series_key(f) == key and f.data_period < last.data_period]
            if not earlier:
                continue
            first = max(earlier, key=lambda f: f.data_period)
        out.add(direction(first, last))
    return out


def contradiction(text: str, ids: Iterable[str], facts: Mapping[str, Fact]) -> str | None:
    """Why the words of `text` disagree with how its cited figures moved, or None.

    `text` is the sentence without its placeholders. A sentence with both rising and falling
    words, or about series that moved both ways, is left alone. A sentence that says a figure
    rose or fell when the data has it for one year only ("the UAE market is growing, at {f5}")
    claims a change no figure shows.
    """
    rise, fall = RISE_RE.search(text), FALL_RE.search(text)
    if bool(rise) == bool(fall):
        return None
    moved = cited_directions(ids, facts)
    word = (rise or fall).group(0)
    if not moved and any(series_key(facts[i]) is not None for i in ids if i in facts):
        return f"says '{word}', but the data has only one year for the figures it cites"
    if rise and moved == {"down"}:
        return f"says '{rise.group(0)}', but the figures it cites went down"
    if fall and moved == {"up"}:
        return f"says '{fall.group(0)}', but the figures it cites went up"
    return None
