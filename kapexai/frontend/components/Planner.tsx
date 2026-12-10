"use client";

import { type RefObject, useEffect, useRef, useState } from "react";

import { PlanError, requestIntake, requestPlan } from "@/lib/api";
import { type Values, forLine, initialValues, isTrade, mergeAnswers } from "@/lib/intake";
import { LANGS, STRINGS } from "@/lib/i18n";
import { normalizePlan, planKey, sourceNumbers } from "@/lib/plan";
import { nodeStates } from "@/lib/road";
import { type SavedRoad, browserStore, newRoad, saveRoad } from "@/lib/roads";
import { keyNumbers, profileQuestions, stageNames, stepOrder, withProfile } from "@/lib/stages";
import type { Answers, Plan, Understood } from "@/lib/types";
import sample from "@/mocks/sample-plan.json";
import {
  Actions,
  type Ask,
  EndView,
  OneQuestion,
  Say,
  skipValues,
  StageBar,
  StepView,
  TakeView,
  Waiting,
} from "./Conversation";
import { ErrorBoundary } from "./ErrorBoundary";
import { Intro, RouteMap, useTypedPlaceholder } from "./Landing";
import { useLang } from "./LangProvider";
import { Logo } from "./Logo";
import { MyRoads } from "./MyRoads";
import { type PlanContext, PlanView } from "./PlanView";
import { Road } from "./Road";

const SAMPLE_PLAN = normalizePlan(sample as Plan);

/** Where the user is once they have a plan: one of the three talk stages, or the full report. */
type View = "take" | "steps" | "end";

/**
 * The page is a conversation in stages: the idea, then questions about the business and the user
 * one at a time, then a plain-words take, then the steps one at a time, and only then the numbers.
 * `talking` is false while the landing page is still on screen (the first reading of the idea).
 */
type State =
  | { status: "idle" }
  | { status: "roads" }
  | { status: "reading"; talking: boolean }
  | {
      status: "asking";
      query: string;
      understood: Understood | null;
      answers: Answers;
      values: Values;
      asks: Ask[];
      index: number;
      /** The first question of the whole conversation, which gets the longer opening line. */
      first: boolean;
    }
  | { status: "planning" }
  | { status: "error"; message: string; talking: boolean; retry: (() => void) | null }
  | {
      status: "done";
      plan: Plan;
      sample: boolean;
      context: PlanContext | null;
      view: View;
      step: number;
      report: boolean;
    };

