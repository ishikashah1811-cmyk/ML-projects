"use client";

import { useEffect, useState } from "react";

import { PlanError, requestCountries } from "@/lib/api";
import { type Changes, replanAnswers } from "@/lib/intake";
import type { Answers, Countries, Understood } from "@/lib/types";

/** The country lists are the same for every plan: download them once per page. */
let countriesOnce: Promise<Countries> | null = null;

interface Props {
  understood: Understood;
  answers: Answers;
  onSubmit: (answers: Answers) => void;
}

/** What the plan is for, and a form to change it and plan again. */
export function ChangePlan({ understood: u, answers, onSubmit }: Props) {
  const [open, setOpen] = useState(false);
  const exports = u.direction === "export";
  const rows: [string, string][] = [
    ["Direction", exports ? "Export" : "Import"],
    ["Product", u.product ? `${u.product.name} (HS ${u.product.key})` : "Not matched"],
    ["Your country", u.home ? u.home.name : "Not known"],
    [exports ? "Selling to" : "Buying from", u.counterpart ? u.counterpart.name : "Not chosen"],
  ];

  return (
    <section className="change" aria-labelledby="change-title">
      <div className="change-head">
        <h3 id="change-title">This plan is for</h3>
        {!open && (
          <button type="button" className="more" aria-expanded={false} onClick={() => setOpen(true)}>
            Change
          </button>
        )}
      </div>
      <dl className="for-list">
        {rows.map(([term, value]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {open && (
        <ChangeForm
          understood={u}
          onCancel={() => setOpen(false)}
          onSubmit={(changes) => onSubmit(replanAnswers(answers, changes))}
        />
      )}
    </section>
  );
}

function ChangeForm({ understood: u, onSubmit, onCancel }: {
  understood: Understood;
  onSubmit: (changes: Changes) => void;
  onCancel: () => void;
}) {
  const initial: Changes = {
    direction: u.direction,
    product: "",
    home: u.home?.key ?? "",
    market: u.counterpart?.key ?? "not_sure",
  };
  const [changes, setChanges] = useState<Changes>(initial);
  const [countries, setCountries] = useState<Countries | null>(null);
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<Changes>) => setChanges((c) => ({ ...c, ...patch }));
  const changed =
    changes.direction !== initial.direction ||
    changes.product.trim() !== "" ||
    changes.home !== initial.home ||
    changes.market !== initial.market;
  const exports = changes.direction === "export";

  useEffect(() => {
    let live = true;
    (countriesOnce ??= requestCountries())
      .then((c) => live && setCountries(c))
      .catch((e: unknown) => {
        countriesOnce = null;
        if (live) setError(e instanceof PlanError ? e.message : "Could not load the country lists.");
      });
    return () => {
      live = false;
    };
  }, []);

  return (
    <form
      className="change-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (changed) onSubmit(changes);
      }}
    >
      <fieldset className="field">
        <legend>Direction</legend>
        <div className="segmented">
          {(["export", "import"] as const).map((d) => (
            <label key={d} className={changes.direction === d ? "is-on" : undefined}>
              <input
                type="radio"
                name="direction"
                value={d}
                checked={changes.direction === d}
                onChange={() => set({ direction: d })}
              />
              {d === "export" ? "Export (sell abroad)" : "Import (buy from abroad)"}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="field">
        <label htmlFor="change-product">Product</label>
        <input
          id="change-product"
          type="text"
          maxLength={200}
          value={changes.product}
          placeholder={u.product ? `Keep: ${u.product.name}` : "Describe your product"}
          onChange={(e) => set({ product: e.target.value })}
        />
      </div>

      {error && <p className="error">{error}</p>}
      {!countries && !error && <p className="muted">Loading the country lists…</p>}
      {countries && (
        <div className="change-grid">
          <div className="field">
            <label htmlFor="change-home">Your country</label>
            <select id="change-home" value={changes.home} onChange={(e) => set({ home: e.target.value })}>
              {!changes.home && <option value="">Choose…</option>}
              {countries.reporters.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="change-market">{exports ? "Selling to" : "Buying from"}</label>
            <select id="change-market" value={changes.market} onChange={(e) => set({ market: e.target.value })}>
              <option value="not_sure">Not sure yet: show me the biggest markets</option>
              {countries.partners.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}

      <div className="intake-actions">
        <button type="submit" className="primary" disabled={!changed}>
          Update my plan
        </button>
        <button type="button" className="link" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
