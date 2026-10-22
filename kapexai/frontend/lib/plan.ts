// Pure helpers for showing a Plan. No React here, so they can be tested with node --test.

import type { Fact, Plan, Step } from "./types";

const PLACEHOLDER_RE = /\{([a-z0-9_]+)\}/g;

export type Segment =
  | { kind: "text"; text: string }
  | { kind: "fact"; id: string; fact: Fact | undefined };

/** Splits text into plain text and {fact_id} placeholders, in order. */
export function splitFacts(text: string, facts: Record<string, Fact>): Segment[] {
  const out: Segment[] = [];
  let last = 0;
  for (const match of text.matchAll(PLACEHOLDER_RE)) {
    const start = match.index ?? 0;
    if (start > last) out.push({ kind: "text", text: text.slice(last, start) });
    out.push({ kind: "fact", id: match[1], fact: facts[match[1]] });
    last = start + match[0].length;
  }
  if (last < text.length) out.push({ kind: "text", text: text.slice(last) });
  return out;
}

const EXACT = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const SHORT = new Intl.NumberFormat("en-US", {
  notation: "compact",
  compactDisplay: "long",
  maximumFractionDigits: 1,
});

/** Same as the backend's short_number(): "27 million" from a million up, every digit below. */
export function shortNumber(value: number): string {
  const size = Math.abs(value);
  return size >= 1e6 && size < 1e15 ? SHORT.format(value) : EXACT.format(value);
}

/** Same as the backend's Fact.display(), for reading: "27 million USD (2025)". */
export function displayFact(fact: Fact): string {
  return `${shortNumber(fact.value)} ${fact.unit} (${fact.data_period})`;
}

/** Same as the backend's Fact.exact(), every digit: "27,006,969.36 USD (2025)". */
export function exactFact(fact: Fact): string {
  return `${EXACT.format(fact.value)} ${fact.unit} (${fact.data_period})`;
}

/** 1-based footnote number for each fact, in the order the plan lists them. */
export function sourceNumbers(plan: Plan): Map<string, number> {
  return new Map(Object.keys(plan.facts).map((id, i) => [id, i + 1]));
}

/**
 * Groups steps into stages. A step's stage is one more than the latest stage of
 * anything it depends on, so steps in the same stage can run side by side.
 * Order within a stage follows the plan.
 */
export function stages(steps: Step[]): Step[][] {
  const byId = new Map(steps.map((s) => [s.id, s]));
  const depth = new Map<string, number>();

  const visit = (step: Step, path: Set<string>): number => {
    const known = depth.get(step.id);
    if (known !== undefined) return known;
    path.add(step.id);
    let d = 0;
    for (const dep of step.depends_on) {
      const parent = byId.get(dep);
      // The backend removes unknown and circular dependencies; skip them here too.
      if (parent && !path.has(dep)) d = Math.max(d, visit(parent, path) + 1);
    }
    path.delete(step.id);
    depth.set(step.id, d);
    return d;
  };

  const out: Step[][] = [];
  for (const step of steps) {
    const d = visit(step, new Set());
    (out[d] ??= []).push(step);
  }
  return out.filter(Boolean);
}

/** ISO date only, the same on server and client: "2026-10-20". */
export function day(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toISOString().slice(0, 10);
}
