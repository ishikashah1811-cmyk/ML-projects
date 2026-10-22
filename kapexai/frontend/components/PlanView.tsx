"use client";

import { useState } from "react";

import { day, exactFact, planKey, sourceNumbers } from "@/lib/plan";
import type { Answers, Plan, Understood } from "@/lib/types";
import { AskBox } from "./AskBox";
import { ChangePlan } from "./ChangePlan";
import { FactText } from "./FactText";
import { MarketChart } from "./MarketChart";
import { StepPath } from "./StepPath";

/** Ticked steps live in this browser only; if storage is blocked, ticks last until the page closes. */
function loadDone(key: string): Set<string> {
  try {
    const saved = JSON.parse(window.localStorage.getItem(key) ?? "[]");
    return new Set(Array.isArray(saved) ? saved.filter((id) => typeof id === "string") : []);
  } catch {
    return new Set();
  }
}

function saveDone(key: string, done: Set<string>): void {
  try {
    window.localStorage.setItem(key, JSON.stringify([...done]));
  } catch {
    // Private mode or storage blocked: keep the ticks in memory only.
  }
}

/** What a plan was made from, so it can be changed and made again, or asked about. */
export interface PlanContext {
  query: string;
  answers: Answers;
  understood: Understood | null;
}

interface Props {
  plan: Plan;
  sample: boolean;
  context: PlanContext | null;
  onReplan: (answers: Answers) => void;
}

/** Render with key={planKey(plan)} so a new plan starts from its own saved ticks. */
export function PlanView({ plan, sample, context, onReplan }: Props) {
  const numbers = sourceNumbers(plan);
  const facts = Object.values(plan.facts);
  const storageKey = `kapexai:done:${planKey(plan)}`;
  const [done, setDone] = useState<Set<string>>(() => loadDone(storageKey));

  function update(next: Set<string>) {
    setDone(next);
    saveDone(storageKey, next);
  }

  function toggle(id: string) {
    const next = new Set(done);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    update(next);
  }

  return (
    <article className="plan">
      {sample && (
        <p className="banner">
          Sample plan with made-up numbers, to preview the layout. Not real trade data.
        </p>
      )}
      <header className="plan-head">
        <p className="eyebrow">Your plan</p>
        <h2>{plan.title}</h2>
        <p className="muted">You asked: “{plan.query}”</p>
      </header>

      {context?.understood && (
        <ChangePlan understood={context.understood} answers={context.answers} onSubmit={onReplan} />
      )}

      {plan.summary && (
        <p className="summary">
          <FactText text={plan.summary} facts={plan.facts} numbers={numbers} />
        </p>
      )}

      <MarketChart plan={plan} numbers={numbers} />

      <StepPath plan={plan} numbers={numbers} done={done} onToggle={toggle} onReset={() => update(new Set())} />

      {context && <AskBox plan={plan} numbers={numbers} />}

      {plan.frameworks.map((fw) => (
        <section key={fw.framework} className="section">
          <h3>{fw.title}</h3>
          <div className="framework">
            {fw.groups.map((group) => (
              <div key={group.heading} className="group">
                <h4>{group.heading}</h4>
                <ul>
                  {group.claims.map((claim, i) => (
                    <li key={i}>
                      <FactText text={claim.text} facts={plan.facts} numbers={numbers} />
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>
      ))}

      {plan.insufficient_data.length > 0 && (
        <section className="section gaps">
          <h3>We could not find reliable data for</h3>
          <p className="muted">Check these yourself before you commit money.</p>
          <ul>
            {plan.insufficient_data.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      )}

      {facts.length > 0 && (
        <section className="section" aria-labelledby="sources-title">
          <h3 id="sources-title">Sources</h3>
          <ol className="sources">
            {facts.map((fact) => (
              <li key={fact.id} id={`source-${fact.id}`}>
                <span className="source-num" aria-hidden="true">{numbers.get(fact.id)}</span>
                <div>
                  <p className="source-value">{exactFact(fact)}</p>
                  <p>{fact.label}</p>
                  <p className="muted">
                    <a href={fact.url} target="_blank" rel="noopener noreferrer">
                      {fact.source_name}
                    </a>{" "}
                    · retrieved {day(fact.retrieved_at)}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      )}

      <footer className="disclaimers">
        {plan.disclaimers.map((text) => (
          <p key={text}>{text}</p>
        ))}
      </footer>
    </article>
  );
}
