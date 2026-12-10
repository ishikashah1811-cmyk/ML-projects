"""Verifier: turns an LLM draft into a `Plan` where every number maps to a fetched fact.

It repairs rather than rejects. It drops the smallest piece that breaks a rule and
records why in a `VerificationReport`:

- A sentence or claim that names an unknown fact, or types a number itself, is dropped.
  Typing a number means a digit, '%', or a magnitude word (million, lakh, ...) outside a
  {fact_id} placeholder. Small numbers in words ("get three quotes") are allowed, since
  they are usually instructions, not data; the prompt forbids stating data that way. The
  business-model names B2B, B2C, D2C and C2C are not counted either.
- A year is backed when a figure the sentence cites is for that year ("{f1} in 2025").
- The product's own HS code (from the facts) may be written; a code spelled out digit by digit
  ("six three zero ...") counts as a number.
- A rule stated for every case ("mandatory for any export") is dropped: rules have exceptions.
- Wrong advice the model repeats (BIS for exports, an IEC required for services, "no export
  ban", demand with no figure, a reason for a change in the figures) is dropped: app/advice.py.
- When only a trailing clause breaks a rule, the clause is cut and the rest kept: "Apply for an
  IEC, which is mandatory for any export" becomes "Apply for an IEC." A clause with a condition
  ("but only if ...") is never cut, and what is left must still read as a sentence.
- Times and prices in words count as numbers: "takes a few weeks", "within a month", "free of
  cost", "duty-free". Fees, processing times and duties change and are easy to get wrong, so
  the plan names where to check them instead of stating them.
- A step whose description loses every sentence is told by its first action, if that passes;
  otherwise it is dropped. Steps that depended on a dropped step inherit its dependencies,
  so the order still holds. A step's first action and "done when" are checked the same way,
  but may end up empty without dropping the step.
- The summary is checked sentence by sentence, like a description.
- The take, the plain-words view shown before any figures, is checked the same way, and its
  reasons one by one; neither may cite a fact.
- The assessment's headline, reasons and risks are checked the same way. For export and
  import, a call other than 'unclear' must cite a fact in its headline or a reason after
  that check; otherwise the whole assessment is dropped, since a verdict on a trade that
  rests on no sourced data cannot stand. Local and national plans have no figures, so their
  call is the adviser's judgement, and the page says so.
- A sentence whose words say the figures rose when the cited facts fell, or the other way
  round ("rose from {f2} to {f1}" when f1 is lower), is dropped, and so is one that says a
  figure rose or fell when the data has it for one year only. See app/trends.py.
- A sentence that misstates what its figures measure is dropped: India's exports told as the
  buyer's imports, or a figure for one country told as another's. See app/figures.py.
- "Needs" items (documents, agencies) may not carry data or placeholders; a bad one is dropped.
- Titles and headings may not carry data. A bad step, framework or plan title falls back
  to a neutral one; a bad group heading drops the group.
- Step ids are cleaned to the Plan format. Unknown and self dependencies are removed, and
  a cycle is broken by removing its dependency that points forward in the list.
"""

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from app.advice import NO_CONTEXT, Context, wrong_advice
from app.draft import DraftAssessment, DraftFramework, DraftStep, PlanDraft
from app.figures import misdescribed, misranked
from app.language import DEFAULT_LANGUAGE, Language, tr
from app.schemas import (
    DEFAULT_DISCLAIMER,
    HOME_DISCLAIMER,
    PLACEHOLDER_RE,
    Assessment,
    Claim,
    ClaimGroup,
    Fact,
    FrameworkSection,
    Plan,
    Step,
    extract_fact_ids,
)
from app.trends import contradiction

UNSOURCED_NUMBER_RE = re.compile(
    # \d also matches Devanagari digits. The Hindi amount words have no \b: Python's \b does not
    # see Devanagari vowel signs as word characters. ("अरब", a billion, also means Arab: not listed.)
    r"\d|%|\b(?:per\s?cent|percent|hundreds?|thousands?|millions?|billions?|trillions?|lakhs?|crores?)\b"
    # Nukta letters can be one code point or two, so both spellings are matched.
    r"|ह(?:ज\u093c?|\u095b)ार|लाख|करो(?:ड\u093c?|\u095c)|प्रतिशत|(?:फ\u093c?|\u095e)ीसदी",
    re.IGNORECASE,
)
# Times and prices in words are numbers too: "it takes a few weeks", "registration is free of
# cost", "mangoes enter duty-free". They are what a model gets wrong most often, and they change,
# so the user is sent to the official source instead. "Get three quotes" is still fine: a count
# of things to do is an instruction, but a span of time or a price is a claim. English only,
# while Hindi plans are paused.
_NUMBER_WORDS = (r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|"
                 r"thirty|forty|fifty|sixty|ninety")
