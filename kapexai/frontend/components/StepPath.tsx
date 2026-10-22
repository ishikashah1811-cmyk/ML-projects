"use client";

import { useState } from "react";

import { readySteps, stages } from "@/lib/plan";
import type { Plan, Step, StepKind } from "@/lib/types";
import { FactText } from "./FactText";

const KIND_LABEL: Record<StepKind, string> = {
  research: "Research",
  legal: "Legal",
  logistics: "Logistics",
  finance: "Finance",
  sales: "Sales",
};

interface Props {
  plan: Plan;
  numbers: Map<string, number>;
  done: ReadonlySet<string>;
  onToggle: (id: string) => void;
  onReset: () => void;
}

export function StepPath({ plan, numbers, done, onToggle, onReset }: Props) {
  const groups = stages(plan.steps);
  const titles = new Map(plan.steps.map((s) => [s.id, s.title]));
  const ready = readySteps(plan.steps, done);
  const next = plan.steps.find((s) => ready.has(s.id));
  const count = plan.steps.filter((s) => done.has(s.id)).length;
  const total = plan.steps.length;
  let n = 0;

  return (
    <section className="section" aria-labelledby="path-title">
      <h3 id="path-title">Your action path</h3>

      <div className="progress-card">
        <div className="progress-head">
          <p>
            <strong>
              {count} of {total}
            </strong>{" "}
            steps done
          </p>
          {count > 0 && (
            <button type="button" className="link" onClick={onReset}>
              Start over
            </button>
          )}
        </div>
        <div
          className="progress"
          role="progressbar"
          aria-label="Steps done"
          aria-valuemin={0}
          aria-valuemax={total}
          aria-valuenow={count}
        >
          <span style={{ width: `${(count / total) * 100}%` }} />
        </div>
        {next ? (
          <p className="next-up">
            <span className="next-label">Next up</span>{" "}
            <a href={`#step-${next.id}`}>{next.title}</a>
            {next.first_action && (
              <>
                : <FactText text={next.first_action} facts={plan.facts} numbers={numbers} />
              </>
            )}
          </p>
        ) : (
          <p className="next-up">All done. Time to ship your first order.</p>
        )}
      </div>

      <ol className="stages">
        {groups.map((group, i) => (
          <li key={i} className="stage">
            <p className="stage-label">
              <span className="stage-dot" aria-hidden="true">{i + 1}</span>
              Stage {i + 1}
              {group.length > 1 && <span className="muted"> · these can run in parallel</span>}
            </p>
            <ol className="stage-steps">
              {group.map((step) => {
                n += 1;
                return (
                  <StepCard
                    key={step.id}
                    step={step}
                    n={n}
                    plan={plan}
                    numbers={numbers}
                    done={done.has(step.id)}
                    ready={ready.has(step.id)}
                    after={step.depends_on.map((id) => titles.get(id) ?? id)}
                    onToggle={() => onToggle(step.id)}
                  />
                );
              })}
            </ol>
          </li>
        ))}
      </ol>
    </section>
  );
}

interface CardProps {
  step: Step;
  n: number;
  plan: Plan;
  numbers: Map<string, number>;
  done: boolean;
  ready: boolean;
  after: string[];
  onToggle: () => void;
}

function StepCard({ step, n, plan, numbers, done, ready, after, onToggle }: CardProps) {
  const [open, setOpen] = useState(false);
  const details = Boolean(step.first_action || step.done_when || step.needs.length);
  const classes = ["step", `kind-${step.kind}`, done && "is-done", ready && "is-ready"].filter(Boolean);

  return (
    <li id={`step-${step.id}`} className={classes.join(" ")}>
      <div className="step-head">
        <label className="check">
          <input type="checkbox" checked={done} onChange={onToggle} />
          <span>Step {n}</span>
        </label>
        {ready && <span className="badge">Start here</span>}
        <span className="kind">{KIND_LABEL[step.kind]}</span>
      </div>
      <h4>{step.title}</h4>
      <p>
        <FactText text={step.description} facts={plan.facts} numbers={numbers} />
      </p>
      {details && (
        <>
          <button
            type="button"
            className="more"
            aria-expanded={open}
            aria-controls={`details-${step.id}`}
            onClick={() => setOpen((o) => !o)}
          >
            {open ? "Hide details" : "How to do it"}
          </button>
          {open && (
            <div id={`details-${step.id}`} className="details">
              {step.first_action && (
                <p>
                  <strong>Do this first.</strong>{" "}
                  <FactText text={step.first_action} facts={plan.facts} numbers={numbers} />
                </p>
              )}
              {step.done_when && (
                <p>
                  <strong>You&rsquo;re done when</strong>{" "}
                  <FactText text={lowerFirst(step.done_when)} facts={plan.facts} numbers={numbers} />
                </p>
              )}
              {step.needs.length > 0 && (
                <div>
                  <strong>You&rsquo;ll need</strong>
                  <ul className="needs">
                    {step.needs.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </>
      )}
      {after.length > 0 && <p className="after">After: {after.join(", ")}</p>}
    </li>
  );
}

/** "You have your code." reads on after "You're done when": "you have your code." */
function lowerFirst(text: string): string {
  return /^(You|Your|The|A|An)\b/.test(text) ? text[0].toLowerCase() + text.slice(1) : text;
}
