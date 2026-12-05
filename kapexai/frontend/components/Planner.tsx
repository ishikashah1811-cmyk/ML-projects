"use client";

import { useEffect, useRef, useState } from "react";

import { PlanError, requestIntake, requestPlan } from "@/lib/api";
import { type Values, mergeAnswers } from "@/lib/intake";
import { LANGS, STRINGS } from "@/lib/i18n";
import { normalizePlan, planKey } from "@/lib/plan";
import type { Answers, Intake, Plan } from "@/lib/types";
import sample from "@/mocks/sample-plan.json";
import { ErrorBoundary } from "./ErrorBoundary";
import { useLang } from "./LangProvider";
import { Logo } from "./Logo";
import { type PlanContext, PlanView } from "./PlanView";
import { Questions } from "./Questions";

const SAMPLE_PLAN = normalizePlan(sample as Plan);

type State =
  | { status: "idle" }
  | { status: "reading" }
  | { status: "asking"; intake: Intake; answers: Answers; round: number }
  | { status: "planning" }
  | { status: "error"; message: string }
  | { status: "done"; plan: Plan; sample: boolean; context: PlanContext | null };

export function Planner() {
  const { t, lang, setLang } = useLang();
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
      const intake = await requestIntake(text, answers, lang, current.signal);
      if (intake.status === "out_of_scope") {
        setState({ status: "error", message: intake.message ?? t.declined });
        return;
      }
      if (intake.questions.length > 0) {
        round.current += 1;
        setState({ status: "asking", intake, answers, round: round.current });
        return;
      }
      setState({ status: "planning" });
      const plan = normalizePlan(await requestPlan(text, answers, lang, current.signal));
      const context = { query: text, answers, understood: intake.understood };
      setState({ status: "done", plan, sample: false, context });
    } catch (error) {
      if (current.signal.aborted) return;
      const message = error instanceof PlanError ? error.message : t.failed;
      setState({ status: "error", message });
    }
  }

  function start() {
    const text = query.trim();
    if (text.length < 3) {
      setState({ status: "error", message: t.tooShort });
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
            <span className="brand-sub">{t.brandSub}</span>
          </a>
          <nav className="topnav" aria-label="Site">
            <a href="#how">{t.howItWorks}</a>
            <button type="button" className="link" onClick={showSample}>
              {t.sampleReport}
            </button>
            <div className="lang-switch" role="group" aria-label={t.language}>
              {LANGS.map((l) => (
                <button
                  key={l}
                  type="button"
                  lang={l}
                  aria-pressed={lang === l}
                  className={lang === l ? "is-on" : undefined}
                  onClick={() => setLang(l)}
                >
                  {STRINGS[l].langName}
                </button>
              ))}
            </div>
          </nav>
        </div>
      </header>

      <main className="page">
        <section className="hero">
          <div className="hero-copy">
            <p className="eyebrow">{t.eyebrow}</p>
            <h1>{t.heroTitle}</h1>
            <p className="lede">{t.lede}</p>
            <ul className="assurances">
              {t.assurances.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </div>

          <form
            className="brief"
            onSubmit={(e) => {
              e.preventDefault();
              start();
            }}
          >
            <h2 className="brief-title">{t.briefTitle}</h2>
            <p className="muted">{t.briefNote}</p>
            <label htmlFor="query">{t.queryLabel}</label>
            <textarea
              id="query"
              ref={input}
              rows={4}
              maxLength={2000}
              value={query}
              placeholder={t.queryPlaceholder}
              aria-describedby="query-help"
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) start();
              }}
            />
            <p id="query-help" className="brief-help">
              {t.queryHelp}
            </p>
            <button type="submit" className="primary" disabled={busy}>
              {t.submit}
            </button>

            <div aria-live="polite" ref={status} className="status">
              {state.status === "reading" && <Waiting message={t.reading} onCancel={cancel} />}
              {state.status === "planning" && <Waiting message={t.planning} note={t.planningNote} onCancel={cancel} />}
              {state.status === "error" && (
                <p role="alert" className="error">
                  {state.message}
                </p>
              )}
            </div>

            <div className="examples">
              <span className="muted">{t.examples}</span>
              <ul>
                {t.exampleQueries.map((example) => (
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
                  {t.cannotShow(error.message)}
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
            <strong>KapexAI</strong> &middot; {t.footBrand}
          </p>
          <p>{t.footNote}</p>
        </div>
      </footer>
    </>
  );
}

function Intro({ onSample }: { onSample: () => void }) {
  const { t } = useLang();
  return (
    <div className="intro">
      <section id="how" className="intro-block" aria-labelledby="how-title">
        <h2 id="how-title">{t.howItWorks}</h2>
        <ol className="how-steps">
          {t.howSteps.map(([title, text], i) => (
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
        <h2 id="contents-title">{t.contentsTitle}</h2>
        <p className="muted">{t.contentsNote}</p>
        <ol className="contents">
          {t.contents.map(([title, text]) => (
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
            {t.seeSample}
          </button>
        </p>
      </section>
    </div>
  );
}

function Waiting({ message, note, onCancel }: { message: string; note?: string; onCancel: () => void }) {
  const { t } = useLang();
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
          {message} <span aria-hidden="true">{t.seconds(seconds)}</span>
        </p>
        {note && <p className="muted">{note}</p>}
      </div>
      <button type="button" className="link" onClick={onCancel}>
        {t.cancel}
      </button>
    </div>
  );
}