UNSOURCED_TIME_RE = re.compile(
    rf"\b(?:a\s+few|few|several|a\s+couple\s+of|couple\s+of|{_NUMBER_WORDS})"
    rf"(?:\s*(?:-|or|to)\s*(?:{_NUMBER_WORDS}))?(?:\s+more)?\s+(?:working\s+|business\s+|calendar\s+|full\s+)?"
    r"(?:minutes?|hours?|days?|weeks?|fortnights?|months?|quarters?|years?)\b"
    r"|\b(?:within|takes?|took|taking|in|for|up\s+to)\s+(?:about\s+|around\s+|roughly\s+|only\s+|just\s+|under\s+)?"
    r"(?:a|an|one)\s+(?:hour|day|week|fortnight|month|year)\b"
    r"|\bwithin\s+(?:minutes|hours)\b"
    # How fast an agency or a shipment moves is a claim; "reply the same day" and "get fruit to
    # Dubai within days of picking" are instructions, so only after these verbs.
    r"|\b(?:issued|approved|granted|processed|cleared|allotted|generated|delivered|ready|arrives?|happens?)\b"
    r"[^.;:]{0,40}?\b(?:the\s+same\s+day|the\s+next\s+day|overnight|instantly|immediately|at\s+once|"
    r"within\s+(?:days|weeks|months))\b"
    r"|\b(?:get|gets|receive|receives)\b[^.;:]{0,40}?\b(?:overnight|instantly|the\s+same\s+day)\b",
    re.IGNORECASE,
)
# A code spelled out digit by digit ("six three zero five one zero") is still a number.
_DIGIT_WORDS = r"zero|one|two|three|four|five|six|seven|eight|nine"
DIGIT_WORDS_RE = re.compile(rf"\b(?:{_DIGIT_WORDS})(?:[\s-]+(?:{_DIGIT_WORDS})){{2,}}\b", re.IGNORECASE)
# "Ten times the duty", "twice as much": a multiple is a number too. "Call three times" is not.
MULTIPLE_RE = re.compile(
    rf"\b(?:{_NUMBER_WORDS}|a\s+hundred|hundred)\s+times\s+(?:the|as|more|higher|bigger|larger|over|what|that)\b"
    r"|\btwice\s+(?:the|as|what|that)\b",
    re.IGNORECASE,
)
UNSOURCED_PRICE_RE = re.compile(
    r"\bfree\s+of\s+(?:cost|charge|duty|duties|tax)\b"
    r"|\b(?:for|is|are|it's|completely|totally)\s+free\b(?![\s-]+(?:trade|zone|sample))"
    r"|\bat\s+no\s+(?:extra\s+)?(?:cost|charge)\b|\bno\s+(?:fees?|charges?)\b|\bcosts?\s+nothing\b"
    r"|\bzero\s+(?:fees?|cost|duty|duties|tariffs?|tax)\b|\b(?:duty|tax|tariff)[-\s]free\b"
    r"|\b(?:small|low|nominal|minimal)\s+(?:fees?|charges?)\b"
    r"|\bno\s+(?:customs\s+|import\s+|export\s+|basic\s+)?(?:duty|duties|tariffs?|tax|taxes|gst)\b"
    # "Nil" is a rate; a "nil return" is a GST filing, an instruction.
    r"|\bnil\b(?!\s+returns?\b)"
    r"|\b(?:is|are)\s+(?:very\s+|quite\s+|fairly\s+)?(?:cheap|inexpensive|low[-\s]cost)\b",
    re.IGNORECASE,
)
# A rule stated for every case: "an IEC is mandatory for any export", "all importers must
# register". Indian rules have exceptions (by product, turnover, state, kind of business), so a
# plan says who needs something instead.
UNIVERSAL_RULE_RE = re.compile(
    r"\b(?:mandatory|compulsory|required|needed|necessary|obligatory)\s+(?:\w+\s+){0,4}?(?:for|in|on|by|of)\s+"
    r"(?:any|all|every)\b"
    r"|\b(?:any|all|every)\s+(?:\w+\s+){0,2}?(?:exports?|imports?|exporters?|importers?|business(?:es)?|"
    r"sellers?|shipments?|traders?)\s+(?:must|needs?|requires?)\b"
    r"|\bno\s+(?:\w+\s+){0,2}?(?:exporters?|importers?|business(?:es)?|sellers?|shipments?|traders?|one)\s+"
    r"(?:can|may|is\s+allowed\s+to)\b"
    r"|\balways\s+(?:need|needs|require|requires|have\s+to|has\s+to)\b|\bmust\s+always\b"
    r"|\b(?:must|mandatory|compulsory|required)\b[^.;:]{0,60}?\b(?:to|for|in)\s+(?:all|every|any)\s+"
    r"(?:countries|country|markets?|destinations?)\b",
    re.IGNORECASE,
)
YEAR_RE = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
# Business-model names with a digit in them. They never state a quantity, and Indian sellers
# use them all the time, so they are not counted as typed numbers.
BUSINESS_MODEL_RE = re.compile(r"(?<![\w-])(?:B2B|B2C|D2C|C2C)(?![\w-])", re.IGNORECASE)
SENTENCE_END_RE = re.compile(r"(?<=[.!?।])\s+")

