import { type Lang, STRINGS } from "./i18n.ts";
import type { Answers, Countries, Intake, Plan, Reply, Turn } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class PlanError extends Error {}

/** What to tell the user for a failed request. `detail` is FastAPI's error body field. */
export function errorMessage(status: number, detail: unknown, lang: Lang = "en"): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (status === 422) return STRINGS[lang].tooShort;
  return STRINGS[lang].serverError(status);
}

async function call<T>(path: string, body: unknown, lang: Lang, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(
      `${API_BASE}${path}`,
      body === undefined
        ? { signal }
        : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal },
    );
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new PlanError(STRINGS[lang].unreachable(API_BASE));
  }

  if (response.ok) return (await response.json()) as T;
  let detail: unknown;
  try {
    detail = (await response.json())?.detail;
  } catch {
    detail = undefined;
  }
  throw new PlanError(errorMessage(response.status, detail, lang));
}

/** What the backend understood, and what it needs to ask. Fetches no trade data. */
export function requestIntake(query: string, answers: Answers, language: Lang, signal?: AbortSignal): Promise<Intake> {
  return call<Intake>("/intake", { query, answers, language }, language, signal);
}

/** A plan written in `language`. */
export function requestPlan(query: string, answers: Answers, language: Lang, signal?: AbortSignal): Promise<Plan> {
  return call<Plan>("/plan", { query, answers, language }, language, signal);
}

/** Comtrade's country lists, for changing the market. */
export function requestCountries(language: Lang, signal?: AbortSignal): Promise<Countries> {
  return call<Countries>("/countries", undefined, language, signal);
}

/** A follow-up question about `plan`, answered in `language`. `history` is the earlier turns, oldest first. */
export function requestAnswer(
  plan: Plan,
  question: string,
  history: Turn[],
  language: Lang,
  signal?: AbortSignal,
): Promise<Reply> {
  return call<Reply>("/ask", { plan, question, history, language }, language, signal);
}
