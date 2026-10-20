import { stages } from "@/lib/plan";
import type { Plan, StepKind } from "@/lib/types";
import { FactText } from "./FactText";

const KIND_LABEL: Record<StepKind, string> = {
  research: "Research",
  legal: "Legal",
  logistics: "Logistics",
  finance: "Finance",
  sales: "Sales",
};

export function StepPath({ plan, numbers }: { plan: Plan; numbers: Map<string, number> }) {
  const groups = stages(plan.steps);
  const titles = new Map(plan.steps.map((s) => [s.id, s.title]));
  let n = 0;

  return (
    <section className="section" aria-labelledby="path-title">
      <h3 id="path-title">Your action path</h3>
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
                  <li key={step.id} id={`step-${step.id}`} className={`step kind-${step.kind}`}>
                    <p className="step-head">
                      <span>Step {n}</span>
                      <span className="kind">{KIND_LABEL[step.kind]}</span>
                    </p>
                    <h4>{step.title}</h4>
                    <p>
                      <FactText text={step.description} facts={plan.facts} numbers={numbers} />
                    </p>
                    {step.depends_on.length > 0 && (
                      <p className="after">
                        After: {step.depends_on.map((id) => titles.get(id) ?? id).join(", ")}
                      </p>
                    )}
                  </li>
                );
              })}
            </ol>
          </li>
        ))}
      </ol>
    </section>
  );
}
