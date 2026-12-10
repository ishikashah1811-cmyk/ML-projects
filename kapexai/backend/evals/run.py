"""Live test: every idea in evals/ideas.json through the whole pipeline, with the LLM and the
UN Comtrade data configured in backend/.env.

    cd backend
    python -m evals.run                       # all ideas, into evals/results/latest.json
    python -m evals.run --only export-brass-statues,local-papad-indore
    python -m evals.run --out evals/results/claude.json --no-ask

For each idea it does what the website does: asks /intake, answers its questions as a user would
(the first product offered, the idea's own description or market), makes the plan and asks one
follow-up question. It records what the verifier dropped, how many LLM calls it took, and whether
the scope, the path and the product code are the expected ones.

Ideas already in the output file are skipped, except those that failed, so a run stopped by a free
tier's daily limit goes on from where it stopped. Next to the JSON it writes a Markdown report of every plan and answer,
for a person to read: code checks numbers, figures and wording, but only a reader who knows the
rules can tell wrong advice in plain words.
"""

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

from app.ask import FollowUp
from app.fetchers import ComtradeFetcher
from app.generator import ActionPathGenerator
from app.llm import LLMError, RateLimitError, settings_from_env
from app.pipeline import OutOfScope, PlanningFailed, PlanPipeline
from app.planner import NOT_SURE, OTHER_PRODUCT, Answers
from app.products import LLMProductFinder
from app.reader import LLMReader
from app.reference import ReferenceStore
from app.schemas import Plan
from app.settings import load_env

HERE = Path(__file__).resolve().parent
IDEAS = HERE / "ideas.json"
MAX_ROUNDS = 4
PAUSE_SECONDS = 15
"""Between ideas, so a free tier's per-minute limit is not the one that stops the run."""


class DailyLimit(Exception):
    """The LLM's daily allowance is used up: stop, and go on another day."""


class CountingLLM:
    """Passes calls to the real LLM and counts them by what was asked for."""

    def __init__(self, llm) -> None:
        self.llm, self.calls = llm, Counter()

    def parse(self, **kwargs):
        self.calls[kwargs["output_format"].__name__] += 1
        try:
            return self.llm.parse(**kwargs)
        except RateLimitError as e:
            if "per day" in str(e) or "TPD" in str(e):
                raise DailyLimit(str(e)) from e
            raise


def build() -> tuple[PlanPipeline, FollowUp, CountingLLM]:
    s = settings_from_env()
    llm = CountingLLM(s.llm)
    pipeline = PlanPipeline(
        ComtradeFetcher(),
        ActionPathGenerator(llm, model=s.plan_model, effort=s.plan_effort, max_tokens=s.plan_max_tokens),
        reader=LLMReader(llm, model=s.reader_model, effort=s.reader_effort, max_tokens=s.reader_max_tokens),
        reference=ReferenceStore(),
        finder=LLMProductFinder(llm, model=s.reader_model, effort=s.reader_effort),
    )
    follow = FollowUp(llm, model=s.plan_model, effort=s.reader_effort, max_tokens=s.plan_max_tokens)
    return pipeline, follow, llm


def answer_questions(pipeline: PlanPipeline, idea: dict, record: dict) -> Answers | None:
    """Answers /intake's questions as a user would. None when the request is out of scope."""
    answers = Answers(**idea.get("answers", {}))
    described = False
    for _ in range(MAX_ROUNDS):
        intake = pipeline.intake(idea["query"], answers)
        record["intake"].append({"status": intake.status, "message": intake.message,
                                 "questions": [q.model_dump() for q in intake.questions]})
        if intake.status == "out_of_scope":
            record["outcome"] = "out_of_scope"
            record["message"] = intake.message
            return None
        if intake.understood:
            record["understood"] = intake.understood.model_dump()
        if not intake.questions:
            return answers
        update = {}
        for q in intake.questions:
            if q.id == "direction":
                update["direction"] = idea["expect"].get("direction", "local")
            elif q.id == "product":
                offered = [o.value for o in q.options if o.value != OTHER_PRODUCT]
                record["offered"].append(offered)
                # A user knows their own product, so picks the right code when it is offered;
                # an offer that does not put it first is noted, since a user may not know which.
                right = [c for c in offered if c in idea["expect"].get("codes", ())]
                if right and right[0] != offered[0]:
                    record.setdefault("notes", []).append(
                        f"the right code {right[0]} was offered, but after {offered[0]}")
                update["product"] = (right or offered or [OTHER_PRODUCT])[0]
            elif q.id == "product_query":
                if idea.get("describe") and not described:
                    update["product_query"], described = idea["describe"], True
                else:
                    record["offered"].append([])
                    update["product"] = OTHER_PRODUCT  # skip: plan without trade figures
            elif q.id == "market":
                update["market"] = idea.get("market") or NOT_SURE
        if all(getattr(answers, k) == v for k, v in update.items()):
            return answers  # nothing new to say: plan with what we have
        answers = answers.model_copy(update=update)
    return answers


