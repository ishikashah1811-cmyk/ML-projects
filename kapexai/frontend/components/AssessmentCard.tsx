import { VERDICT_LABELS } from "@/lib/plan";
import type { Assessment, Plan } from "@/lib/types";
import { FactText } from "./FactText";

interface Props {
  assessment: Assessment;
  plan: Plan;
  numbers: Map<string, number>;
}

/** The adviser's call, first in the report: the verdict, why, and what could go wrong. */
export function AssessmentCard({ assessment: a, plan, numbers }: Props) {
  const text = (t: string) => <FactText text={t} facts={plan.facts} numbers={numbers} />;
  return (
    <section id="assessment" className="section assessment" aria-labelledby="assessment-title">
      <h3 id="assessment-title">Our assessment</h3>
      <div className="verdict-card">
        <p className={`verdict verdict-${a.verdict}`}>
          <span className="verdict-dot" aria-hidden="true" />
          {VERDICT_LABELS[a.verdict]}
        </p>
        {a.headline && <p className="verdict-headline">{text(a.headline)}</p>}
        {a.fact_ids.length === 0 && a.verdict !== "unclear" && (
          <p className="verdict-basis muted">Based on experience with businesses like yours, not on market figures.</p>
        )}
        {(a.reasons.length > 0 || a.risks.length > 0) && (
          <div className="assessment-cols">
            {a.reasons.length > 0 && (
              <div>
                <h4>Why</h4>
                <ul className="reasons">
                  {a.reasons.map((r) => (
                    <li key={r}>{text(r)}</li>
                  ))}
                </ul>
              </div>
            )}
            {a.risks.length > 0 && (
              <div>
                <h4>Biggest risks</h4>
                <ul className="risks">
                  {a.risks.map((r) => (
                    <li key={r}>{text(r)}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
