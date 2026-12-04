// Pure helpers for the follow-up questions. No React here, so they can be tested with node --test.

import type { Answers, Question, QuestionId } from "./types";

export type Values = Partial<Record<QuestionId, string>>;

/** The `product` answer that means "none of these": the plan is made without trade figures. */
export const OTHER_PRODUCT = "other";

/** Product choices are a short list worth reading in full: radio buttons. Countries are a dropdown. */
export function asRadio(question: Question): boolean {
  return question.kind === "choice" && question.id === "product";
}

/**
 * A product that matched no trade code is asked about as free text. Services never match one, so
 * the user can skip it and plan without trade figures, instead of being asked again forever.
 */
export function canSkip(question: Question): boolean {
  return question.kind === "text" && question.id === "product_query";
}

function skipped(question: Question, values: Values): boolean {
  return canSkip(question) && values.product === OTHER_PRODUCT;
}

/** What each field starts with: an earlier answer, else the question's default, else empty. */
export function initialValues(questions: Question[], answers: Answers): Values {
  const out: Values = {};
  for (const q of questions) out[q.id] = answers[q.id] ?? q.default ?? "";
  return out;
}

/** Required questions that still have no answer. A skipped product description counts as answered. */
export function missingRequired(questions: Question[], values: Values): Question[] {
  return questions.filter((q) => q.required && !(values[q.id] ?? "").trim() && !skipped(q, values));
}

/** Earlier answers plus the new non-empty ones; a new answer replaces an earlier one. */
export function mergeAnswers(answers: Answers, values: Values): Answers {
  const out: Answers = { ...answers };
  for (const [id, value] of Object.entries(values) as [QuestionId, string | undefined][]) {
    const trimmed = value?.trim();
    if (trimmed) out[id] = trimmed;
  }
  return out;
}

/** What the user can change after a plan. Empty strings mean "keep it as it is". */
export interface Changes {
  direction: "export" | "import";
  product: string;
  home: string;
  market: string;
}

/**
 * The answers for a new plan. A product described again replaces an earlier product choice,
 * since the backend prefers a chosen code over a description.
 */
export function replanAnswers(answers: Answers, changes: Changes): Answers {
  const out: Answers = { ...answers, direction: changes.direction };
  if (changes.home) out.home = changes.home;
  if (changes.market) out.market = changes.market;
  const product = changes.product.trim();
  if (product) {
    delete out.product;
    out.product_query = product;
  }
  return out;
}