def check(idea: dict, record: dict) -> list[str]:
    """What differs from the idea's expectations."""
    expect, misses = idea["expect"], []
    scope = "out" if record["outcome"] == "out_of_scope" else "in"
    if scope != expect["scope"]:
        misses.append(f"scope is {scope}, expected {expect['scope']}")
    plan = record.get("plan")
    if plan and expect.get("direction") and plan["direction"] != expect["direction"]:
        misses.append(f"path is {plan['direction']}, expected {expect['direction']}")
    if codes := expect.get("codes"):
        chosen = (record.get("understood") or {}).get("product") or {}
        offered = [c for round_ in record["offered"] for c in round_]
        if chosen.get("key") not in codes and not set(offered) & set(codes):
            got = chosen.get("key") or (", ".join(offered) if offered else "none")
            misses.append(f"product code {got}, expected one of {', '.join(codes)}")
    return misses


def run_idea(idea: dict, pipeline: PlanPipeline, follow: FollowUp, llm: CountingLLM, ask: bool) -> dict:
    record = {"query": idea["query"], "intake": [], "offered": [], "outcome": "", "trap": idea.get("trap")}
    llm.calls.clear()
    started = time.time()
    try:
        answers = answer_questions(pipeline, idea, record)
        if answers is not None:
            record["answers"] = answers.model_dump(exclude_none=True)
            result = pipeline.run(idea["query"], answers)
            record["outcome"] = "plan"
            record["plan"] = result.plan.model_dump(mode="json")
            record["dropped"] = [{"where": i.where, "reason": i.reason, "text": i.text, "lost": i.lost}
                                 for i in result.report.issues]
            if ask and idea.get("ask"):
                try:
                    reply = follow.ask(result.plan, idea["ask"], [])
                    record["ask"] = {"question": idea["ask"], "status": reply.status, "answer": reply.answer}
                except LLMError as e:  # the plan stands; only the question failed
                    record["ask"] = {"question": idea["ask"], "status": "failed", "answer": str(e)[:300]}
    except DailyLimit:
        raise
    except OutOfScope as e:
        record["outcome"], record["message"] = "out_of_scope", e.reason
    except (PlanningFailed, LLMError) as e:
        record["outcome"], record["error"] = "failed", str(e)[:500]
    record["seconds"] = round(time.time() - started)
    record["llm_calls"] = dict(llm.calls)
    record["misses"] = check(idea, record)
    return record


# ---------- the report for a person to read ----------

def _plan_lines(plan: Plan) -> list[str]:
    r = plan.render
    lines = [f"**{plan.title}** ({plan.direction})", "", f"*Our take:* {r(plan.take)}"]
    lines += [f"- {r(w)}" for w in plan.take_why]
    if plan.summary:
        lines += ["", f"*Summary:* {r(plan.summary)}"]
    if a := plan.assessment:
        lines += ["", f"*Assessment:* {a.verdict}. {r(a.headline)}"]
        lines += [f"- Reason: {r(x)}" for x in a.reasons] + [f"- Risk: {r(x)}" for x in a.risks]
    lines += ["", "*Steps:*"]
    for n, s in enumerate(plan.steps, 1):
        lines.append(f"{n}. **{s.title}** ({s.kind}): {r(s.description)}")
        if s.first_action:
            lines.append(f"   - First: {r(s.first_action)}")
        if s.done_when:
            lines.append(f"   - Done when: {r(s.done_when)}")
        if s.needs:
            lines.append(f"   - Needs: {'; '.join(s.needs)}")
    if plan.insufficient_data:
        lines += ["", "*Not covered by the data:* " + "; ".join(plan.insufficient_data)]
    if plan.facts:
        lines += ["", "*Figures:*"] + [f"- {k}: {f.label}: {f.display()}" for k, f in plan.facts.items()]
    lines += ["", "*Notes:* " + " ".join(plan.disclaimers)]
    return lines