export function Planner() {
  const { t, lang, setLang } = useLang();
  const [query, setQuery] = useState("");
  const [state, setState] = useState<State>({ status: "idle" });
  const controller = useRef<AbortController | null>(null);
  const asked = useRef(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const status = useRef<HTMLDivElement>(null);
  const talk = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const results = useRef<HTMLDivElement>(null);
  const [typed, stopTyping] = useTypedPlaceholder(t.typedExample);
  const busy = state.status === "reading" || state.status === "planning";
  const landing =
    state.status === "idle" ||
    (state.status === "reading" && !state.talking) ||
    (state.status === "error" && !state.talking);

  useEffect(() => () => controller.current?.abort(), []);

  // Each new stage, question or step: bring the top of the conversation into view and move focus
  // to what KapexAI says, so keyboard and screen reader users start from there.
  const moment = momentKey(state);
  useEffect(() => {
    if (!moment) return;
    talk.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    heading.current?.focus({ preventScroll: true });
  }, [moment]);

  useEffect(() => {
    if (landing && state.status !== "idle") status.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [landing, state.status]);

  // Opening the full report starts at its top.
  const report = state.status === "done" && state.report ? planKey(state.plan) : null;
  useEffect(() => {
    if (report) results.current?.scrollIntoView({ block: "start" });
  }, [report]);

  /** Ask /intake what it understood. Ask its questions, then ours, then make the plan. */
  async function advance(text: string, answers: Answers, talking: boolean) {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setState({ status: "reading", talking });
    try {
      const intake = await requestIntake(text, answers, lang, current.signal);
      if (intake.status === "out_of_scope") {
        setState({ status: "error", message: intake.message ?? t.declined, talking, retry: null });
        return;
      }
      const asks: Ask[] =
        intake.questions.length > 0
          ? intake.questions.map((question) => ({ from: "intake", question }))
          : profileQuestions(intake.understood?.direction ?? "local", answers, lang).map((question) => ({
              from: "profile",
              question,
            }));
      if (asks.length > 0) {
        const first = !asked.current;
        asked.current = true;
        setState({
          status: "asking",
          query: text,
          understood: intake.understood,
          answers,
          values: initialValues(intake.questions, answers),
          asks,
          index: 0,
          first,
        });
        return;
      }
      await makePlan(text, answers, intake.understood, current);
    } catch (error) {
      if (current.signal.aborted) return;
      const message = error instanceof PlanError ? error.message : t.failed;
      setState({ status: "error", message, talking, retry: () => advance(text, answers, talking) });
    }
  }

  async function makePlan(text: string, answers: Answers, understood: Understood | null, current: AbortController) {
    setState({ status: "planning" });
    const plan = normalizePlan(await requestPlan(text, answers, lang, current.signal));
    const context = { query: text, answers, understood };
    // Kept in this browser, for My roads.
    const store = browserStore();
    if (store) saveRoad(store, newRoad(plan, context));
    setState({ status: "done", plan, sample: false, context, view: "take", step: 0, report: false });
  }

  /** Plan straight away, once every question is answered. */
  async function planNow(text: string, answers: Answers, understood: Understood | null) {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    try {
      await makePlan(text, answers, understood, current);
    } catch (error) {
      if (current.signal.aborted) return;
      const message = error instanceof PlanError ? error.message : t.failed;
      setState({ status: "error", message, talking: true, retry: () => planNow(text, answers, understood) });
    }
  }

  function start() {
    const text = query.trim();
    if (text.length < 3) {
      setState({ status: "error", message: t.tooShort, talking: false, retry: null });
      return;
    }
    asked.current = false;
    advance(text, {}, false);
  }

  /** One answer. The next question in the round, or read again (our questions: plan). */
  function answer(value: string, skip = false) {
    if (state.status !== "asking") return;
    const ask = state.asks[state.index];
    let { answers, values } = state;
    if (ask.from === "profile") answers = withProfile(answers, ask.question.id, value);
    else values = skip ? skipValues(values) : { ...values, [ask.question.id]: value };

    if (state.index + 1 < state.asks.length) {
      setState({ ...state, answers, values, index: state.index + 1, first: false });
    } else if (ask.from === "intake") {
      advance(state.query, mergeAnswers(answers, values), true);
    } else {
      planNow(state.query, answers, state.understood);
    }
  }

  function replan(answers: Answers) {
    if (state.status !== "done" || !state.context) return;
    advance(state.context.query, answers, true);
  }

  function restart() {
    controller.current?.abort();
    setState({ status: "idle" });
    requestAnimationFrame(() => {
      window.scrollTo({ top: 0, behavior: "smooth" });
      input.current?.focus({ preventScroll: true });
    });
  }

  function go(patch: Partial<Extract<State, { status: "done" }>>) {
    setState((s) => (s.status === "done" ? { ...s, ...patch } : s));
  }

  const showSample = () =>
    setState({ status: "done", plan: SAMPLE_PLAN, sample: true, context: null, view: "take", step: 0, report: false });

  function showRoads() {
    controller.current?.abort();
    setState({ status: "roads" });
  }

  /** A saved road opens at the full report: the conversation was had when it was made. */
  const openRoad = (road: SavedRoad) =>
    setState({ status: "done", plan: road.plan, sample: false, context: road.context, view: "take", step: 0, report: true });

  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <a className="wordmark" href="/">
            <Logo size={34} />
            <span className="brand">KapexAI</span>
          </a>
          <nav className="topnav" aria-label="Site">
            {landing && <a href="#how">{t.howItWorks}</a>}
            <button type="button" className="link" onClick={showSample}>
              {t.sampleReport}
            </button>
            <button
              type="button"
              className="link"
              aria-current={state.status === "roads" ? "page" : undefined}
              onClick={showRoads}
            >
              {t.myRoads}
            </button>
            <button type="button" className="pill" onClick={restart}>
              {t.startPlan}
            </button>
            {LANGS.length > 1 && (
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
            )}
          </nav>
        </div>
      </header>

      <main className="page">
        {landing ? (
          <>
            <section className="hero">
              <div className="hero-copy">
                <p className="hero-badge">
                  <span className="badge-dot" aria-hidden="true" />
                  {t.heroBadge}
                </p>
                <h1>
                  <span>{t.heroTitle[0]}</span> <span className="hero-accent">{t.heroTitle[1]}</span>
                </h1>
                <p className="lede">{t.lede}</p>

                <form
                  className="brief"
                  onSubmit={(e) => {
                    e.preventDefault();
                    start();
                  }}
                >
                  <label htmlFor="query" className="visually-hidden">
                    {t.queryLabel}
                  </label>
                  <div className="brief-box">
                    <textarea
                      id="query"
                      ref={input}
                      rows={2}
                      maxLength={2000}
                      value={query}
                      placeholder={typed}
                      aria-describedby="query-help"
                      onFocus={stopTyping}
                      onChange={(e) => setQuery(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) start();
                      }}
                    />
                    <button type="submit" className="go" disabled={busy}>
                      {t.submit}
                    </button>
                  </div>
                  <p id="query-help" className="brief-help">
                    {t.queryHelp}
                  </p>

                  <div aria-live="polite" ref={status} className="status">
                    {state.status === "reading" && <Waiting message={t.reading} onCancel={restart} />}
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
                            className="chip"
                            onClick={() => {
                              stopTyping();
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
              </div>
              <RouteMap />
            </section>
            <Intro onSample={showSample} />
          </>
        ) : state.status === "roads" ? (
          <div className="talk roads-page" ref={talk}>
            <MyRoads headingRef={heading} onOpen={openRoad} onStart={restart} />
          </div>
        ) : state.status === "done" && state.report ? (
          <div className="results" ref={results}>
            <p className="report-back">
              <button type="button" className="quiet" onClick={() => go({ report: false })}>
                <span aria-hidden="true">←</span> {t.backToTalk}
              </button>
            </p>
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
          </div>
        ) : (
          <div className="talk" ref={talk}>
            <Talk
              state={state}
              headingRef={heading}
              onAnswer={answer}
              onCancel={restart}
              onRestart={restart}
              go={go}
            />
          </div>
        )}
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

/** A key that changes whenever the conversation moves on: a new stage, question or step. */
function momentKey(state: State): string | null {
  switch (state.status) {
    case "reading":
      return state.talking ? "reading" : null;
    case "asking":
      return `asking:${state.asks[state.index].question.id}:${state.index}`;
    case "planning":
      return "planning";
    case "roads":
      return "roads";
    case "error":
      return state.talking ? "error" : null;
    case "done":
      return state.report ? null : `done:${planKey(state.plan)}:${state.view}:${state.step}`;
    default:
      return null;
  }
}

/** The conversation itself, for every state but the landing page and the full report. */
function Talk({ state, headingRef, onAnswer, onCancel, onRestart, go }: {
  state: State;
  headingRef: RefObject<HTMLHeadingElement | null>;
  onAnswer: (value: string, skip?: boolean) => void;
  onCancel: () => void;
  onRestart: () => void;
  go: (patch: Partial<Extract<State, { status: "done" }>>) => void;
}) {
  const { t, lang } = useLang();

  if (state.status === "done") {
    const { plan } = state;
    const numbers = sourceNumbers(plan);
    const steps = stepOrder(plan);
    const key = keyNumbers(plan, lang);
    const names = stageNames(key.length > 0, lang);
    const toEnd = () => go({ view: "end" });

    if (state.view === "take") {
      return (
        <>
          <StageBar names={names} current={2} />
          <Say text={t.sayTake} headingRef={headingRef}>
            {state.sample && <p className="say-note">{t.sampleBanner}</p>}
            {state.context && plan.language !== lang && <p className="say-note">{t.otherLanguage}</p>}
          </Say>
          <div className="talk-body">
            <TakeView
              plan={plan}
              onNext={() => (steps.length > 0 ? go({ view: "steps", step: 0 }) : toEnd())}
            />
          </div>
        </>
      );
    }

    if (state.view === "steps" && steps.length > 0) {
      const i = Math.min(state.step, steps.length - 1);
      const last = i === steps.length - 1;
      const say = i === 0 ? t.sayFirstStep : last ? t.sayLastStep : t.sayNextStep;
      return (
        <>
          <StageBar names={names} current={3} />
          <Say text={say} headingRef={headingRef} />
          <div className="talk-body">
            <Road
              steps={steps}
              states={nodeStates(steps.map(() => false), i, true)}
              onPick={(index) => go({ step: index })}
            />
            <StepView
              plan={plan}
              numbers={numbers}
              steps={steps}
              index={i}
              nextLabel={last ? (key.length > 0 ? t.showNumbers : t.finish) : t.nextStep}
              onNext={() => (last ? toEnd() : go({ step: i + 1 }))}
              onBack={() => (i === 0 ? go({ view: "take" }) : go({ step: i - 1 }))}
              onAll={() => go({ report: true })}
            />
          </div>
        </>
      );
    }

    const say = key.length > 0 ? t.sayNumbers : isTrade(plan.direction) ? t.sayFiguresMissing : t.sayNoFigures;
    return (
      <>
        <StageBar names={names} current={4} />
        <Say text={say} headingRef={headingRef}>
          {state.sample && <p className="say-note">{t.sampleBanner}</p>}
        </Say>
        <div className="talk-body">
          <EndView
            plan={plan}
            numbers={numbers}
            keyNumbers={key}
            canAsk={state.context !== null}
            onReport={() => go({ report: true })}
            onRestart={onRestart}
          />
        </div>
      </>
    );
  }

  const names = stageNames(true, lang);

  if (state.status === "asking") {
    const ask = state.asks[state.index];
    // While the path is being asked, the backend's reading of it is only a guess: say nothing yet.
    const sofar = state.understood && ask.question.id !== "direction" ? forLine(state.understood, lang) : null;
    return (
      <>
        <StageBar names={names} current={1} />
        <Say text={state.first ? t.sayAsk : t.sayAskMore} headingRef={headingRef}>
          {sofar && (
            <p className="say-note">
              {t.soFar}{" "}
              {sofar.map((part, i) => (part.strong ? <strong key={i}>{part.text}</strong> : <span key={i}>{part.text}</span>))}
            </p>
          )}
        </Say>
        <div className="talk-body">
          <OneQuestion
            key={`${ask.question.id}:${state.index}`}
            ask={ask}
            values={state.values}
            onAnswer={(value) => onAnswer(value)}
            onSkip={() => onAnswer("", true)}
          />
        </div>
      </>
    );
  }

  if (state.status === "planning") {
    return (
      <>
        <StageBar names={names} current={2} />
        <Say text={t.sayPlanning} headingRef={headingRef} />
        <div className="talk-body" aria-live="polite">
          <Waiting message={t.planning} note={t.planningNote} onCancel={onCancel} />
        </div>
      </>
    );
  }

  if (state.status === "error") {
    return (
      <>
        <StageBar names={names} current={1} />
        <Say text={state.message} headingRef={headingRef} />
        <div className="talk-body">
          <Actions>
            {state.retry && (
              <button type="button" className="primary" onClick={state.retry}>
                {t.tryAgain}
              </button>
            )}
            <button type="button" className="quiet" onClick={onRestart}>
              {t.startAgain}
            </button>
          </Actions>
        </div>
      </>
    );
  }

  // Reading the answers again, between rounds of questions.
  return (
    <>
      <StageBar names={names} current={1} />
      <Say text={t.sayReading} headingRef={headingRef} />
      <div className="talk-body" aria-live="polite">
        <Waiting message={t.reading} onCancel={onCancel} />
      </div>
    </>
  );
}
