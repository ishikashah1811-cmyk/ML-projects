"use client";

import { useState } from "react";

import { exactFact, market, percent, shortNumber } from "@/lib/plan";
import type { Fact, Plan } from "@/lib/types";
import { useLang } from "./LangProvider";

/**
 * The trade figures as tiles and a bar chart, drawn by code from the facts' tags.
 * Your market is highlighted; the rest are context. Every value links to its source.
 */
export function MarketChart({ plan, numbers }: { plan: Plan; numbers: Map<string, number> }) {
  const { t, lang } = useLang();
  const [asTable, setAsTable] = useState(false);
  const data = market(plan);
  if (!data) return null;

  const { bars, total, previous, weight, change, share, period, product } = data;
  const reporter = t.country(data.reporter);
  const exports = data.flow === "export";
  const focus = bars.find((b) => b.focus);
  const max = Math.max(...bars.map((b) => b.fact.value), 0);
  const ref = (fact: Fact) => <SourceRef key={fact.id} fact={fact} n={numbers.get(fact.id)} />;
  const exact = (fact: Fact) => exactFact(fact, lang);

  return (
    <section id="market" className="section market" aria-labelledby="market-title">
      <h3 id="market-title">{t.marketTitle}</h3>

      <dl className="stats">
        {total && (
          <div className="stat">
            <dt>{t.total(reporter, exports, period)}</dt>
            <dd className="stat-value">
              {shortNumber(total.value, lang)} <span className="stat-unit">{total.unit}</span> {ref(total)}
            </dd>
            {change !== undefined && previous && (
              <dd className={change >= 0 ? "stat-note up" : "stat-note down"}>
                <span aria-hidden="true">{change >= 0 ? "▲" : "▼"}</span>{" "}
                {t.changeNote(percent(Math.abs(change), lang), change >= 0, previous.data_period)} {ref(previous)}
              </dd>
            )}
          </div>
        )}
        {focus && share !== undefined && (
          <div className="stat">
            <dt>{t.share(exports, focus.partner)}</dt>
            <dd className="stat-value">{percent(share, lang)}</dd>
            <dd className="stat-note">
              {t.shareOf} {ref(focus.fact)} {t.and} {total && ref(total)}
            </dd>
          </div>
        )}
        {weight && (
          <div className="stat">
            <dt>{t.weight(period)}</dt>
            <dd className="stat-value">
              {shortNumber(weight.value, lang)} <span className="stat-unit">{weight.unit}</span> {ref(weight)}
            </dd>
          </div>
        )}
      </dl>

      {bars.length > 0 && (
        <figure className="chart">
          <figcaption>{t.caption(reporter, exports, product, period)}</figcaption>
          {asTable ? (
            <table className="chart-table">
              <thead>
                <tr>
                  <th scope="col">{t.countryCol}</th>
                  <th scope="col">{t.valueCol}</th>
                  <th scope="col">{t.sourceCol}</th>
                </tr>
              </thead>
              <tbody>
                {bars.map((b) => (
                  <tr key={b.fact.id}>
                    <th scope="row">
                      {b.partner}
                      {b.focus && <span className="you">{t.yourMarket}</span>}
                    </th>
                    <td>{exact(b.fact)}</td>
                    <td>{ref(b.fact)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <ol className="bars">
              {bars.map((b, i) => (
                <li key={b.fact.id} className={b.focus ? "bar-row is-focus" : "bar-row"}>
                  <span className="bar-label">
                    {b.partner}
                    {b.focus && <span className="you">{t.yourMarket}</span>}
                  </span>
                  <a
                    className="bar-track"
                    href={`#source-${b.fact.id}`}
                    aria-label={`${b.partner}: ${exact(b.fact)}, ${t.sourceN(numbers.get(b.fact.id))}`}
                  >
                    <span
                      className="bar"
                      style={{ width: `${max > 0 ? (b.fact.value / max) * 72 : 0}%`, animationDelay: `${i * 70}ms` }}
                    />
                    <span className="bar-value">
                      {shortNumber(b.fact.value, lang)} {b.fact.unit}
                    </span>
                    <span className="bar-tip" aria-hidden="true">
                      <strong>{exact(b.fact)}</strong>
                      <span>
                        {b.partner} · {b.fact.source_name} [{numbers.get(b.fact.id)}]
                      </span>
                    </span>
                  </a>
                </li>
              ))}
            </ol>
          )}
          <button type="button" className="link chart-toggle" onClick={() => setAsTable((t) => !t)}>
            {asTable ? t.showChart : t.showTable}
          </button>
        </figure>
      )}
    </section>
  );
}

function SourceRef({ fact, n }: { fact: Fact; n: number | undefined }) {
  const { lang } = useLang();
  return (
    <a className="ref" href={`#source-${fact.id}`} title={`${fact.label}: ${exactFact(fact, lang)}`}>
      [{n}]
    </a>
  );
}