DEFAULT_TITLE = "Your action plan"
STEP_TITLES = {
    "research": "Research",
    "production": "Make your product",
    "legal": "Licences and compliance",
    "logistics": "Logistics",
    "finance": "Finance",
    "sales": "Sales",
}
FRAMEWORK_TITLES = {
    "swot": "SWOT analysis",
    "porter": "Porter's Five Forces",
    "pestel": "PESTEL analysis",
    "market_snapshot": "Market snapshot",
    "unit_economics": "Unit economics",
}


@dataclass(frozen=True)
class Issue:
    where: str
    reason: str
    text: str
    """What was dropped or changed."""
    lost: bool = False
    """True when the user will not see this text at all (not a repair such as a new title)."""


@dataclass
class VerificationReport:
    issues: list[Issue] = field(default_factory=list)

    def add(self, where: str, reason: str, text: str, *, lost: bool = False) -> None:
        self.issues.append(Issue(where, reason, text, lost))

    @property
    def clean(self) -> bool:
        return not self.issues

    @property
    def lost(self) -> list[Issue]:
        """Sentences, claims, steps and notes that were dropped."""
        return [i for i in self.issues if i.lost]

    def summary(self, issues: Iterable[Issue] | None = None, limit: int | None = None) -> str:
        """One line per issue. With `limit`, the first ones and a count of the rest, so a
        prompt that quotes them stays within a free tier's per-minute token limit."""
        issues = list(self.issues if issues is None else issues)
        shown = issues if limit is None else issues[:limit]
        lines = [f"- {i.where}: {i.reason}: {_short(i.text)!r}" for i in shown]
        if len(issues) > len(shown):
            lines.append(f"- and {len(issues) - len(shown)} more like these")
        return "\n".join(lines)


FEEDBACK_LIMIT = 6
"""How many dropped parts a retry prompt quotes."""


def _short(text: str, size: int = 200) -> str:
    return text if len(text) <= size else text[: size - 1] + "…"


class VerificationError(ValueError):
    """Nothing usable survived verification."""

    def __init__(self, message: str, report: VerificationReport) -> None:
        super().__init__(message)
        self.report = report


def _product_codes(facts: Mapping[str, Fact]) -> re.Pattern[str] | None:
    """The HS codes the facts are for: a plan may name its product's code."""
    codes = sorted({c for f in facts.values() if len(c := f.tags.get("product", "")) >= 4 and c.isdigit()})
    return re.compile(rf"(?<!\d)(?:{'|'.join(codes)})(?!\d)") if codes else None


