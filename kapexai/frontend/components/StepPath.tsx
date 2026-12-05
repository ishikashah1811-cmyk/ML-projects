"use client";

import { useState } from "react";

import { readySteps, stages } from "@/lib/plan";
import type { Plan, Step, StepKind } from "@/lib/types";
import { FactText } from "./FactText";

const KIND_LABEL: Record<StepKind, string> = {
  research: "Research",
  production: "Production",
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

/** The steps as a timeline: tick the circle to mark a step done, open a step to see how. */
export function StepPath({ plan, numbers, done, onToggle, onReset }: Props) {
  const [open, setOpen] = useState<Set<string>>(new Set());
  const groups = stages(plan.steps);
  const titles = new Map(plan.steps.map((s) => [s.id, s.title]));
  const ready = readySteps(plan.steps, done);
  const next = plan.steps.find((s) => ready.has(s.id));
  const allOpen = open.size === plan.steps.length;
  let n = 0;

  const toggleOpen = (id: string) =>
    setOpen((o) => {
      const copy = new Set(o);
      if (copy.has(id)) copy.delete(id);
      else copy.add(id);
      return copy;
    });

  return (
    <section id="steps" className="section" aria-labelledby="path-title">
      <div className="section-head">
        <h3 id="path-title">Your action plan</h3>
        <div className="section-tools">
          <button
            type="button"
            className="text-btn"
            onClick={() => setOpen(allOpen ? new Set() : new Set(plan.steps.map((s) => s.id)))}
          >
            {allOpen ? "Close all" : "Open all"}
          </button>
          {done.size > 0 && (
            <button type="button" className="text-btn" onClick={onReset}>
              Start over
            </button>
          )}
        </div>
      </div>

      <p className="next-up">
        {next ? (
          <>
            <span className="next-label">Next up</span>{" "}
            <a href={`#step-${next.id}`} onClick={() => setOpen((o) => new Set(o).add(next.id))}>
              {next.title}
            </a>
            {next.first_action && (
              <span className="muted">
                {" · "}
                <FactText text={next.first_action} facts={plan.facts} numbers={numbers} />
              </span>
            )}
          </>
        ) : (
          <>
            <span className="next-label done-label">All done</span> Time to ship your first order.
          </>
        )}
      </p>

      <ol className="timeline">
        {groups.map((group, i) => (
          <li key={i} className="stage">
            <p className="stage-label">
              Stage {i + 1}
              {group.length > 1 && <span> · these can run side by side</span>}
            </p>
            <ol className="stage-steps">
              {group.map((step) => {
                n += 1;
                return (
                  <StepRow
                    key={step.id}
                    step={step}
                    n={n}
                    plan={plan}
                    numbers={numbers}
                    done={done.has(step.id)}
                    ready={ready.has(step.id)}
                    open={open.has(step.id)}
                    after={step.depends_on.map((id) => titles.get(id) ?? id)}
                    onToggle={() => onToggle(step.id)}
                    onOpen={() => toggleOpen(step.id)}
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

interface RowProps {
  step: Step;
  n: number;
  plan: Plan;
  numbers: Map<string, number>;
  done: boolean;
  ready: boolean;
  open: boolean;
  after: string[];
  onToggle: () => void;
  onOpen: () => void;
}

function StepRow({ step, n, plan, numbers, done, ready, open, after, onToggle, onOpen }: RowProps) {
  const details = Boolean(step.first_action || step.done_when || step.needs.length);
  const classes = ["step", done && "is-done", ready && "is-ready", open && "is-open"].filter(Boolean);

  return (
    <li id={`step-${step.id}`} className={classes.join(" ")}>
      <label className="node" title={done ? "Mark as not done" : "Mark as done"}>
        <input type="checkbox" checked={done} onChange={onToggle} aria-label={`Done: ${step.title}`} />
        <span aria-hidden="true">{done ? "✓" : n}</span>
      </label>

      <div className="step-body">
        <p className="step-meta">
          <span className="kind">{KIND_LABEL[step.kind]}</span>
          {ready && <span className="badge">Start here</span>}
          {after.length > 0 && <span className="after">after {after.join(", ")}</span>}
        </p>
        {details ? (
          <h4>
            <button
              type="button"
              className="step-toggle"
              aria-expanded={open}
              aria-controls={`details-${step.id}`}
              onClick={onOpen}
            >
              {step.title}
              <span className="chevron" aria-hidden="true" />
            </button>
          </h4>
        ) : (
          <h4>{step.title}</h4>
        )}
        <p className="step-desc">
          <FactText text={step.description} facts={plan.facts} numbers={numbers} />
        </p>

        {details && (
          <div id={`details-${step.id}`} className="details" hidden={!open}>
            {step.first_action && (
              <div className="detail">
                <span className="detail-label">Do this first</span>
                <p>
                  <FactText text={step.first_action} facts={plan.facts} numbers={numbers} />
                </p>
              </div>
            )}
            {step.done_when && (
              <div className="detail">
                <span className="detail-label">You&rsquo;re done when</span>
                <p>
                  <FactText text={step.done_when} facts={plan.facts} numbers={numbers} />
                </p>
              </div>
            )}
            {step.needs.length > 0 && (
              <div className="detail">
                <span className="detail-label">You&rsquo;ll need</span>
                <ul className="needs">
                  {step.needs.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </li>
  );
}
