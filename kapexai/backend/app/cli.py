"""Try the pipeline from a terminal.

    python -m app.cli --check-data                     # download Comtrade's code lists; no API key
    python -m app.cli --facts-only "..."               # live Comtrade figures; no API key
    python -m app.cli --questions "..."                # what /intake would ask
    python -m app.cli --product 100630 --market GBR "..."   # answer those questions
    python -m app.cli "I want to export mangoes from India to Dubai"
    python -m app.cli --json "..."
    python -m app.cli -o plan.txt "..."                # save to a UTF-8 file instead of printing
"""

import argparse
import logging
import sys
from collections.abc import Mapping
from pathlib import Path

from app.generator import describe_intent
from app.intake import Intake
from app.llm import LLMError
from app.pipeline import Evidence, OutOfScope, PlanningFailed, default_pipeline
from app.planner import NOT_SURE, OTHER_PRODUCT, Answers, UnknownAnswer
from app.reference import ReferenceStore, ReferenceUnavailable
from app.schemas import PLACEHOLDER_RE, VERDICT_LABELS, Fact, Plan
from app.settings import load_env


def format_sources(facts: Mapping[str, Fact]) -> list[str]:
    return ["Sources"] + [f"  [{f.id}] {f.label}: {f.exact()}. {f.source_name}, {f.url}"
                          for f in facts.values()]


def render(plan: Plan, text: str) -> str:
    """Like Plan.render(), with each value marked by its id in the source list: "27 million USD
    (2025) [f5]"."""
    return PLACEHOLDER_RE.sub(lambda m: f"{plan.facts[m.group(1)].display()} [{m.group(1)}]", text)


def format_gaps(gaps: list[str]) -> list[str]:
    return ["We could not find reliable data for"] + [f"  - {item}" for item in gaps]


def format_evidence(evidence: Evidence) -> str:
    lines = ["Understood as", describe_intent(evidence.intent), ""]
    if evidence.intent.product_candidates:
        lines.append("Several products fit. Pick one with --product CODE:")
        lines += [f"  {p.code}  {p.description}" for p in evidence.intent.product_candidates]
        lines.append("")
    lines += format_sources(evidence.facts) if evidence.facts else ["No facts fetched."]
    if evidence.gaps:
        lines += [""] + format_gaps(evidence.gaps)
    return "\n".join(lines)


def format_intake(intake: Intake) -> str:
    if intake.status == "out_of_scope":
        return f"Out of scope: {intake.message}"
    u = intake.understood
    lines = [f"Status: {intake.status}", f"Path: {u.direction}"]
    if u.product_words:
        lines.append(f"What you sell: {u.product_words}")
    if u.city:
        lines.append(f"City or town: {u.city}")
    if u.direction in ("export", "import"):
        lines += [f"Product: {f'{u.product.name} (HS {u.product.key})' if u.product else 'not matched'}",
                  f"Counterpart: {f'{u.counterpart.name} ({u.counterpart.key})' if u.counterpart else 'none'}"]
    for q in intake.questions:
        flag = "--" + q.id.replace("_", "-")
        lines += ["", f"{q.text} ({'required' if q.required else 'optional'}, answer with {flag})"]
        if q.kind == "choice":
            shown = q.options[:12]
            lines += [f"  {o.value:<10} {o.label}" for o in shown]
            if len(q.options) > len(shown):
                lines.append(f"  ... and {len(q.options) - len(shown)} more")
    return "\n".join(lines)


def check_data() -> str:
    data = ReferenceStore().get()
    lines = [f"{len(data.products)} products, {len(data.reporters)} reporter and "
             f"{len(data.partners)} partner countries loaded from UN Comtrade.", ""]
    for text in ("fresh mangoes", "basmati rice", "cotton t-shirts"):
        match = data.product_index.match(text)
        found = [match.product] if match.product else list(match.candidates)
        shown = "; ".join(f"{p.code} {p.description}" for p in found[:3]) or "no match"
        lines.append(f"'{text}' -> {shown}")
    for key in ("IND", "ARE", "GBR"):
        country = data.country(key)
        shown = f"{country.name} (Comtrade code {country.code})" if country else "not found"
        lines.append(f"{key} -> {shown}")
    return "\n".join(lines)