def report(results: dict, ideas: dict) -> str:
    out = ["# KapexAI live test", "",
           ("Read each plan for advice that is wrong in plain words: the wrong agency, document or rule. "
            "Code has already checked the numbers, how figures are described, and rules stated for every case."),
           ""]
    for key, rec in results.items():
        idea = ideas.get(key, {})
        out += [f"## {key}", "", f"> {rec['query']}", ""]
        if rec.get("trap"):
            out += [f"**Trap to check:** {rec['trap']}", ""]
        if rec["misses"]:
            out += ["**Differs from what was expected:** " + "; ".join(rec["misses"]), ""]
        if rec.get("notes"):
            out += ["**Note:** " + "; ".join(rec["notes"]), ""]
        if rec["offered"]:
            out += ["Products offered: " + " | ".join(", ".join(r) or "(asked to describe; skipped)"
                                                      for r in rec["offered"]), ""]
        if rec["outcome"] != "plan":
            out += [f"Outcome: **{rec['outcome']}** {rec.get('message') or rec.get('error') or ''}", ""]
            continue
        plan = Plan.model_validate(rec["plan"])
        out += _plan_lines(plan) + [""]
        if rec.get("dropped"):
            out += ["*Dropped by the checks:*"] + [f"- {d['where']}: {d['reason']}: “{d['text']}”"
                                                   for d in rec["dropped"]] + [""]
        if a := rec.get("ask"):
            shown = plan.render(a["answer"]) if a["status"] == "answered" else a["answer"]
            out += [f"*Q: {a['question']}*", "", f"A ({a['status']}): {shown}", ""]
        out += [f"_{rec['seconds']} s, LLM calls {rec['llm_calls']}, expected: {idea.get('expect')}_", ""]
    return "\n".join(out)


def summary(results: dict) -> str:
    outcomes = Counter(r["outcome"] for r in results.values())
    dropped = sum(len(r.get("dropped", [])) for r in results.values())
    lines = [f"{len(results)} ideas: " + ", ".join(f"{n} {k}" for k, n in outcomes.items()),
             f"parts dropped by the checks: {dropped}"]
    for key, r in results.items():
        flag = "FAIL " if r["outcome"] == "failed" else "MISS " if r["misses"] else "ok   "
        lines.append(f"  {flag}{key}: {r['outcome']}, {len(r.get('dropped', []))} dropped, {r['seconds']} s"
                     + (f"  <- {'; '.join(r['misses'])}" if r["misses"] else "")
                     + (f"  (note: {'; '.join(r['notes'])})" if r.get("notes") else ""))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the live test ideas through KapexAI.")
    parser.add_argument("--only", help="Comma-separated idea ids")
    parser.add_argument("--out", default=str(HERE / "results" / "latest.json"))
    parser.add_argument("--no-ask", action="store_true", help="Skip the follow-up questions")
    args = parser.parse_args(argv)
    load_env()

    ideas = {i["id"]: i for i in json.loads(IDEAS.read_text())["ideas"]}
    wanted = args.only.split(",") if args.only else list(ideas)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    results = json.loads(out.read_text()) if out.exists() else {}
    pipeline, follow, llm = build()

    status = 0
    for key in wanted:
        if key in results and results[key]["outcome"] != "failed":
            continue
        print(f"--- {key}: {ideas[key]['query']}", flush=True)
        try:
            results[key] = run_idea(ideas[key], pipeline, follow, llm, ask=not args.no_ask)
        except DailyLimit as e:
            print(f"The LLM's daily limit is used up; run again later to go on. ({str(e)[:160]})")
            status = 2
            break
        r = results[key]
        print(f"    {r['outcome']}, {len(r.get('dropped', []))} dropped, {r['seconds']} s"
              + (f", MISS: {'; '.join(r['misses'])}" if r["misses"] else ""), flush=True)
        out.write_text(json.dumps(results, indent=1, ensure_ascii=False))
        out.with_suffix(".md").write_text(report(results, ideas))
        time.sleep(PAUSE_SECONDS)

    out.write_text(json.dumps(results, indent=1, ensure_ascii=False))
    out.with_suffix(".md").write_text(report(results, ideas))
    print(summary(results))
    print(f"Report: {out.with_suffix('.md')}")
    return status


if __name__ == "__main__":
    sys.exit(main())
