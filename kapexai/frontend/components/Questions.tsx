"use client";

import { useState } from "react";

import {
  OTHER_PRODUCT,
  PATH_NAMES,
  type Values,
  asRadio,
  canSkip,
  initialValues,
  isTrade,
  missingRequired,
} from "@/lib/intake";
import type { Answers, Intake, Question, Understood } from "@/lib/types";

interface Props {
  intake: Intake;
  answers: Answers;
  busy: boolean;
  onSubmit: (values: Values) => void;
}

/** What the backend understood, and the follow-up questions it asked. */
export function Questions({ intake, answers, busy, onSubmit }: Props) {
  const [values, setValues] = useState<Values>(() => initialValues(intake.questions, answers));
  const missing = missingRequired(intake.questions, values);
  const anyRequired = intake.questions.some((q) => q.required);

  return (
    <section className="intake" aria-labelledby="intake-title">
      <h2 id="intake-title">A few details first</h2>
      {intake.understood && (
        <UnderstoodSummary understood={intake.understood} pathAsked={intake.questions.some((q) => q.id === "direction")} />
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (missing.length === 0) onSubmit(values);
        }}
      >
        {intake.questions.map((q) => (
          <Field
            key={q.id}
            question={q}
            value={values[q.id] ?? ""}
            onChange={(value) => setValues((v) => ({ ...v, [q.id]: value }))}
            skipped={values.product === OTHER_PRODUCT}
            onSkip={(skip) => setValues((v) => ({ ...v, product: skip ? OTHER_PRODUCT : "" }))}
          />
        ))}
        <div className="intake-actions">
          <button type="submit" className="primary" disabled={busy || missing.length > 0}>
            {anyRequired ? "Continue" : "Prepare my report"}
          </button>
          {missing.length > 0 && <p className="muted">Answer the questions marked required to continue.</p>}
        </div>
      </form>
    </section>
  );
}

function UnderstoodSummary({ understood: u, pathAsked }: { understood: Understood; pathAsked: boolean }) {
  const rows: [string, string][] = [];
  // While the path is being asked, the backend's reading of it is only a placeholder.
  if (!pathAsked) rows.push(["Path", PATH_NAMES[u.direction]]);
  rows.push(["What you sell", u.product_words || "Not said yet"]);
  if (u.city) rows.push(["Where", u.city]);
  if (!pathAsked && isTrade(u.direction)) {
    rows.push(["Product code", u.product ? `${u.product.name} (HS ${u.product.key})` : "Not matched yet"]);
    rows.push([u.direction === "export" ? "Selling to" : "Buying from", u.counterpart ? u.counterpart.name : "Not chosen"]);
  }
  return (
    <dl className="understood">
      {rows.map(([term, value]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Field({ question: q, value, onChange, skipped, onSkip }: {
  question: Question;
  value: string;
  onChange: (value: string) => void;
  /** Only for a question where canSkip() is true: the user chose to plan without trade figures. */
  skipped: boolean;
  onSkip: (skip: boolean) => void;
}) {
  const id = `q-${q.id}`;
  const tag = q.required ? <span className="tag">required</span> : <span className="tag muted">optional</span>;

  if (q.kind === "text") {
    const skippable = canSkip(q);
    return (
      <div className="field">
        <label htmlFor={id}>
          {q.text} {tag}
        </label>
        <input
          id={id}
          type="text"
          maxLength={200}
          value={value}
          disabled={skippable && skipped}
          onChange={(e) => onChange(e.target.value)}
        />
        {skippable && (
          <label className="radio skip">
            <input type="checkbox" checked={skipped} onChange={(e) => onSkip(e.target.checked)} />
            <span>Skip this and plan without trade figures (for example, if you sell a service)</span>
          </label>
        )}
      </div>
    );
  }

  if (asRadio(q)) {
    return (
      <fieldset className="field">
        <legend>
          {q.text} {tag}
        </legend>
        {q.options.map((option) => (
          <label key={option.value} className="radio">
            <input
              type="radio"
              name={id}
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </fieldset>
    );
  }

  return (
    <div className="field">
      <label htmlFor={id}>
        {q.text} {tag}
      </label>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        {!value && <option value="">Choose…</option>}
        {q.options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}
