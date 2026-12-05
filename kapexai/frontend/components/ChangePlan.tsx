"use client";

import { useEffect, useState } from "react";

import { PlanError, requestCountries } from "@/lib/api";
import { type Changes, PATH_LABELS, forLine, isTrade, replanAnswers } from "@/lib/intake";
import type { Answers, Countries, Path, Understood } from "@/lib/types";

/** The country lists are the same for every plan: download them once per page. */
let countriesOnce: Promise<Countries> | null = null;

interface Props {
  understood: Understood;
  answers: Answers;
  onSubmit: (answers: Answers) => void;
}

/** What the plan is for, in one line, and a form to change it and plan again. */
export function ChangePlan({ understood: u, answers, onSubmit }: Props) {
  const [open, setOpen] = useState(false);

  return (
    <section className="change" aria-label="What this plan is for">
      <p className="for-line">
        {forLine(u).map((part, i) => (part.strong ? <strong key={i}>{part.text}</strong> : <span key={i}>{part.text}</span>))}
        {!open && (
          <>
            {" "}
            <button type="button" className="text-btn" aria-expanded={false} onClick={() => setOpen(true)}>
              Change
            </button>
          </>
        )}
      </p>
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

const PATHS: Path[] = ["local", "national", "export", "import"];

function ChangeForm({ understood: u, onSubmit, onCancel }: {
  understood: Understood;
  onSubmit: (changes: Changes) => void;
  onCancel: () => void;
}) {
  const initial: Changes = {
    direction: u.direction,
    product: "",
    market: u.counterpart?.key ?? "not_sure",
    city: u.city ?? "",
  };
  const [changes, setChanges] = useState<Changes>(initial);
  const [countries, setCountries] = useState<Countries | null>(null);
  const [error, setError] = useState<string | null>(null);
  const set = (patch: Partial<Changes>) => setChanges((c) => ({ ...c, ...patch }));
  const trade = isTrade(changes.direction);
  const changed =
    changes.direction !== initial.direction ||
    changes.product.trim() !== "" ||
    (trade && changes.market !== initial.market) ||
    changes.city.trim() !== initial.city;
  const known = u.product_words || u.product?.name;

  useEffect(() => {
    if (!trade || countries) return;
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
  }, [trade, countries]);

  return (
    <form
      className="change-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (changed) onSubmit(changes);
      }}
    >
      <fieldset className="field">
        <legend>Where you sell</legend>
        <div className="segmented">
          {PATHS.map((d) => (
            <label key={d} className={changes.direction === d ? "is-on" : undefined}>
              <input
                type="radio"
                name="direction"
                value={d}
                checked={changes.direction === d}
                onChange={() => set({ direction: d })}
              />
              {PATH_LABELS[d]}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="field">
        <label htmlFor="change-product">What you sell</label>
        <input
          id="change-product"
          type="text"
          maxLength={200}
          value={changes.product}
          placeholder={known ? `Keep: ${known}` : "Describe your product"}
          onChange={(e) => set({ product: e.target.value })}
        />
      </div>

      {changes.direction === "local" && (
        <div className="field">
          <label htmlFor="change-city">Your city or town</label>
          <input
            id="change-city"
            type="text"
            maxLength={80}
            value={changes.city}
            placeholder="For example, Indore"
            onChange={(e) => set({ city: e.target.value })}
          />
        </div>
      )}

      {trade && error && <p className="error">{error}</p>}
      {trade && !countries && !error && <p className="muted">Loading the country list…</p>}
      {trade && countries && (
        <div className="field">
          <label htmlFor="change-market">{changes.direction === "export" ? "Selling to" : "Buying from"}</label>
          <select id="change-market" value={changes.market} onChange={(e) => set({ market: e.target.value })}>
            <option value="not_sure">Not sure yet: show me the biggest markets</option>
            {countries.partners.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
      )}

      <div className="intake-actions">
        <button type="submit" className="primary" disabled={!changed}>
          Update the report
        </button>
        <button type="button" className="link" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
