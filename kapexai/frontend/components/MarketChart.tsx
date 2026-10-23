"use client";

import { useState } from "react";

import { exactFact, market, percent, shortNumber } from "@/lib/plan";
import type { Fact, Plan } from "@/lib/types";

/**
 * The trade figures as tiles and a bar chart, drawn by code from the facts' tags.
 * Your market is highlighted; the rest are context. Every value links to its source.
 */
export function MarketChart({ plan, numbers }: { plan: Plan; numbers: Map<string, number> }) {
  const [asTable, setAsTable] = useState(false);
  const data = market(plan);
  if (!data) return null;

  const { bars, total, previous, weight, change, share, period, reporter, product } = data;
  const exports = data.flow === "export";
  const flows = exports ? "exports" : "imports";
  const focus = bars.find((b) => b.focus);
  const max = Math.max(...bars.map((b) => b.fact.value), 0);
  const ref = (fact: Fact) => <SourceRef key={fact.id} fact={fact} n={numbers.get(fact.id)} />;

  return (
    <section id="market" className="section market" aria-labelledby="market-title">
      <h3 id="market-title">The market in numbers</h3>

      <dl className="stats">
        {total && (
          <div className="stat">
            <dt>
              {reporter}&rsquo;s {flows} to all countries, {period}
            </dt>
            <dd className="stat-value">
              {shortNumber(total.value)} <span className="stat-unit">{total.unit}</span> {ref(total)}
            </dd>
            {change !== undefined && previous && (
              <dd className={change >= 0 ? "stat-note up" : "stat-note down"}>
                <span aria-hidden="true">{change >= 0 ? "▲" : "▼"}</span> {percent(Math.abs(change))}{" "}
                {change >= 0 ? "up" : "down"} from {previous.data_period} {ref(previous)}
              </dd>
            )}
          </div>
        )}
        {focus && share !== undefined && (
          <div className="stat">
            <dt>
              Share {exports ? "sold to" : "bought from"} {focus.partner}
            </dt>
            <dd className="stat-value">{percent(share)}</dd>
            <dd className="stat-note">
              of the total, from {ref(focus.fact)} and {total && ref(total)}
            </dd>
          </div>
        )}
        {weight && (
          <div className="stat">
            <dt>Weight shipped, {period}</dt>
            <dd className="stat-value">
              {shortNumber(weight.value)} <span className="stat-unit">{weight.unit}</span> {ref(weight)}
            </dd>
          </div>
        )}
      </dl>

      {bars.length > 0 && (
        <figure className="chart">
          <figcaption>
            {reporter}&rsquo;s {flows} of HS {product} by {exports ? "buyer" : "supplier"} country, {period}
          </figcaption>
          {asTable ? (
            <table className="chart-table">
              <thead>
                <tr>
                  <th scope="col">Country</th>
                  <th scope="col">Value</th>
                  <th scope="col">Source</th>
                </tr>
              </thead>
              <tbody>
                {bars.map((b) => (
                  <tr key={b.fact.id}>
                    <th scope="row">
                      {b.partner}
                      {b.focus && <span className="you">your market</span>}
                    </th>
                    <td>{exactFact(b.fact)}</td>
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
                    {b.focus && <span className="you">your market</span>}
                  </span>
                  <a
                    className="bar-track"
                    href={`#source-${b.fact.id}`}
                    aria-label={`${b.partner}: ${exactFact(b.fact)}, source ${numbers.get(b.fact.id)}`}
                  >
                    <span
                      className="bar"
                      style={{ width: `${max > 0 ? (b.fact.value / max) * 72 : 0}%`, animationDelay: `${i * 70}ms` }}
                    />
                    <span className="bar-value">
                      {shortNumber(b.fact.value)} {b.fact.unit}
                    </span>
                    <span className="bar-tip" aria-hidden="true">
                      <strong>{exactFact(b.fact)}</strong>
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
            {asTable ? "Show as chart" : "Show as table"}
          </button>
        </figure>
      )}
    </section>
  );
}

function SourceRef({ fact, n }: { fact: Fact; n: number | undefined }) {
  return (
    <a className="ref" href={`#source-${fact.id}`} title={`${fact.label}: ${exactFact(fact)}`}>
      [{n}]
    </a>
  );
}
