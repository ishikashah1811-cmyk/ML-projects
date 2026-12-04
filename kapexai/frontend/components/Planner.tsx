"use client";

import { useEffect, useRef, useState } from "react";

import { PlanError, requestIntake, requestPlan } from "@/lib/api";
import { type Values, mergeAnswers } from "@/lib/intake";
import { normalizePlan, planKey } from "@/lib/plan";
import type { Answers, Intake, Plan } from "@/lib/types";
import sample from "@/mocks/sample-plan.json";
import { ErrorBoundary } from "./ErrorBoundary";
import { Logo } from "./Logo";
import { type PlanContext, PlanView } from "./PlanView";
import { Questions } from "./Questions";

const SAMPLE_PLAN = normalizePlan(sample as Plan);

const EXAMPLES = [
  "Export Alphonso mangoes from India to Dubai",
  "Import cashew nuts from Vietnam",
  "Sell basmati rice to the UK",
];

type State =
  | { status: "idle" }
  | { status: "reading" }
  | { status: "asking"; intake: Intake; answers: Answers; round: number }
  | { status: "planning" }
  | { status: "error"; message: string }
  | { status: "done"; plan: Plan; sample: boolean; context: PlanContext | null };

export function Planner() {
  const [query, setQuery] = useState("");
  const [state, setState] = useState<State>({ status: "idle" });
  const controller = useRef<AbortController | null>(null);
  const round = useRef(0);
  const status = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const results = useRef<HTMLDivElement>(null);
  const busy = state.status === "reading" || state.status === "planning";

  useEffect(() => () => controller.current?.abort(), []);

  // Bring what just happened into view: questions and plans appear below the fold on a laptop.
  useEffect(() => {
    if (state.status === "asking" || state.status === "done") {
      results.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (state.status !== "idle") {
      status.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [state.status]);

  /** Ask /intake what it understood. Show its questions, or go straight to /plan if there are none. */
  async function advance(text: string, answers: Answers) {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setState({ status: "reading" });
    try {
      const intake = await requestIntake(text, answers, current.signal);
      if (intake.status === "out_of_scope") {
        setState({ status: "error", message: intake.message ?? "KapexAI can't help with this request." });
        return;
      }
      if (intake.questions.length > 0) {
        round.current += 1;
        setState({ status: "asking", intake, answers, round: round.current });
        return;
      }
      setState({ status: "planning" });
      const plan = normalizePlan(await requestPlan(text, answers, current.signal));
      const context = { query: text, answers, understood: intake.understood };
      setState({ status: "done", plan, sample: false, context });
    } catch (error) {
      if (current.signal.aborted) return;
      const message = error instanceof PlanError ? error.message : "Something went wrong. Please try again.";
      setState({ status: "error", message });
    }
  }

  function start() {
    const text = query.trim();
    if (text.length < 3) {
      setState({ status: "error", message: "Please describe your idea in a few more words." });
      return;
    }
    advance(text, {});
  }

  function answer(values: Values) {
    if (state.status !== "asking") return;
    advance(state.intake.query, mergeAnswers(state.answers, values));
  }

  function replan(answers: Answers) {
    if (state.status !== "done" || !state.context) return;
    advance(state.context.query, answers);
  }

  function cancel() {
    controller.current?.abort();
    setState({ status: "idle" });
  }

  return (
    <main className="page">
      <header className="site-head">
        <Logo />
        <span className="brand">KapexAI</span>
      </header>

      <section className="hero">
        <h1>
          Turn a trade idea into a <span className="grad">step-by-step plan</span>
        </h1>
        <p className="lede">
          Every number in your plan comes from a named source. Where we cannot find reliable data, we say so.
        </p>
      </section>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          start();
        }}
      >
        <label htmlFor="query" className="visually-hidden">
          Describe your idea
        </label>
        <textarea
          id="query"
          ref={input}
          rows={3}
          maxLength={2000}
          value={query}
          placeholder="Describe your idea, e.g. I want to export Alphonso mangoes from India to Dubai"
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) start();
          }}
        />
        <div className="composer-bar">
          <span className="hint">Ctrl + Enter to send</span>
          <button type="submit" className="primary" disabled={busy}>
            Make my plan <span aria-hidden="true">→</span>
          </button>
        </div>
      </form>

      <div className="examples" aria-label="Examples">
        <span className="muted">Try</span>
        {EXAMPLES.map((example) => (
          <button
            key={example}
            type="button"
            className="chip"
            onClick={() => {
              setQuery(example);
              input.current?.focus();
            }}
          >
            {example}
          </button>
        ))}
      </div>

      <p className="muted sample-link">
        Just looking?{" "}
        <button
          type="button"
          className="link"
          onClick={() => setState({ status: "done", plan: SAMPLE_PLAN, sample: true, context: null })}
        >
          See a sample plan
        </button>
      </p>

      <div aria-live="polite" ref={status} className="status">
        {state.status === "reading" && <Waiting message="Reading your idea…" onCancel={cancel} />}
        {state.status === "planning" && (
          <Waiting
            message="Fetching sourced trade data and writing your plan…"
            note="This can take a minute."
            onCancel={cancel}
          />
        )}
        {state.status === "error" && (
          <p role="alert" className="error">
            {state.message}
          </p>
        )}
      </div>

      <div ref={results} className="results">
        {state.status === "asking" && (
          <Questions
            key={state.round}
            intake={state.intake}
            answers={state.answers}
            busy={busy}
            onSubmit={answer}
          />
        )}

        {state.status === "done" && (
          <ErrorBoundary
            key={planKey(state.plan)}
            fallback={(error) => (
              <p role="alert" className="error">
                We got your plan but could not show it ({error.message}). If you just updated KapexAI,
                restart the backend window, then make the plan again.
              </p>
            )}
          >
            <PlanView plan={state.plan} sample={state.sample} context={state.context} onReplan={replan} />
          </ErrorBoundary>
        )}
      </div>
    </main>
  );
}

function Waiting({ message, note, onCancel }: { message: string; note?: string; onCancel: () => void }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="waiting">
      <span className="spinner" aria-hidden="true" />
      <div>
        <p>
          {message} <span aria-hidden="true">{seconds}s</span>
        </p>
        {note && <p className="muted">{note}</p>}
      </div>
      <button type="button" className="link" onClick={onCancel}>
        Cancel
      </button>
    </div>
  );
}
