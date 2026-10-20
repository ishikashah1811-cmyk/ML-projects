import { day, displayFact, sourceNumbers } from "@/lib/plan";
import type { Plan } from "@/lib/types";
import { FactText } from "./FactText";
import { StepPath } from "./StepPath";

export function PlanView({ plan, sample }: { plan: Plan; sample: boolean }) {
  const numbers = sourceNumbers(plan);
  const facts = Object.values(plan.facts);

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

      <StepPath plan={plan} numbers={numbers} />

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
                  <p className="source-value">{displayFact(fact)}</p>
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
