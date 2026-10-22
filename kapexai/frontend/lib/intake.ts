// Pure helpers for the follow-up questions. No React here, so they can be tested with node --test.

import type { Answers, Question, QuestionId } from "./types";

export type Values = Partial<Record<QuestionId, string>>;

/** Product choices are a short list worth reading in full: radio buttons. Countries are a dropdown. */
export function asRadio(question: Question): boolean {
  return question.kind === "choice" && question.id === "product";
}

/** What each field starts with: an earlier answer, else the question's default, else empty. */
export function initialValues(questions: Question[], answers: Answers): Values {
  const out: Values = {};
  for (const q of questions) out[q.id] = answers[q.id] ?? q.default ?? "";
  return out;
}

/** Required questions that still have no answer. */
export function missingRequired(questions: Question[], values: Values): Question[] {
  return questions.filter((q) => q.required && !(values[q.id] ?? "").trim());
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