def problems(text: str, facts: Mapping[str, Fact], *, placeholders_allowed: bool = True,
             context: Context = NO_CONTEXT) -> list[str]:
    """Why `text` cannot be shown as is. Empty list means it is fine."""
    reasons = []
    ids = extract_fact_ids(text)
    if ids and not placeholders_allowed:
        reasons.append("data placeholder where none is allowed")
    elif unknown := [i for i in ids if i not in facts]:
        reasons.append(f"unknown fact {', '.join(unknown)}")
    bare = PLACEHOLDER_RE.sub(" ", text)
    # A year is backed when a figure the sentence cites is for that year: "{f1} in 2025".
    periods = {facts[i].data_period for i in ids if i in facts}
    counted = YEAR_RE.sub(lambda m: " " if m.group(0) in periods else m.group(0), bare)
    if codes := _product_codes(facts):
        counted = codes.sub(" ", counted)
    if m := (UNSOURCED_NUMBER_RE.search(BUSINESS_MODEL_RE.sub(" ", counted)) or MULTIPLE_RE.search(bare)
             or DIGIT_WORDS_RE.search(bare)):
        reasons.append(f"number not backed by a fact ('{m.group(0)}')")
    elif m := UNSOURCED_TIME_RE.search(bare):
        reasons.append(f"time not backed by a fact ('{m.group(0)}')")
    elif m := UNSOURCED_PRICE_RE.search(bare):
        reasons.append(f"price not backed by a fact ('{m.group(0)}')")
    elif m := UNIVERSAL_RULE_RE.search(bare):
        reasons.append(f"a rule stated for every case ('{m.group(0)}'): rules have exceptions, "
                       "so say who needs it")
    elif wrong := wrong_advice(bare, context, cites_fact=bool(ids)):
        reasons.append(wrong)
    if "{" in bare or "}" in bare:
        reasons.append("malformed placeholder")
    if not reasons and ids and (wrong := contradiction(bare, ids, facts) or misdescribed(bare, ids, facts)
                                or misranked(text, facts)):
        reasons.append(wrong)
    return reasons


# A clause that can go without changing what the rest of the sentence says: "Apply for an
# IEC, which is mandatory for any export" keeps "Apply for an IEC." Conditions stay or go
# with the sentence: "You can export, but only with a licence" is never cut to "You can export."
CLAUSE_RE = re.compile(
    r"\s*(?:,|;|\s[–—-])\s+(?=(?:and\s+)?(?:which|who|that\s+is|showing|indicating|suggesting|"
    r"signall?ing|signals|reflecting|pointing|highlighting|demonstrating|meaning|implying|a\s+sign|"
    r"the\s+(?:\w+\s+)?(?:mandatory|required|compulsory|registration|code|licen[cs]e|certificate)|"
    r"it\s+is|it's|this\s+is|as|since|because|mandatory|required|needed|compulsory|necessary)\b)",
    re.IGNORECASE,
)
CONDITION_TAIL_RE = re.compile(
    r"\b(?:but|except|unless|only|if|provided|as\s+long\s+as|subject\s+to|although|though|however|while)\b",
    re.IGNORECASE,
)
# What is left must still read as a sentence: an instruction, or something with a verb.
FINITE_RE = re.compile(
    r"\b(?:is|are|was|were|has|have|had|will|would|can|could|may|might|must|should|do|does|did|need|"
    r"needs|gets?|gives?|lets?|helps?|makes?|takes?|shows?|covers?|means|buys?|sells?|offers?|requires?|"
    r"accounts?|rose|fell|grew|went|stood|reached)\b|\b\w{3,}ed\b",
    re.IGNORECASE,
)
IMPERATIVE_RE = re.compile(
    r"^\W*(?:then\s+|first,?\s+|next,?\s+)?(?:apply|register|get|obtain|contact|check|ask|visit|submit|file|"
    r"open|find|choose|pick|select|prepare|book|send|create|set|use|join|list|research|confirm|draft|ensure|"
    r"arrange|hire|engage|request|start|make|keep|plan|identify|secure|sign|label|pack|ship|test|call|"
    r"email|search|review|write|design|print|buy|source|meet|attend|calculate|compare|decide|enrol|enroll|"
    r"upload|consult|talk|speak|share|post|reach|follow|track|collect|agree|negotiate)\b",
    re.IGNORECASE,
)


