// Pure helpers for showing a Plan. No React here, so they can be tested with node --test.

import { DATE_LOCALE, type Lang, NUMBER_LOCALE, STRINGS } from "./i18n.ts";
import type { Fact, Plan, Step, Verdict } from "./types";

/** Same words as the backend's VERDICT_LABELS. */
export const VERDICT_LABELS: Record<Verdict, string> = STRINGS.en.verdicts;

/** One formatter per language and kind, made when first needed. */
function formatter<T>(make: (lang: Lang) => T): (lang: Lang) => T {
  const made = new Map<Lang, T>();
  return (lang) => {
    if (!made.has(lang)) made.set(lang, make(lang));
    return made.get(lang)!;
  };
}

const longDates = formatter(
  (lang) => new Intl.DateTimeFormat(DATE_LOCALE[lang], { day: "numeric", month: "long", year: "numeric" }),
);

/** For the report header, in the reader's own time zone: "4 December 2026", "4 दिसंबर 2026". */
export function longDate(date: Date, lang: Lang = "en"): string {
  return longDates(lang).format(date);
}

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

/** Longest product-group note shown beside a figure; the full name is in its tooltip. */
const SCOPE_LIMIT = 70;
/** Plans made before the product_name tag: "Value of India's exports of rice (HS 100630) to …". */
const LABEL_PRODUCT_RE = /'s (?:export|import)s of (.+) \(HS \d{4,}\)/;

export interface Scope {
  /** The product code: one note per code in a text. */
  code: string;
  short: string;
  full: string;
}

/**
 * What a trade figure counts, in the tariff's own words: "rice: semi-milled or wholly milled, …".
 * Shown beside the figure so a sentence cannot make it sound narrower (basmati) or wider than it is.
 */
export function factScope(fact: Fact): Scope | null {
  const code = fact.tags?.product;
  const name = (fact.tags?.product_name ?? fact.label.match(LABEL_PRODUCT_RE)?.[1] ?? "").trim();
  if (!code || !name) return null;
  const words = /^[A-Z][a-z]/.test(name) ? name[0].toLowerCase() + name.slice(1) : name;
  // The tariff's "Rice; semi-milled …" reads as "rice: semi-milled …".
  const full = words.replace(/\s*;\s*/, ": ").replace(/\s*;\s*/g, ", ");
  if (full.length <= SCOPE_LIMIT) return { code, short: full, full };
  const cut = full.slice(0, SCOPE_LIMIT + 1);
  const end = cut.lastIndexOf(" ");
  return { code, short: `${(end > 0 ? cut.slice(0, end) : cut).replace(/[\s,]+$/, "")}…`, full };
}

/** The note for each segment: the first figure of each product group in a text gets one. */
export function scopeNotes(segments: Segment[]): (Scope | null)[] {
  const noted = new Set<string>();
  return segments.map((segment) => {
    const scope = segment.kind === "fact" && segment.fact ? factScope(segment.fact) : null;
    if (!scope || noted.has(scope.code)) return null;
    noted.add(scope.code);
    return scope;
  });
}

const exacts = formatter((lang) => new Intl.NumberFormat(NUMBER_LOCALE[lang], { maximumFractionDigits: 2 }));
const shorts = formatter(
  (lang) =>
    new Intl.NumberFormat(NUMBER_LOCALE[lang], { notation: "compact", compactDisplay: "long", maximumFractionDigits: 1 }),
);

/**
 * Same as the backend's short_number(): "27 million" from a million up, every digit below.
 * In Hindi, the Indian system: "2.7 करोड़".
 */
export function shortNumber(value: number, lang: Lang = "en"): string {
  const size = Math.abs(value);
  return size >= 1e6 && size < 1e15 ? shorts(lang).format(value) : exacts(lang).format(value);
}

/** Same as the backend's Fact.display(), for reading: "27 million USD (2025)". */
export function displayFact(fact: Fact, lang: Lang = "en"): string {
  return `${shortNumber(fact.value, lang)} ${fact.unit} (${fact.data_period})`;
}

