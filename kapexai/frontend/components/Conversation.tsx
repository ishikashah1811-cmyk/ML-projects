"use client";

import { type ReactNode, type RefObject, useEffect, useState } from "react";

import { OTHER_PRODUCT, type Values, asRadio, canSkip } from "@/lib/intake";
import { exactFact } from "@/lib/plan";
import { type KeyNumber, type ProfileQuestion, numbersSource, withoutFigures } from "@/lib/stages";
import type { Plan, Question, Step } from "@/lib/types";
import { AskBox } from "./AskBox";
import { FactText } from "./FactText";
import { useLang } from "./LangProvider";
import { Logo } from "./Logo";

// ---------- the frame: stages across the top, then what KapexAI says ----------

/** The stages across the top. `current` is the stage the user is on; the ones before it are done. */
export function StageBar({ names, current }: { names: string[]; current: number }) {
  const { t } = useLang();
  return (
    <ol className="stage-bar" aria-label={t.stagesLabel}>
      {names.map((name, i) => (
        <li
          key={name}
          className={i < current ? "is-done" : i === current ? "is-now" : undefined}
          aria-current={i === current ? "step" : undefined}
        >
          <span className="stage-line" aria-hidden="true" />
          <span className="stage-name">{name}</span>
        </li>
      ))}
    </ol>
  );
}

/** One thing KapexAI says, as the heading of the stage. Focused when the stage changes. */
export function Say({ text, headingRef, children }: {
  text: string;
  headingRef: RefObject<HTMLHeadingElement | null>;
  children?: ReactNode;
}) {
  return (
    <div className="say">
      <Logo size={40} />
      <div className="say-text">
        <h2 ref={headingRef} tabIndex={-1}>
          {text}
        </h2>
        {children}
      </div>
    </div>
  );
}

/** A row of buttons under a card. */
export function Actions({ children }: { children: ReactNode }) {
  return <div className="talk-actions">{children}</div>;
}

// ---------- about you: one question at a time ----------

export type Ask = { from: "intake"; question: Question } | { from: "profile"; question: ProfileQuestion };

/**
 * One question. Short lists are buttons that answer at once; a country list or a description
 * needs a Continue button. An unmatched product can be skipped.
 */