def trimmed(sentence: str, ok: Callable[[str], bool]) -> str | None:
    """`sentence` without the trailing clause that breaks a rule, when what is left still
    reads as a sentence and passes `ok`; otherwise None. The longest such head is kept.

    A clause that cites a figure is never cut: the figure backs the rest, and the checks of
    what a figure means need it ("US imports are sizable, a clear market ({f5})" must not
    become "US imports are sizable.")."""
    for m in reversed(list(CLAUSE_RE.finditer(sentence))):
        head, tail = sentence[: m.start()].rstrip(" ,;:–—-"), sentence[m.start():]
        if len(head.split()) < 3 or CONDITION_TAIL_RE.search(tail) or PLACEHOLDER_RE.search(tail):
            continue
        if not (FINITE_RE.search(head) or IMPERATIVE_RE.search(head)):
            continue
        if ok(head := head + "."):
            return head
    return None


def _check(text: str, facts: Mapping[str, Fact], where: str, report: VerificationReport, *,
           placeholders_allowed: bool = True, context: Context = NO_CONTEXT) -> str | None:
    """`text` if it passes, else without the clause that broke a rule, else None. Each
    change is recorded in `report`."""
    reasons = problems(text, facts, placeholders_allowed=placeholders_allowed, context=context)
    if not reasons:
        return text
    head = trimmed(text, lambda t: not problems(t, facts, placeholders_allowed=placeholders_allowed,
                                                 context=context))
    if head is None:
        report.add(where, "; ".join(reasons), text, lost=True)
        return None
    report.add(where, f"clause removed: {'; '.join(reasons)}", text[len(head) - 1:].strip(" ,;"))
    return head


def verify(
    draft: PlanDraft,
    facts: Mapping[str, Fact],
    *,
    query: str,
    gaps: Iterable[str] = (),
    direction: str = "export",
    language: Language = DEFAULT_LANGUAGE,
    services: bool = False,
) -> tuple[Plan, VerificationReport]:
    """Build the Plan from `draft`. `gaps` are code-made insufficient-data notes, kept as is.
    `direction` is the user's path; only export and import verdicts must cite a fact.
    `services` says the user sells a service, for the checks in app/advice.py."""
    report = VerificationReport()
    context = Context(direction=direction, services=services)
    steps = _verify_steps(draft.steps, facts, report, context)
    if not steps:
        raise VerificationError("no step survived verification", report)
    trade = direction in ("export", "import")
    plan = Plan(
        query=query,
        direction=direction,
        title=_clean_title(draft.title, DEFAULT_TITLE, "plan title", facts, report, context),
        # The take comes before any figures, so it may not cite one either.
        take=keep_sentences(draft.take, facts, "take", report, placeholders_allowed=False, context=context),
        take_why=_keep_plain(draft.take_why, facts, "take reason", report, context),
        summary=keep_sentences(draft.summary, facts, "summary", report, context=context),
        assessment=_verify_assessment(draft.assessment, facts, report,
                                      needs_fact=trade, context=context),
        steps=steps,
        frameworks=_verify_frameworks(draft.frameworks, facts, report, context),
        facts=dict(facts),
        insufficient_data=_verify_gaps(gaps, draft.insufficient_data, facts, report, context),
        disclaimers=[tr(DEFAULT_DISCLAIMER if trade else HOME_DISCLAIMER, language)],
        language=language,
    )
    if language != "en":  # the fallback titles are English
        plan.title = tr(plan.title, language)
        for step in plan.steps:
            step.title = tr(step.title, language)
        for framework in plan.frameworks:
            framework.title = tr(framework.title, language)
    return plan, report


def _keep_plain(items: Iterable[str], facts: Mapping[str, Fact], where: str,
                report: VerificationReport, context: Context = NO_CONTEXT) -> list[str]:
    """Items that state no number and cite no fact; the others are cut or dropped."""
    kept = []
    for item in items:
        item = item.strip()
        if item and (item := _check(item, facts, where, report, placeholders_allowed=False, context=context)):
            kept.append(item)
    return kept


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _clean_title(text: str, fallback: str, where: str, facts: Mapping[str, Fact],
                 report: VerificationReport, context: Context = NO_CONTEXT) -> str:
    text = text.strip()
    reasons = problems(text, facts, placeholders_allowed=False, context=context) if text else ["empty"]
    if reasons:
        report.add(where, f"replaced with '{fallback}': {'; '.join(reasons)}", text)
        return fallback
    return text


