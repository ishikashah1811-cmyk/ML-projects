"use client";

import { useEffect, useRef, useState } from "react";

import { PlanError, requestPlan } from "@/lib/api";
import type { Plan } from "@/lib/types";
import sample from "@/mocks/sample-plan.json";
import { PlanView } from "./PlanView";

const SAMPLE_PLAN = sample as Plan;

const EXAMPLES = [
  "Export Alphonso mangoes from India to Dubai",
  "Import cashew nuts from Vietnam",
  "Sell basmati rice to the UK",
];

type State =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "done"; plan: Plan; sample: boolean };

export function Planner() {
  const [query, setQuery] = useState("");
  const [state, setState] = useState<State>({ status: "idle" });
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);

  async function submit() {
    const text = query.trim();
    if (text.length < 3) {
      setState({ status: "error", message: "Please describe your idea in a few more words." });
      return;
    }
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setState({ status: "loading" });
    try {
      setState({ status: "done", plan: await requestPlan(text, current.signal), sample: false });
    } catch (error) {
      if (current.signal.aborted) return;
      const message = error instanceof PlanError ? error.message : "Something went wrong. Please try again.";
      setState({ status: "error", message });
    }
  }

  function cancel() {
    controller.current?.abort();
    setState({ status: "idle" });
  }

  return (
    <main className="page">
      <header className="hero">
        <p className="brand">KapexAI</p>
        <h1>Turn a trade idea into a step-by-step plan</h1>
        <p className="lede">
          Every number in your plan comes from a named source. Where we cannot find reliable data, we say so.
        </p>
      </header>

      <form
        className="ask"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <label htmlFor="query">Describe your idea</label>
        <textarea
          id="query"
          rows={3}
          maxLength={2000}
          value={query}
          placeholder="e.g. I want to export Alphonso mangoes from India to Dubai"
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submit();
          }}
        />
        <div className="ask-row">
          <div className="examples">
            {EXAMPLES.map((example) => (
              <button key={example} type="button" className="chip" onClick={() => setQuery(example)}>
                {example}
              </button>
            ))}
          </div>
          <button type="submit" className="primary" disabled={state.status === "loading"}>
            Make my plan
          </button>
        </div>
      </form>

      <p className="muted sample-link">
        Just looking?{" "}
        <button
          type="button"
          className="link"
          onClick={() => setState({ status: "done", plan: SAMPLE_PLAN, sample: true })}
        >
          See a sample plan
        </button>
      </p>

      <div aria-live="polite">
        {state.status === "loading" && <Waiting onCancel={cancel} />}
        {state.status === "error" && (
          <p role="alert" className="error">
            {state.message}
          </p>
        )}
      </div>

      {state.status === "done" && <PlanView plan={state.plan} sample={state.sample} />}
    </main>
  );
}

function Waiting({ onCancel }: { onCancel: () => void }) {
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
          Fetching sourced trade data and writing your plan… <span aria-hidden="true">{seconds}s</span>
        </p>
        <p className="muted">This can take a minute.</p>
      </div>
      <button type="button" className="link" onClick={onCancel}>
        Cancel
      </button>
    </div>
  );
}
