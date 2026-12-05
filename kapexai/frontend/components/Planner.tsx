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
  "Start a papad business from home in my city",
  "Sell handmade candles across India online",
  "Export Alphonso mangoes from India to Dubai",
  "Import cashew nuts from Vietnam",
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

  const showSample = () => setState({ status: "done", plan: SAMPLE_PLAN, sample: true, context: null });
  // How it works and what a report holds: only until there is something of the user's to show.
  const intro = state.status === "idle" || state.status === "reading" || state.status === "error";

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <a className="wordmark" href="/">
            <Logo size={32} />
            <span className="brand">KapexAI</span>
            <span className="brand-sub">Small business advisory</span>
          </a>
          <nav className="topnav" aria-label="Site">
            <a href="#how">How it works</a>
            <button type="button" className="link" onClick={showSample}>
              Sample report
            </button>
          </nav>
        </div>
      </header>

      <main className="page">
        <section className="hero">
          <div className="hero-copy">
            <p className="eyebrow">For businesses in India</p>
            <h1>Turn your business idea into a clear plan</h1>
            <p className="lede">
              Papad made at home for your neighbourhood, candles sold online across India, or mangoes shipped
              abroad: tell us your idea. You get an honest assessment and a step-by-step plan, with the
              registrations you need and the first thing to do.
            </p>
            <ul className="assurances">
              <li>Plans for selling in your city, across India, or abroad</li>
              <li>Export and import figures from UN Comtrade, each footnoted to its source</li>
              <li>What we could not verify is listed, never guessed</li>
            </ul>
          </div>

          <form
            className="brief"
            onSubmit={(e) => {
              e.preventDefault();
              start();
            }}
          >
            <h2 className="brief-title">Request your report</h2>
            <p className="muted">Takes about a minute. No account needed.</p>
            <label htmlFor="query">What business do you want to start or grow?</label>
            <textarea
              id="query"
              ref={input}
              rows={4}
              maxLength={2000}
              value={query}
              placeholder="e.g. I want to start a papad business from home in Indore"
              aria-describedby="query-help"
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) start();
              }}
            />
            <p id="query-help" className="brief-help">
              Say what you make or sell, and where: your city, across India, or abroad. We&rsquo;ll ask
              about anything missing.
            </p>
            <button type="submit" className="primary" disabled={busy}>
              Get my report
            </button>

            <div aria-live="polite" ref={status} className="status">
              {state.status === "reading" && <Waiting message="Reviewing your request…" onCancel={cancel} />}
              {state.status === "planning" && (
                <Waiting
                  message="Preparing your report…"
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

            <div className="examples">
              <span className="muted">Examples</span>
              <ul>
                {EXAMPLES.map((example) => (
                  <li key={example}>
                    <button
                      type="button"
                      className="link"
                      onClick={() => {
                        setQuery(example);
                        input.current?.focus();
                      }}
                    >
                      {example}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </form>
        </section>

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

        {intro && <Intro onSample={showSample} />}
      </main>

      <footer className="site-foot">
        <div className="site-foot-inner">
          <p>
            <strong>KapexAI</strong> &middot; Small business advisory, India
          </p>
          <p>Trade figures: UN Comtrade. Guidance only, not legal, tax or financial advice.</p>
        </div>
      </footer>
    </>
  );
}

const STEPS: [string, string][] = [
  [
    "Describe your idea",
    "A sentence or two: what you make or sell, and where you want to sell it. If something is unclear, we ask.",
  ],
  [
    "We plan your path",
    "In your city or across India: registrations, pricing and first customers. For export or import, we also check the official trade figures in UN Comtrade.",
  ],
  [
    "You get an advisory report",
    "Our assessment, the key numbers, a step-by-step plan and the main risks. Save it as a PDF to share.",
  ],
];

const CONTENTS: [string, string][] = [
  ["Our assessment", "A clear verdict on the idea, with the reasons and the biggest risks"],
  ["The market in numbers", "For export and import: trade value, growth and your market’s share, charted"],
  ["Your action plan", "Steps in order, each with a first action and a finish line"],
  ["Strategic analysis", "Frameworks such as SWOT, applied to your idea"],
  ["What we could not verify", "The gaps to check yourself before you commit money"],
  ["Sources", "Every figure with its source, period and retrieval date"],
];

function Intro({ onSample }: { onSample: () => void }) {
  return (
    <div className="intro">
      <section id="how" className="intro-block" aria-labelledby="how-title">
        <h2 id="how-title">How it works</h2>
        <ol className="how-steps">
          {STEPS.map(([title, text], i) => (
            <li key={title}>
              <span className="how-num" aria-hidden="true">
                {i + 1}
              </span>
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="intro-block" aria-labelledby="contents-title">
        <h2 id="contents-title">What your report includes</h2>
        <p className="muted">The same structure every time, so you can compare ideas side by side.</p>
        <ol className="contents">
          {CONTENTS.map(([title, text]) => (
            <li key={title}>
              <div>
                <strong>{title}</strong>
                <span>{text}</span>
              </div>
            </li>
          ))}
        </ol>
        <p className="intro-cta">
          <button type="button" className="link" onClick={onSample}>
            See a sample report
          </button>
        </p>
      </section>
    </div>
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