def keep_sentences(text: str, facts: Mapping[str, Fact], where: str,
                    report: VerificationReport, *, placeholders_allowed: bool = True,
                    context: Context = NO_CONTEXT) -> str:
    """The sentences of `text` that pass, some without a clause that broke a rule."""
    kept = []
    for sentence in SENTENCE_END_RE.split(text.strip()):
        if sentence and (sentence := _check(sentence, facts, where, report,
                                            placeholders_allowed=placeholders_allowed, context=context)):
            kept.append(sentence)
    return " ".join(kept)


# The model sometimes writes the verdict's code name into the headline: "Promising_if - ...".
VERDICT_LEAD_RE = re.compile(r"^\s*(?:promising(?:[_\s]+if)?|hard|unclear)\s*[\u2013\u2014:-]\s*", re.IGNORECASE)
VERDICT_CODE_RE = re.compile(r"\b([Pp])romising_if\b")


def _clean_headline(text: str) -> str:
    text = VERDICT_CODE_RE.sub(r"\1romising if", text)
    if m := VERDICT_LEAD_RE.match(text):
        rest = text[m.end():]
        text = rest[:1].upper() + rest[1:]
    return text


def _verify_assessment(draft: DraftAssessment | None, facts: Mapping[str, Fact],
                       report: VerificationReport, *, needs_fact: bool = True,
                       context: Context = NO_CONTEXT) -> Assessment | None:
    if draft is None:
        return None

    def keep_each(items: Iterable[str], where: str) -> list[str]:
        kept = (keep_sentences(text, facts, where, report, context=context) for text in items)
        return [text for text in kept if text]

    headline = keep_sentences(_clean_headline(draft.headline), facts, "assessment headline", report,
                              context=context)
    reasons = keep_each(draft.reasons, "assessment reason")
    risks = keep_each(draft.risks, "assessment risk")
    if not headline and not reasons:
        report.add("assessment", "dropped: no headline or reason survived", draft.verdict, lost=True)
        return None
    if needs_fact and draft.verdict != "unclear" and not any(extract_fact_ids(t) for t in [headline, *reasons]):
        report.add("assessment",
                   f"dropped: the verdict '{draft.verdict}' cites no fact; cite one in the headline or "
                   "a reason, or use 'unclear'", headline or reasons[0], lost=True)
        return None
    return Assessment(verdict=draft.verdict, headline=headline, reasons=reasons, risks=risks)


def _keep_labels(items: Iterable[str], facts: Mapping[str, Fact], where: str,
                 report: VerificationReport, context: Context = NO_CONTEXT) -> list[str]:
    """Short names such as documents or agencies: no data, no placeholders, no repeats."""
    out: list[str] = []
    for item in (i.strip() for i in items):
        if not item or item.casefold() in (o.casefold() for o in out):
            continue
        if reasons := problems(item, facts, placeholders_allowed=False, context=context):
            report.add(where, "; ".join(reasons), item, lost=True)
        else:
            out.append(item)
    return out