/** Same as the backend's Fact.exact(), every digit: "27,006,969.36 USD (2025)". */
export function exactFact(fact: Fact, lang: Lang = "en"): string {
  return `${exacts(lang).format(fact.value)} ${fact.unit} (${fact.data_period})`;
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

/**
 * Fills fields an older backend leaves out (summary, step details, fact tags), so a backend
 * that was not restarted after an update can never break the page.
 */
export function normalizePlan(plan: Plan): Plan {
  return {
    ...plan,
    direction: plan.direction ?? "export",
    language: plan.language ?? "en",
    take: plan.take ?? "",
    take_why: plan.take_why ?? [],
    summary: plan.summary ?? "",
    assessment: plan.assessment
      ? {
          ...plan.assessment,
          headline: plan.assessment.headline ?? "",
          reasons: plan.assessment.reasons ?? [],
          risks: plan.assessment.risks ?? [],
          fact_ids: plan.assessment.fact_ids ?? [],
        }
      : null,
    frameworks: plan.frameworks ?? [],
    insufficient_data: plan.insufficient_data ?? [],
    disclaimers: plan.disclaimers ?? [],
    steps: plan.steps.map((s) => ({
      ...s,
      depends_on: s.depends_on ?? [],
      first_action: s.first_action ?? "",
      done_when: s.done_when ?? "",
      needs: s.needs ?? [],
      fact_ids: s.fact_ids ?? [],
    })),
    facts: Object.fromEntries(Object.entries(plan.facts ?? {}).map(([id, f]) => [id, { ...f, tags: f.tags ?? {} }])),
  };
}

// ---------- market chart ----------

/** The partner tag for totals; backend/app/fetchers/comtrade.py ALL. */
export const ALL_PARTNERS = "all countries";

export interface Bar {
  fact: Fact;
  partner: string;
  focus: boolean;
}

export interface Market {
  reporter: string;
  flow: "export" | "import";
  product: string;
  period: string;
  /** Partner countries for the latest year, biggest first. */
  bars: Bar[];
  total?: Fact;
  previous?: Fact;
  weight?: Fact;
  /** (total - previous) / previous, computed from two sourced facts. */
  change?: number;
  /** The highlighted partner's value / total, same year. */
  share?: number;
}

/** Chart data from the facts' tags, or null when the plan has no trade figures to chart. */
export function market(plan: Plan): Market | null {
  const values = Object.values(plan.facts).filter((f) => f.tags?.measure === "trade_value");
  if (values.length === 0) return null;
  const period = values.map((f) => f.data_period).sort().at(-1)!;
  const latest = values.filter((f) => f.data_period === period);
  const total = latest.find((f) => f.tags.partner === ALL_PARTNERS);
  const bars = latest
    .filter((f) => f.tags.partner !== ALL_PARTNERS)
    .map((f) => ({ fact: f, partner: f.tags.partner ?? f.label, focus: f.tags.focus === "yes" }))
    .sort((a, b) => b.fact.value - a.fact.value);
  const previous = values
    .filter((f) => f.tags.partner === ALL_PARTNERS && f.data_period < period)
    .sort((a, b) => b.data_period.localeCompare(a.data_period))[0];
  const weight = Object.values(plan.facts).find(
    (f) => f.tags?.measure === "net_weight" && f.tags.partner === ALL_PARTNERS && f.data_period === period,
  );
  const focus = bars.find((b) => b.focus);
  const tags = values[0].tags;
  return {
    reporter: tags.reporter ?? "",
    flow: tags.flow === "import" ? "import" : "export",
    product: tags.product ?? "",
    period,
    bars,
    total,
    previous,
    weight,
    change: total && previous && previous.value !== 0 ? (total.value - previous.value) / previous.value : undefined,
    share: total && focus && total.value !== 0 ? focus.fact.value / total.value : undefined,
  };
}

const percents = formatter(
  (lang) => new Intl.NumberFormat(NUMBER_LOCALE[lang], { style: "percent", maximumFractionDigits: 1 }),
);

/** 0.033 -> "3.3%". */
export function percent(fraction: number, lang: Lang = "en"): string {
  return percents(lang).format(fraction);
}

// ---------- follow-up questions ----------

/** A sample question for the empty box, in the words of the user's path. */
export function askExample(plan: Plan, lang: Lang = "en"): string {
  return STRINGS[lang].askExample[plan.direction];
}

/** Questions to offer before the user has typed one. */
export function suggestedQuestions(plan: Plan, lang: Lang = "en"): string[] {
  const q = STRINGS[lang].suggested;
  const focus = market(plan)?.bars.find((b) => b.focus);
  return [q.week, q.documents, ...(focus ? [q.compare(focus.partner)] : []), q.wrong];
}

// ---------- checklist ----------

/** Steps not done yet whose prerequisites are all done: what the user can start now. */
export function readySteps(steps: Step[], done: ReadonlySet<string>): Set<string> {
  return new Set(
    steps.filter((s) => !done.has(s.id) && s.depends_on.every((d) => done.has(d))).map((s) => s.id),
  );
}

/** A short, stable key for one plan, to remember its ticked steps in the browser. */
export function planKey(plan: Plan): string {
  let hash = 0x811c9dc5; // FNV-1a
  for (const ch of [plan.query, plan.title, ...plan.steps.map((s) => s.id)].join("\u0000")) {
    hash = Math.imul(hash ^ ch.charCodeAt(0), 0x01000193) >>> 0;
  }
  return hash.toString(36);
}

/** ISO date only, the same on server and client: "2026-10-20". */
export function day(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toISOString().slice(0, 10);
}