export function OneQuestion({ ask, values, onAnswer, onSkip }: {
  ask: Ask;
  values: Values;
  onAnswer: (value: string) => void;
  onSkip: () => void;
}) {
  const { t } = useLang();
  const q = ask.question;
  const id = `ask-${q.id}`;
  const intake = ask.from === "intake" ? ask.question : null;
  const [value, setValue] = useState(() => (intake ? values[intake.id] ?? intake.default ?? "" : ""));

  if (!intake || asRadio(intake)) {
    return (
      <div className="ask" role="group" aria-labelledby={id}>
        <p id={id} className="ask-text">
          {q.text}
        </p>
        <div className="choices">
          {q.options.map((option) => (
            <button
              key={option.value}
              type="button"
              className="choice"
              aria-pressed={intake ? values[intake.id] === option.value : undefined}
              onClick={() => onAnswer(option.value)}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
    );
  }

  const ready = Boolean(value.trim()) || !intake.required;
  return (
    <form
      className="ask"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) onAnswer(value.trim());
      }}
    >
      <label htmlFor={id} className="ask-text">
        {q.text}
      </label>
      {intake.kind === "text" ? (
        <input id={id} type="text" maxLength={200} value={value} onChange={(e) => setValue(e.target.value)} />
      ) : (
        <select id={id} value={value} onChange={(e) => setValue(e.target.value)}>
          {!value && <option value="">{t.choose}</option>}
          {intake.options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
      <Actions>
        <button type="submit" className="primary" disabled={!ready}>
          {t.continue}
        </button>
        {canSkip(intake) && (
          <button type="button" className="quiet" onClick={onSkip}>
            {t.skipProduct}
          </button>
        )}
      </Actions>
    </form>
  );
}

/** Values for a skipped product description: plan without trade figures. */
export function skipValues(values: Values): Values {
  return { ...values, product: OTHER_PRODUCT, product_query: "" };
}

// ---------- our take: plain words, no numbers ----------

export function TakeView({ plan, onNext }: { plan: Plan; onNext: () => void }) {
  const { t } = useLang();
  const [why, setWhy] = useState(false);
  const a = plan.assessment;
  // Plans from an older backend have no take: fall back to the adviser's headline or the summary,
  // without the sentences that hold figures.
  const take = plan.take || withoutFigures(a?.headline ?? "") || withoutFigures(plan.summary);
  const reasons =
    plan.take_why.length > 0 ? plan.take_why : (a?.reasons ?? []).map(withoutFigures).filter(Boolean);

  return (
    <>
      <div className="talk-card take">
        <p className="take-title">{plan.title}</p>
        {a && (
          <p className={`verdict take-badge verdict-${a.verdict}`}>
            <span className="verdict-dot" aria-hidden="true" />
            {t.takeBadges[a.verdict]}
          </p>
        )}
        {take && <p className="take-text">{take}</p>}
        {why && (
          <div id="take-why">
            <ul className="take-why">
              {reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
            <p className="muted small">{t.numbersLater}</p>
          </div>
        )}
      </div>
      <Actions>
        <button type="button" className="primary" onClick={onNext}>
          {t.whatFirst}
        </button>
        {reasons.length > 0 && (
          <button
            type="button"
            className="quiet"
            aria-expanded={why}
            aria-controls="take-why"
            onClick={() => setWhy((w) => !w)}
          >
            {why ? t.hideWhy : t.whyThink}
          </button>
        )}
      </Actions>
    </>
  );
}

// ---------- your steps: one at a time ----------

export function StepView({ plan, numbers, steps, index, nextLabel, onNext, onBack, onAll }: {
  plan: Plan;
  numbers: Map<string, number>;
  steps: Step[];
  index: number;
  nextLabel: string;
  onNext: () => void;
  onBack: () => void;
  onAll: () => void;
}) {
  const { t } = useLang();
  const step = steps[index];
  const description = withoutFigures(step.description);
  const text = (value: string) => <FactText text={value} facts={plan.facts} numbers={numbers} linked={false} />;

  return (
    <>
      <article className="talk-card step-card">
        <p className="step-of">
          {t.stepOf(String(index + 1), String(steps.length))} <span aria-hidden="true">·</span> {t.kinds[step.kind]}
        </p>
        <h3 className="step-name">{step.title}</h3>
        {description && <p className="step-text">{description}</p>}
        {step.first_action && (
          <div className="do-first">
            <p className="do-first-label">{t.doFirst}</p>
            <p>{text(step.first_action)}</p>
          </div>
        )}
        {step.done_when && (
          <p className="step-more">
            <strong>{t.doneWhen}:</strong> {text(step.done_when)}
          </p>
        )}
        {step.needs.length > 0 && (
          <p className="step-more">
            <strong>{t.youNeed}:</strong> {step.needs.join(", ")}
          </p>
        )}
        <p className="check-note">{t.checkOfficialShort}</p>
      </article>
      <Actions>
        <button type="button" className="primary" onClick={onNext}>
          {nextLabel}
        </button>
        <button type="button" className="quiet" onClick={onBack}>
          {t.back}
        </button>
        <button type="button" className="link" onClick={onAll}>
          {t.allSteps}
        </button>
      </Actions>
    </>
  );
}

// ---------- the numbers, and what's next ----------

export function EndView({ plan, numbers, keyNumbers, canAsk, onReport, onRestart }: {
  plan: Plan;
  numbers: Map<string, number>;
  keyNumbers: KeyNumber[];
  /** False for the sample plan: there is no real plan to ask about. */
  canAsk: boolean;
  onReport: () => void;
  onRestart: () => void;
}) {
  const { t, lang } = useLang();
  return (
    <>
      {keyNumbers.length > 0 && (
        <>
          <ul className="key-numbers">
            {keyNumbers.map((n) => (
              <li key={n.kicker} className="talk-card key-number">
                <p className="kn-kicker">{n.kicker}</p>
                <p className="kn-big" title={n.facts.map((f) => `${f.label}: ${exactFact(f, lang)}`).join("\n")}>
                  {n.big}
                </p>
                <p className="kn-plain">{n.plain}</p>
              </li>
            ))}
          </ul>
          <p className="muted small">{numbersSource(plan, lang)}</p>
        </>
      )}
      <Actions>
        <button type="button" className="primary" onClick={onReport}>
          {t.fullReport}
        </button>
        <button type="button" className="quiet" onClick={onRestart}>
          {t.startAgain}
        </button>
      </Actions>
      <p className="muted small">{t.fullReportNote}</p>
      {canAsk && <AskBox plan={plan} numbers={numbers} linked={false} />}
    </>
  );
}

// ---------- waiting ----------

/** A spinner with the seconds so far, and a way out. */
export function Waiting({ message, note, onCancel }: { message: string; note?: string; onCancel: () => void }) {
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