def _verify_steps(draft_steps: list[DraftStep], facts: Mapping[str, Fact],
                  report: VerificationReport, context: Context = NO_CONTEXT) -> list[Step]:
    # Clean ids. `lookup` maps what the model may write in depends_on to the clean id.
    ids: list[str] = []
    lookup: dict[str, str] = {}
    for n, step in enumerate(draft_steps, 1):
        base = _slug(step.id) or f"s{n}"
        cid, k = base, 2
        while cid in ids:
            cid, k = f"{base}_{k}", k + 1
        if cid != step.id:
            report.add(f"step '{step.id}'", "id changed to fit the plan format", cid)
        ids.append(cid)
        lookup.setdefault(step.id, cid)
        lookup.setdefault(base, cid)

    survivors: dict[str, dict] = {}
    for step, cid in zip(draft_steps, ids, strict=True):
        where = f"step '{cid}'"
        description = keep_sentences(step.description, facts, where, report, context=context)
        first_action = keep_sentences(step.first_action, facts, f"{where} first action", report,
                                      context=context)
        if not description and first_action:
            # "Get your IEC" loses its one sentence, "an IEC is mandatory for any export", but
            # its first action still says what to do: keep the step, told by that action.
            report.add(where, "description replaced by the step's first action", first_action)
            description, first_action = first_action, ""
        if not description:
            report.add(where, "step dropped: no sentence survived", step.title, lost=True)
            continue
        title = _clean_title(step.title, STEP_TITLES[step.kind], f"{where} title", facts, report, context)
        survivors[cid] = {
            "title": title,
            "kind": step.kind,
            "description": description,
            "first_action": first_action,
            "done_when": keep_sentences(step.done_when, facts, f"{where} done when", report, context=context),
            "needs": _keep_labels(step.needs, facts, f"{where} needs", report, context),
        }

    deps: dict[str, list[str]] = {}
    for step, cid in zip(draft_steps, ids, strict=True):
        deps[cid] = []
        for dep in step.depends_on:
            target = lookup.get(dep) or lookup.get(_slug(dep))
            if target is None or target == cid:
                if cid in survivors:
                    why = "unknown step" if target is None else "itself"
                    report.add(f"step '{cid}'", f"dependency on {why} removed", dep)
            elif target not in deps[cid]:
                deps[cid].append(target)

    def resolve(sid: str) -> list[str]:
        """Dependencies of `sid`, looking through dropped steps to the ones they needed."""
        out, seen, queue = [], {sid}, list(deps[sid])
        while queue:
            d = queue.pop(0)
            if d in survivors:
                if d != sid and d not in out:
                    out.append(d)
            elif d not in seen:
                seen.add(d)
                queue.extend(deps[d])
        return sorted(out, key=ids.index)

    order = [cid for cid in ids if cid in survivors]
    final = {sid: resolve(sid) for sid in order}

    # Going round a cycle, list positions cannot only go down, so some dependency in it
    # points to a later step. That one contradicts the model's own ordering: remove it.
    pos = {sid: i for i, sid in enumerate(order)}
    while (cycle := _find_cycle(final)) is not None:
        for a, b in zip(cycle, cycle[1:] + cycle[:1], strict=True):  # a depends on b
            if pos[b] > pos[a]:
                final[a].remove(b)
                report.add(f"step '{a}'", "circular dependency removed", b)
                break

    return [Step(id=sid, depends_on=final[sid], **survivors[sid]) for sid in order]


def _find_cycle(deps: dict[str, list[str]]) -> list[str] | None:
    """Some cycle as [a, b, ..., z] where each depends on the next and z depends on a."""
    state: dict[str, str] = {}
    path: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = "open"
        path.append(node)
        for nxt in deps[node]:
            if state.get(nxt) == "open":
                return path[path.index(nxt):]
            if nxt not in state and (found := visit(nxt)):
                return found
        state[node] = "done"
        path.pop()
        return None

    for node in deps:
        if node not in state and (found := visit(node)):
            return found
    return None


def _verify_frameworks(draft_frameworks: list[DraftFramework], facts: Mapping[str, Fact],
                       report: VerificationReport, context: Context = NO_CONTEXT) -> list[FrameworkSection]:
    out = []
    for fw in draft_frameworks:
        groups = []
        for group in fw.groups:
            heading = group.heading.strip()
            where = f"{fw.framework} / {heading or '(no heading)'}"
            reasons = problems(heading, facts, placeholders_allowed=False, context=context) if heading else ["empty"]
            if reasons:
                report.add(where, f"group dropped: bad heading: {'; '.join(reasons)}", heading, lost=True)
                continue
            claims = []
            for text in (t.strip() for t in group.claims):
                if text and (text := _check(text, facts, where, report, context=context)):
                    claims.append(Claim(text=text))
            if claims:
                groups.append(ClaimGroup(heading=heading, claims=claims))
            else:
                report.add(where, "group dropped: no claim survived", heading, lost=True)
        if not groups:
            report.add(fw.framework, "framework dropped: no group survived", fw.title, lost=True)
            continue
        title = _clean_title(fw.title, FRAMEWORK_TITLES[fw.framework], f"{fw.framework} title",
                             facts, report, context)
        out.append(FrameworkSection(framework=fw.framework, title=title, groups=groups))
    return out


def _verify_gaps(gaps: Iterable[str], llm_items: list[str], facts: Mapping[str, Fact],
                 report: VerificationReport, context: Context = NO_CONTEXT) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    def keep(item: str) -> None:
        if item.casefold() not in seen:
            seen.add(item.casefold())
            out.append(item)

    for item in gaps:
        keep(item)
    for item in (i.strip() for i in llm_items):
        if not item:
            continue
        if reasons := problems(item, facts, placeholders_allowed=False, context=context):
            report.add("insufficient data", "; ".join(reasons), item, lost=True)
        else:
            keep(item)
    return out