def format_plan(plan: Plan) -> str:
    lines = [plan.title, "=" * len(plan.title), ""]
    if plan.summary:
        lines += [render(plan, plan.summary), ""]
    if a := plan.assessment:
        lines.append(f"Our assessment: {VERDICT_LABELS[a.verdict]}")
        if a.headline:
            lines.append(f"  {render(plan, a.headline)}")
        lines += [f"  Why: {render(plan, r)}" for r in a.reasons]
        lines += [f"  Risk: {render(plan, r)}" for r in a.risks]
        lines.append("")
    for n, step in enumerate(plan.steps, 1):
        after = f"  (after {', '.join(step.depends_on)})" if step.depends_on else ""
        lines += [f"{n}. [{step.kind}] {step.title}  <{step.id}>{after}",
                  f"   {render(plan, step.description)}"]
        if step.first_action:
            lines.append(f"   First: {render(plan, step.first_action)}")
        if step.done_when:
            lines.append(f"   Done when: {render(plan, step.done_when)}")
        if step.needs:
            lines.append(f"   You'll need: {'; '.join(step.needs)}")
        lines.append("")
    for fw in plan.frameworks:
        lines += [fw.title, "-" * len(fw.title)]
        for group in fw.groups:
            lines.append(f"{group.heading}:")
            lines += [f"  - {render(plan, c.text)}" for c in group.claims]
        lines.append("")
    if plan.facts:
        lines += format_sources(plan.facts) + [""]
    if plan.insufficient_data:
        lines += format_gaps(plan.insufficient_data) + [""]
    lines += plan.disclaimers
    return "\n".join(lines)


def emit(text: str, output: str | None) -> None:
    if output:
        path = Path(output)
        path.write_text(text + "\n", encoding="utf-8")
        print(f"Saved to {path.resolve()}")
    else:
        print(text)


def main(argv: list[str] | None = None) -> int:
    # Redirected output on Windows uses a legacy code page (cp1252) that lacks characters the
    # LLM writes, such as the non-breaking hyphen: show "?" for those instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description="Generate a KapexAI plan for one query.")
    parser.add_argument("query", nargs="?")
    parser.add_argument("--json", action="store_true", help="print the Plan JSON")
    parser.add_argument("--check-data", action="store_true",
                        help="download Comtrade's code lists and show a few lookups; no API key needed")
    parser.add_argument("--facts-only", action="store_true",
                        help="stop after fetching facts; reads the query without Claude")
    parser.add_argument("--questions", action="store_true", help="show what /intake would ask")
    parser.add_argument("--product", help=f"an HS code from the questions, or '{OTHER_PRODUCT}'")
    parser.add_argument("--product-query", help="describe the product in your own words")
    parser.add_argument("--market", help=f"a country code from the questions (e.g. GBR), or '{NOT_SURE}'")
    parser.add_argument("--direction", choices=["local", "national", "export", "import"],
                        help="where you sell: your city, across India, or abroad")
    parser.add_argument("--city", help="your city or town, for a local business")
    parser.add_argument("--language", choices=["en", "hi"], default="en",
                        help="write the questions and the plan in English or Hindi")
    parser.add_argument("-o", "--output", metavar="FILE", help="write to FILE (UTF-8) instead of the screen")
    parser.add_argument("-v", "--verbose", action="store_true", help="log what the verifier dropped")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)
    load_env()

    try:
        if args.check_data:
            emit(check_data(), args.output)
            return 0
        if not args.query:
            parser.error("a query is required")
        answers = Answers(product=args.product, product_query=args.product_query,
                          market=args.market, direction=args.direction, city=args.city)
        if args.facts_only:
            emit(format_evidence(default_pipeline(use_llm=False).facts(args.query, answers, args.language)),
                 args.output)
            return 0
        pipeline = default_pipeline()
        if args.questions:
            emit(format_intake(pipeline.intake(args.query, answers, args.language)), args.output)
            return 0
        result = pipeline.run(args.query, answers, args.language)
    except OutOfScope as e:
        print(f"Out of scope: {e.reason}", file=sys.stderr)
        return 1
    except (UnknownAnswer, ReferenceUnavailable, LLMError, PlanningFailed) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    emit(result.plan.model_dump_json(indent=2) if args.json else format_plan(result.plan), args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
