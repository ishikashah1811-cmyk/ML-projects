// Pure helpers for the follow-up questions. No React here, so they can be tested with node --test.

import type { Answers, Path, Question, QuestionId, Understood } from "./types";

export type Values = Partial<Record<QuestionId, string>>;

/** The `product` answer that means "none of these": the plan is made without trade figures. */
export const OTHER_PRODUCT = "other";

/** Short lists worth reading in full are radio buttons: the path and the product. Countries are a dropdown. */
export function asRadio(question: Question): boolean {
  return question.kind === "choice" && (question.id === "product" || question.id === "direction");
}

/** Only export and import plans use trade figures, product codes and countries. */
export function isTrade(path: Path): boolean {
  return path === "export" || path === "import";
}

/** The paths in full, for the report and the summary of what we understood. */
export const PATH_NAMES: Record<Path, string> = {
  local: "In your city or town",
  national: "Across India",
  export: "Export (selling abroad)",
  import: "Import (buying from abroad)",
};

/** Short names of the paths, for the change form. Same order as the backend's question. */
export const PATH_LABELS: Record<Path, string> = {
  local: "In my city",
  national: "Across India",
  export: "Export",
  import: "Import",
};

/** What the plan is for, as one line of parts; `strong` parts are what the user can change. */
export function forLine(u: Understood): { text: string; strong?: boolean }[] {
  const what = u.product_words || u.product?.name || "your business";
  if (u.direction === "local") {
    return [{ text: "Selling " }, { text: what, strong: true }, { text: " in " },
      { text: u.city || "your city or town", strong: true }];
  }
  if (u.direction === "national") {
    return [{ text: "Selling " }, { text: what, strong: true }, { text: " across " }, { text: "India", strong: true }];
  }
  const product = u.product ? `${u.product.name} (HS ${u.product.key})` : what;
  const exports = u.direction === "export";
  return [
    { text: exports ? "Exporting " : "Importing " },
    { text: product, strong: true },
    { text: exports ? " from India to " : " into India from " },
    { text: u.counterpart?.name ?? "any market", strong: true },
  ];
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
    if (trimmed) (out as Record<string, string>)[id] = trimmed;
  }
  return out;
}

/** What the user can change after a plan. Empty strings mean "keep it as it is". */
export interface Changes {
  direction: Path;
  product: string;
  market: string;
  city: string;
}

/**
 * The answers for a new plan. A product described again replaces an earlier product choice,
 * since the backend prefers a chosen code over a description.
 */
export function replanAnswers(answers: Answers, changes: Changes): Answers {
  const out: Answers = { ...answers, direction: changes.direction };
  if (isTrade(changes.direction) && changes.market) out.market = changes.market;
  const city = changes.city.trim();
  if (city) out.city = city;
  const product = changes.product.trim();
  if (product) {
    delete out.product;
    out.product_query = product;
  }
  return out;
}
