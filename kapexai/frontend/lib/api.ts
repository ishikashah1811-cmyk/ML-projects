import type { Answers, Countries, Intake, Plan, Reply, Turn } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class PlanError extends Error {}

/** What to tell the user for a failed request. `detail` is FastAPI's error body field. */
export function errorMessage(status: number, detail: unknown): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (status === 422) return "Please describe your idea in a few more words.";
  return `Something went wrong on the server (error ${status}). Please try again.`;
}

async function call<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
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
    throw new PlanError(`Could not reach the KapexAI server at ${API_BASE}. Is the backend running?`);
  }

  if (response.ok) return (await response.json()) as T;
  let detail: unknown;
  try {
    detail = (await response.json())?.detail;
  } catch {
    detail = undefined;
  }
  throw new PlanError(errorMessage(response.status, detail));
}

/** What the backend understood, and what it needs to ask. Fetches no trade data. */
export function requestIntake(query: string, answers: Answers, signal?: AbortSignal): Promise<Intake> {
  return call<Intake>("/intake", { query, answers }, signal);
}

export function requestPlan(query: string, answers: Answers, signal?: AbortSignal): Promise<Plan> {
  return call<Plan>("/plan", { query, answers }, signal);
}

/** Comtrade's country lists, for changing the home country or market. */
export function requestCountries(signal?: AbortSignal): Promise<Countries> {
  return call<Countries>("/countries", undefined, signal);
}

/** A follow-up question about `plan`. `history` is the earlier questions and answers, oldest first. */
export function requestAnswer(plan: Plan, question: string, history: Turn[], signal?: AbortSignal): Promise<Reply> {
  return call<Reply>("/ask", { plan, question, history }, signal);
}
