"""Try the pipeline from a terminal.

    python -m app.cli "I want to export mangoes from India to Dubai"
    python -m app.cli --json "..."
"""

import argparse
import logging
import sys

from app.fetchers import ComtradeFetcher
from app.generator import ActionPathGenerator, LLMError
from app.pipeline import PlanningFailed, PlanPipeline
from app.schemas import Plan


def format_plan(plan: Plan) -> str:
    lines = [plan.title, "=" * len(plan.title), ""]
    for n, step in enumerate(plan.steps, 1):
        after = f"  (after {', '.join(step.depends_on)})" if step.depends_on else ""
        lines += [f"{n}. [{step.kind}] {step.title}  <{step.id}>{after}",
                  f"   {plan.render(step.description)}", ""]
    for fw in plan.frameworks:
        lines += [fw.title, "-" * len(fw.title)]
        for group in fw.groups:
            lines.append(f"{group.heading}:")
            lines += [f"  - {plan.render(c.text)}" for c in group.claims]
        lines.append("")
    if plan.facts:
        lines.append("Sources")
        lines += [f"  {{{f.id}}} {f.label}: {f.display()}. {f.source_name}, {f.url}"
                  for f in plan.facts.values()]
        lines.append("")
    if plan.insufficient_data:
        lines.append("We could not find reliable data for")
        lines += [f"  - {item}" for item in plan.insufficient_data]
        lines.append("")
    lines += plan.disclaimers
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a KapexAI plan for one query.")
    parser.add_argument("query")
    parser.add_argument("--json", action="store_true", help="print the Plan JSON")
    parser.add_argument("-v", "--verbose", action="store_true", help="log what the verifier dropped")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)

    pipeline = PlanPipeline(ComtradeFetcher(), ActionPathGenerator())
    try:
        result = pipeline.run(args.query)
    except (LLMError, PlanningFailed) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(result.plan.model_dump_json(indent=2) if args.json else format_plan(result.plan))
    return 0


if __name__ == "__main__":
    sys.exit(main())
