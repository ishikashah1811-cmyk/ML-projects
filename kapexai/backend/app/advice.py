"""Wrong advice the model gives often enough that code checks for it.

The number check (app/verifier.py) keeps unsourced figures out of a plan. These checks keep
out a handful of rules and claims the model got wrong again and again in the live test
(evals/). Each one is narrow, and each rule behind it was checked against the official text
or a reliable summary of it:

- BIS certification in an export plan. Quality Control Orders cover goods sold or imported
  in India and exempt goods made for export; the buying country's rules apply instead.
- An IEC called required for a service export. DGFT: "For services exports, IEC shall not
  be necessary except when the service provider is taking benefits under the Foreign Trade
  Policy" (and the proviso to section 7 of the FTDR Act). Goods still need one.
- Names of registrations that do not exist, such as a "Service Export Code".
- NRE and NRO accounts for an Indian business's foreign income. They are for non-resident
  Indians; a resident exporter is paid into its current account or an EEFC account (RBI).
- "GST exempt" for exports. Exports are zero-rated: the exporter pays no tax on them and
  can claim refunds of input tax, which "exempt" does not allow.
- A product called free of bans or restrictions. Bans, minimum export prices and export
  duties change often (onions and rice, for a start), so the plan sends the user to DGFT's
  current notifications instead.
- Demand claimed with no figure behind it ("there is steady demand for papad in Indore"), and
  in local and national plans, which have no figures, a market's size ("a sizable online
  market for Banarasi sarees").
- A reason given for a change in the figures ("imports fell, which signals weaker demand").
  The data shows that a figure moved, not why: India's solar imports fell while installations
  grew, because more panels were made in India.

`wrong_advice` returns the reason a sentence breaks one of these, or None. The verifier
drops the sentence, or only the clause that breaks it (see `trimmed` in app/verifier.py).
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Context:
    """What the checks need to know about the plan a sentence belongs to."""

    direction: str | None = None
    """local, national, export or import; None when unknown."""
    services: bool = False
    """The user sells a service, not goods."""


NO_CONTEXT = Context()

BIS_RE = re.compile(r"\bBIS\b|\bBureau\s+of\s+Indian\s+Standards\b|\bISI\s+mark\b")
NEGATED_RE = re.compile(r"\b(?:not|no|never|doesn't|don't|isn't|aren't|neither|nor)\b", re.IGNORECASE)

IEC_RE = re.compile(r"\bIEC\b|\bImport(?:er)?[-\s‑]+(?:and\s+)?Export(?:er)?\s+Code\b", re.IGNORECASE)
SERVICE_RE = re.compile(r"\bservices?\b|\bsoftware\b|\bfreelanc|\bconsult", re.IGNORECASE)
GOODS_RE = re.compile(r"\bgoods\b", re.IGNORECASE)
REQUIRED_RE = re.compile(r"\b(?:required|requires?|mandatory|compulsory|necessary|needed|needs?|must)\b",
                         re.IGNORECASE)
CONDITION_RE = re.compile(r"\b(?:only|if|unless|when|whether|benefits?|incentives?|schemes?|claim)\b",
                          re.IGNORECASE)

INVENTED_RE = re.compile(r"\bService\s+Export(?:er)?\s+Code\b", re.IGNORECASE)

NR_ACCOUNT_RE = re.compile(r"\bNR[EO]\b|\bnon[-\s]resident\s+(?:external|ordinary)\b", re.IGNORECASE)

GST_RE = re.compile(r"\bGST\b|\bgoods\s+and\s+services\s+tax\b", re.IGNORECASE)
EXEMPT_RE = re.compile(r"\bexempt(?:ed|ion|s)?\b", re.IGNORECASE)
EXPORT_RE = re.compile(r"\bexport(?:s|ed|ing)?\b", re.IGNORECASE)

NO_BAN_RE = re.compile(
    r"\bno\s+(?:\w+\s+){0,2}?(?:bans?|restrictions?|prohibitions?|curbs?)\b"
    r"|\bnot\s+(?:currently\s+|now\s+)?(?:banned|restricted|prohibited)\b"
    r"|\b(?:freely|fully)\s+(?:exportable|importable|allowed|permitted|exported|imported)\b"
    r"|\bfree\s+to\s+(?:export|import)\b"
    r"|\b(?:is|are)\s+(?:currently\s+|now\s+)?(?:allowed|permitted)\s+(?:for\s+)?(?:export|import)\b"
    r"|\bban\s+(?:was|has\s+been|is)\s+(?:lifted|removed|over)\b",
    re.IGNORECASE,
)
# "Check that no ban applies" is an instruction, not a claim.
CHECKING_RE = re.compile(
    r"^\W*(?:first,?\s+)?(?:check|confirm|verify|make\s+sure|find\s+out|see|look\s+up|ask|review)\b|\bwhether\b",
    re.IGNORECASE,
)

DEMAND_RE = re.compile(
    r"\b(?:steady|strong|high|clear|growing|rising|huge|large|big|solid|good|proven|ready|real|"
    r"reduced|falling|weak|weaker|soft|softer|softening|low|declining|tight|tighter|robust|healthy|booming|"
    r"increasing|existing|sustained)\s+(?:global\s+|local\s+|market\s+|consumer\s+|overseas\s+)?demand\b"
    r"|\bdemand\s+(?:is|remains|has\s+been|may\s+continue\s+to|continues\s+to|will)\s+"
    r"(?:high|strong|steady|grow|growing|rise|rising|soft|soften|weak|fall|falling|there)\b"
    r"|\bdemand\s+exists\b|\bthere\s+(?:is|are)\s+(?:a\s+)?(?:\w+\s+){0,2}?demand\b"
    r"|\blarge\s+(?:base|number)\s+of\s+(?:buyers|customers)\b",
    re.IGNORECASE,
)
# Local and national plans have no figures at all, so a market's size is never backed there.
MARKET_SIZE_RE = re.compile(
    r"\b(?:sizable|sizeable|large|big|huge|growing|strong|booming|thriving|ready|untapped)\s+(?:\w+\s+)?market\b",
    re.IGNORECASE,
)
# "Find out whether there is demand" is an instruction.
DEMAND_CHECK_RE = re.compile(
    r"\b(?:whether|if|test|tests|testing|check|checking|find\s+out|measure|see|confirm|verify|research|ask)\b",
    re.IGNORECASE,
)
CHANGE_RE = re.compile(
    r"\b(?:rose|risen|rising|grew|grown|growing|growth|increased?|increasing|fell|fallen|falling|"
    r"declined?|declining|dropped|drop|decreased?|contraction|contracted|shrank|shrinking|expanded|"
    r"expanding|dip|rise|fall)\b",
    re.IGNORECASE,
)
CAUSE_RE = re.compile(
    r"\b(?:shows|showing|indicat(?:es|ing)|suggest(?:s|ing)|signall?(?:s|ing)?|signal|reflect(?:s|ing)|"
    r"points?\s+to|pointing\s+to|a\s+sign\s+of|means|meaning|because\s+of|due\s+to|driven\s+by|thanks\s+to|"
    r"as\s+a\s+result\s+of)\b[^.;]{0,50}?"
    r"\b(?:demand|interest|competition|competitive|prices?|pricing|appetite|popularity|pressure|"
    r"potential|market\s+share|consumption|saturation)\b",
    re.IGNORECASE,
)


def wrong_advice(text: str, context: Context = NO_CONTEXT, *, cites_fact: bool = False) -> str | None:
    """Why `text` gives one of the wrong pieces of advice above, or None.

    `text` has its placeholders taken out; `cites_fact` says whether it had any."""
    if context.direction == "export" and BIS_RE.search(text) and not NEGATED_RE.search(text):
        return ("BIS certification is for goods sold or imported in India, not for exports: "
                "the buying country's rules apply")
    if (IEC_RE.search(text) and REQUIRED_RE.search(text) and not CONDITION_RE.search(text)
            and (context.services or SERVICE_RE.search(text)) and not GOODS_RE.search(text)):
        return ("a service exporter needs an IEC only to claim Foreign Trade Policy benefits: "
                "say that, not that it is required")
    if m := INVENTED_RE.search(text):
        return f"names a registration that does not exist ('{m.group(0)}')"
    if NR_ACCOUNT_RE.search(text):
        return ("NRE and NRO accounts are for non-resident Indians: a business in India is paid "
                "into its current account or an EEFC account")
    if GST_RE.search(text) and EXEMPT_RE.search(text) and EXPORT_RE.search(text):
        return "exports are zero-rated under GST, not exempt"
    if (m := NO_BAN_RE.search(text)) and not CHECKING_RE.search(text):
        return (f"says the trade is free of bans or limits ('{m.group(0)}'): they change often, "
                "so send the user to DGFT's current notifications")
    if not cites_fact and (m := DEMAND_RE.search(text)) and not DEMAND_CHECK_RE.search(text):
        return f"claims demand with no figure behind it ('{m.group(0)}')"
    if (context.direction in ("local", "national") and (m := MARKET_SIZE_RE.search(text))
            and not DEMAND_CHECK_RE.search(text)):
        return f"claims a market's size with no figure behind it ('{m.group(0)}')"
    if CHANGE_RE.search(text) and (m := CAUSE_RE.search(text)):
        return f"says why a figure changed ('{m.group(0)}'), but the data only shows that it did"
    return None


TRADE = ("export", "import")
# (paths a rule is for, the rule). A rule that does not concern the path stays out of its
# prompt: a local shop told about export bans starts sending people to DGFT.
_RULES = (
    (TRADE, ("BIS certification is for goods sold or imported in India. Exports do not need it: "
             "the buying country's rules apply.")),
    (TRADE, ("A service exporter needs an IEC only to claim Foreign Trade Policy benefits. Never "
             "call it required for services. There is no \"Service Export Code\".")),
    (("export",), ("A business in India is paid from abroad into its current account or an EEFC "
                   "account. NRE and NRO accounts are for non-resident Indians.")),
    (("export",), "Exports are zero-rated under GST, not exempt."),
    (TRADE, ("A business that imports or exports food needs an FSSAI central licence, whatever its "
             "size; the basic FSSAI registration is for small food businesses that sell in India.")),
    (TRADE, ("Export and import bans, minimum export prices and export duties change often. Never "
             "say a product has no ban or is free to export or import: tell the user to check "
             "DGFT's current notifications.")),
    (("local", "national", *TRADE), ("Do not claim there is demand for something, or how big its "
                                     "market is, unless a fact shows it. When none does, say how "
                                     "the user can test demand.")),
    (TRADE, ("When a figure rose or fell, say so, but not why (demand, prices, competition): the "
             "data does not say why.")),
)


def prompt_rules(direction: str) -> str:
    """The mistakes to avoid on this path, for a prompt."""
    rules = [text for paths, text in _RULES if direction in paths]
    return "Mistakes to avoid (each is deleted if written):\n" + "\n".join(f"- {r}" for r in rules)
