// Pure helpers for the conversation: the user is asked about themselves, then hears the take, then
// the steps one at a time, and only at the end a few numbers. No React here, so they can be tested
// with node --test.

import { type Lang, STRINGS } from "./i18n.ts";
import { type Bar, market, percent, shortNumber, stages } from "./plan.ts";
import type { Answers, Experience, Fact, Path, Plan, Stage, Step } from "./types";

// ---------- about you ----------

export type ProfileId = "experience" | "stage";

export interface ProfileQuestion {
  id: ProfileId;
  text: string;
  options: { value: string; label: string }[];
}

const EXPERIENCE: Experience[] = ["new", "experienced"];
const STAGE: Stage[] = ["idea", "selling"];

/** The questions about the user that are not answered yet, in the words of their path. */
export function profileQuestions(path: Path, answers: Answers, lang: Lang = "en"): ProfileQuestion[] {
  const p = STRINGS[lang].profile;
  const out: ProfileQuestion[] = [];
  if (!answers.experience) {
    out.push({
      id: "experience",
      text: p.experience[path],
      options: EXPERIENCE.map((value) => ({ value, label: p.experienceOptions[value] })),
    });
  }
  if (!answers.stage) {
    out.push({ id: "stage", text: p.stage, options: STAGE.map((value) => ({ value, label: p.stageOptions[value] })) });
  }
  return out;
}

/** Answers with one profile answer added; an unknown value is ignored. */
export function withProfile(answers: Answers, id: ProfileId, value: string): Answers {
  if (id === "experience" && (EXPERIENCE as string[]).includes(value)) {
    return { ...answers, experience: value as Experience };
  }
  if (id === "stage" && (STAGE as string[]).includes(value)) return { ...answers, stage: value as Stage };
  return answers;
}

// ---------- the stages ----------

/** The five stages across the top. The last is "What's next" when there are no numbers to show. */
export function stageNames(numbers: boolean, lang: Lang = "en"): string[] {
  const t = STRINGS[lang];
  return numbers ? [...t.stageNames] : [...t.stageNames.slice(0, 4), t.stageEnd];
}

/** Sentence ends, in English and in Hindi (the danda). */
const SENTENCE_END = /(?<=[.!?\u0964])\s+/u;
const PLACEHOLDER = /\{[a-z0-9_]+\}/;

/**
 * Text with the sentences that hold figures left out, for the stages before the numbers. The
 * generator writes each step so it reads well without them; the full report keeps them all.
 */
export function withoutFigures(text: string): string {
  return text
    .split(SENTENCE_END)
    .filter((sentence) => !PLACEHOLDER.test(sentence))
    .join(" ")
    .trim();
}

/** Steps in the order to do them: each step comes after everything it depends on. */
export function stepOrder(plan: Plan): Step[] {
  return stages(plan.steps).flat();
}

// ---------- the numbers ----------

export interface KeyNumber {
  /** What the number is about: "Your market: United Arab Emirates". */
  kicker: string;
  /** The number, short: "27 million USD". */
  big: string;
  /** What it means, in a plain sentence. */
  plain: string;
  /** The sourced facts it comes from, for the exact values. */
  facts: Fact[];
}

function money(fact: Fact, lang: Lang): string {
  return `${shortNumber(fact.value, lang)} ${fact.unit}`;
}

/**
 * A share in words a first-timer can picture: "about 1 in every 6 dollars", "more than half",
 * or a percentage when neither reads well.
 */
export function portion(share: number, lang: Lang = "en"): string {
  const n = STRINGS[lang].num;
  if (share > 0.5) return n.overHalf;
  const every = Math.round(1 / share);
  if (every >= 3 && every <= 20) return n.oneIn(String(every));
  return percent(share, lang);
}

/** A change this small reads as steady, not growing or shrinking. */
const STEADY = 0.02;

/**
 * At most three numbers, each with a plain sentence: the user's market (or the biggest one),
 * whether the whole market is growing, and the other big markets. Empty when the plan has no
 * trade figures. Every number is a sourced fact; only shares and the direction of change are
 * worked out here.
 */
export function keyNumbers(plan: Plan, lang: Lang = "en"): KeyNumber[] {
  const m = market(plan);
  if (!m) return [];
  const n = STRINGS[lang].num;
  const and = ` ${STRINGS[lang].and} `;
  const exports = m.flow === "export";
  const out: KeyNumber[] = [];

  const focus = m.bars.find((b) => b.focus);
  const lead: Bar | undefined = focus ?? m.bars[0];
  if (lead) {
    let plain = n.marketPlain(lead.partner, exports, lead.fact.data_period);
    const share = m.total && m.total.value > 0 ? lead.fact.value / m.total.value : undefined;
    if (share !== undefined && share > 0 && share <= 1) plain += ` ${n.share(portion(share, lang), exports)}`;
    out.push({
      kicker: focus ? n.yourMarket(lead.partner, exports) : n.biggest(lead.partner, exports),
      big: money(lead.fact, lang),
      plain,
      facts: share !== undefined && m.total ? [lead.fact, m.total] : [lead.fact],
    });
  }

  if (m.total && m.previous && m.previous.value > 0) {
    const change = (m.total.value - m.previous.value) / m.previous.value;
    out.push({
      kicker: change > STEADY ? n.growing : change < -STEADY ? n.shrinking : n.steady,
      big: `${shortNumber(m.previous.value, lang)} → ${money(m.total, lang)}`,
      plain: n.trendPlain(m.previous.data_period, exports, m.total.data_period),
      facts: [m.previous, m.total],
    });
  } else if (m.total) {
    out.push({
      kicker: n.whole,
      big: money(m.total, lang),
      plain: n.wholePlain(m.total.data_period, exports),
      facts: [m.total],
    });
  }

  const others = m.bars.filter((b) => b !== lead).slice(0, 2);
  if (others.length > 0) {
    out.push({
      kicker: n.others(exports),
      big: others.map((b) => b.partner).join(and),
      plain: n.othersPlain(others.map((b) => `${b.partner} (${money(b.fact, lang)})`).join(and), exports),
      facts: others.map((b) => b.fact),
    });
  }
  return out;
}

/** Where the numbers come from, and that a trade code can be broader than the user's product. */
export function numbersSource(plan: Plan, lang: Lang = "en"): string {
  const m = market(plan);
  if (!m) return "";
  const first = m.total ?? m.bars[0]?.fact;
  return STRINGS[lang].num.source(first?.source_name ?? "UN Comtrade", m.product);
}
