"use client";

import { useEffect, useState } from "react";

import { isTrade } from "@/lib/intake";
import { day, exactFact, longDate, market, planKey, readySteps, sourceNumbers } from "@/lib/plan";
import { nodeStates } from "@/lib/road";
import { doneKey } from "@/lib/roads";
import { stepOrder, withoutFigures } from "@/lib/stages";
import type { Answers, Plan, Step, Understood } from "@/lib/types";
import { type AskDraft, AskBox } from "./AskBox";
import { AssessmentCard } from "./AssessmentCard";
import { ChangePlan } from "./ChangePlan";
import { FactText } from "./FactText";
import { useLang } from "./LangProvider";
import { MarketChart } from "./MarketChart";
import { Road } from "./Road";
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
  const storageKey = doneKey(planKey(plan));
  const [done, setDone] = useState<Set<string>>(() => loadDone(storageKey));
  // When this report was shown; the key on PlanView makes a new plan get a new date.
  const [prepared] = useState(() => new Date());
  const count = plan.steps.filter((s) => done.has(s.id)).length;
  const [draft, setDraft] = useState<AskDraft | null>(null);
  // The road, in the order the steps can be done; "you are here" is the first one ready to start.
  const order = stepOrder(plan);
  const ready = readySteps(plan.steps, done);
  const next = order.find((s) => ready.has(s.id)) ?? null;
  const states = nodeStates(
    order.map((s) => done.has(s.id)),
    next ? order.indexOf(next) : -1,
    false,
  );

  function goToStep(step: Step) {
    const el = document.getElementById(`step-${step.id}`);
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
    el?.querySelector<HTMLElement>("button, input")?.focus({ preventScroll: true });
  }

  const askAbout = (step: Step) => setDraft({ text: t.askAbout(step.title), n: (draft?.n ?? 0) + 1 });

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
      <header className="road-head" id="overview">
        <div className="road-head-title">
          <p className="road-kicker">
            {sample
              ? t.sampleKicker(t.pathShort[plan.direction])
              : t.reportKicker(t.pathShort[plan.direction], longDate(prepared, lang))}
          </p>
          <h2>{plan.title}</h2>
        </div>
        <div className="road-head-side">
          {plan.assessment && (
            <div className={`road-verdict verdict-${plan.assessment.verdict}`}>
              <VerdictIcon verdict={plan.assessment.verdict} />
              <div>
                <p className="road-verdict-word">{t.takeBadges[plan.assessment.verdict]}</p>
                {(plan.take || plan.assessment.headline) && (
                  <p className="road-verdict-line">
                    {plan.take || <FactText text={plan.assessment.headline} facts={plan.facts} numbers={numbers} />}
                  </p>
                )}
              </div>
            </div>
          )}
          <button type="button" className="chip print-btn" onClick={() => window.print()}>
            {t.savePdf}
          </button>
        </div>
      </header>

      {order.length > 0 && (
        <Road steps={order} states={states} onPick={(i) => goToStep(order[i])} />
      )}

      {order.length > 0 && (
        <NextStep
          step={next}
          plan={plan}
          numbers={numbers}
          onDone={(step) => toggle(step.id)}
          onAsk={context ? askAbout : undefined}
          onReset={() => update(new Set())}
        />
      )}

      <div className="plan-head">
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
      </div>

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

      {context && <AskBox plan={plan} numbers={numbers} draft={draft} />}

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

/** The one thing to do now, with a way to tick it off or ask about it. */
function NextStep({ step, plan, numbers, onDone, onAsk, onReset }: {
  step: Step | null;
  plan: Plan;
  numbers: Map<string, number>;
  onDone: (step: Step) => void;
  onAsk?: (step: Step) => void;
  onReset: () => void;
}) {
  const { t } = useLang();
  if (!step) {
    return (
      <section className="next-card is-finished" aria-labelledby="next-title">
        <p className="next-kicker">{t.allDone}</p>
        <h3 id="next-title" aria-live="polite">
          {t.allDoneTitle}
        </h3>
        <p className="next-first">{t.allDoneNote}</p>
        <div className="talk-actions">
          <button type="button" className="quiet" onClick={onReset}>
            {t.startOver}
          </button>
        </div>
      </section>
    );
  }
  const description = withoutFigures(step.description);
  return (
    <section className="next-card" aria-labelledby="next-title">
      <p className="next-kicker">{t.nextStepKicker(t.kinds[step.kind])}</p>
      {/* Read out when a step is ticked and the next one takes its place. */}
      <h3 id="next-title" aria-live="polite">
        {step.title}
      </h3>
      {step.first_action ? (
        <p className="next-first">
          <strong>{t.first}</strong> <FactText text={step.first_action} facts={plan.facts} numbers={numbers} />
        </p>
      ) : (
        description && <p className="next-first">{description}</p>
      )}
      <div className="talk-actions">
        <button type="button" className="now-btn" onClick={() => onDone(step)}>
          {t.markDone}
        </button>
        {onAsk && (
          <button type="button" className="quiet" onClick={() => onAsk(step)}>
            {t.askAboutStep}
          </button>
        )}
      </div>
    </section>
  );
}

/** A tick, an "if", a warning or a question mark, beside the verdict's words. */
function VerdictIcon({ verdict }: { verdict: NonNullable<Plan["assessment"]>["verdict"] }) {
  const paths: Record<typeof verdict, string> = {
    promising: "M7 12.5l3.5 3.5 7-8",
    promising_if: "M7 12h9M13 8.5l3.5 3.5-3.5 3.5",
    hard: "M12 7v6M12 16.5v.5",
    unclear: "M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.6M12 16.5v.5",
  };
  return (
    <span className="road-verdict-icon" aria-hidden="true">
      <svg width="24" height="24" viewBox="0 0 24 24">
        <path d={paths[verdict]} fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  );
}
