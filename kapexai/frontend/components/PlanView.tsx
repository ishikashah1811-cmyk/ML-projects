"use client";

import { useEffect, useState } from "react";

import { isTrade } from "@/lib/intake";
import { day, exactFact, longDate, market, planKey, sourceNumbers } from "@/lib/plan";
import type { Answers, Plan, Understood } from "@/lib/types";
import { AskBox } from "./AskBox";
import { AssessmentCard } from "./AssessmentCard";
import { ChangePlan } from "./ChangePlan";
import { FactText } from "./FactText";
import { useLang } from "./LangProvider";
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
  const { t, lang } = useLang();
  const numbers = sourceNumbers(plan);
  const facts = Object.values(plan.facts);
  const storageKey = `kapexai:done:${planKey(plan)}`;
  const [done, setDone] = useState<Set<string>>(() => loadDone(storageKey));
  // When this report was shown; the key on PlanView makes a new plan get a new date.
  const [prepared] = useState(() => new Date());
  const count = plan.steps.filter((s) => done.has(s.id)).length;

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

  const sections: Section[] = [
    { id: "overview", label: t.nav.overview },
    ...(plan.assessment ? [{ id: "assessment", label: t.nav.assessment }] : []),
    ...(market(plan) ? [{ id: "market", label: t.nav.market }] : []),
    { id: "steps", label: t.nav.steps },
    ...(plan.frameworks.length ? [{ id: "analysis", label: t.nav.analysis }] : []),
    ...(context ? [{ id: "ask", label: t.nav.ask }] : []),
    ...(facts.length ? [{ id: "sources", label: t.nav.sources }] : []),
  ];

  return (
    <article className="plan">
      {sample && (
        <p className="banner">{t.sampleBanner}</p>
      )}
      {context && plan.language !== lang && (
        <p className="banner lang-note">
          {t.otherLanguage}{" "}
          <button type="button" className="text-btn" onClick={() => onReplan(context.answers)}>
            {t.remake}
          </button>
        </p>
      )}
      <header className="plan-head" id="overview">
        <div className="report-top">
          <p className="eyebrow">{sample ? t.eyebrowSample : t.eyebrowReport}</p>
          <button type="button" className="chip print-btn" onClick={() => window.print()}>
            {t.savePdf}
          </button>
        </div>
        <h2>{plan.title}</h2>
        <dl className="report-meta">
          <div>
            <dt>{t.preparedFor}</dt>
            <dd>“{plan.query}”</dd>
          </div>
          <div>
            <dt>{t.date}</dt>
            <dd>{longDate(prepared, lang)}</dd>
          </div>
          <div>
            <dt>{t.pathLabel}</dt>
            <dd>{t.paths[plan.direction]}</dd>
          </div>
          <div>
            <dt>{t.basedOn}</dt>
            <dd>
              {facts.length > 0
                ? t.figures(facts.length)
                : isTrade(plan.direction)
                  ? t.noTradeFigures
                  : t.adviserGuidance}
            </dd>
          </div>
        </dl>
        {context?.understood && (
          <ChangePlan understood={context.understood} answers={context.answers} onSubmit={onReplan} />
        )}
        {plan.summary && (
          <p className="summary">
            <FactText text={plan.summary} facts={plan.facts} numbers={numbers} />
          </p>
        )}
      </header>

      <PlanNav sections={sections} done={count} total={plan.steps.length} />

      {plan.assessment && <AssessmentCard assessment={plan.assessment} plan={plan} numbers={numbers} />}

      <MarketChart plan={plan} numbers={numbers} />

      <StepPath plan={plan} numbers={numbers} done={done} onToggle={toggle} onReset={() => update(new Set())} />

      {plan.frameworks.length > 0 && (
        <section id="analysis" className="section" aria-labelledby="analysis-title">
          <h3 id="analysis-title">{t.analysisTitle}</h3>
          {plan.frameworks.map((fw) => (
            <div key={fw.framework} className="framework-block">
              <h4 className="framework-title">{fw.title}</h4>
              <div className="framework">
                {fw.groups.map((group) => (
                  <div key={group.heading} className="group">
                    <h5>{group.heading}</h5>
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
            </div>
          ))}
        </section>
      )}

      {plan.insufficient_data.length > 0 && (
        <section className="section gaps" aria-labelledby="gaps-title">
          <h3 id="gaps-title">{t.gapsTitle}</h3>
          <p className="muted">{t.gapsNote}</p>
          <ul>
            {plan.insufficient_data.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      )}

      {context && <AskBox plan={plan} numbers={numbers} />}

      {facts.length > 0 && (
        <section id="sources" className="section" aria-labelledby="sources-title">
          <h3 id="sources-title">{t.sourcesTitle}</h3>
          <ol className="sources">
            {facts.map((fact) => (
              <li key={fact.id} id={`source-${fact.id}`}>
                <span className="source-num" aria-hidden="true">{numbers.get(fact.id)}</span>
                <div>
                  <p className="source-value">{exactFact(fact, lang)}</p>
                  <p>{fact.label}</p>
                  <p className="muted">
                    <a href={fact.url} target="_blank" rel="noopener noreferrer">
                      {fact.source_name}
                    </a>{" "}
                    · {t.retrieved} {day(fact.retrieved_at)}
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

interface Section {
  id: string;
  label: string;
}

/** Sticky bar: jump between sections (the one on screen is highlighted) and see progress. */
function PlanNav({ sections, done, total }: { sections: Section[]; done: number; total: number }) {
  const { t } = useLang();
  const [active, setActive] = useState(sections[0].id);
  const ids = sections.map((s) => s.id).join(" ");

  useEffect(() => {
    const visible = new Map<string, number>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) visible.set(e.target.id, e.boundingClientRect.top);
          else visible.delete(e.target.id);
        }
        const top = [...visible.entries()].sort((a, b) => a[1] - b[1])[0];
        if (top) setActive(top[0]);
      },
      { rootMargin: "-20% 0px -55% 0px" },
    );
    for (const id of ids.split(" ")) {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    }
    return () => observer.disconnect();
  }, [ids]);

  const share = total ? done / total : 0;
  return (
    <nav className="plan-nav" aria-label={t.planSections}>
      <ul>
        {sections.map((s) => (
          <li key={s.id}>
            <a href={`#${s.id}`} aria-current={active === s.id ? "location" : undefined}>
              {s.label}
            </a>
          </li>
        ))}
      </ul>
      <a className="ring" href="#steps" aria-label={t.progress(done, total)}>
        <svg viewBox="0 0 36 36" aria-hidden="true">
          <circle cx="18" cy="18" r="15" className="ring-track" />
          <circle
            cx="18"
            cy="18"
            r="15"
            className="ring-fill"
            strokeDasharray={`${share * 94.25} 94.25`}
            transform="rotate(-90 18 18)"
          />
        </svg>
        <span>
          {done}/{total}
        </span>
      </a>
    </nav>
  );
}
