import type { Plan } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class PlanError extends Error {}

/** What to tell the user for a failed POST /plan. `detail` is FastAPI's error body field. */
export function errorMessage(status: number, detail: unknown): string {
  if (status === 422) return "Please describe your idea in a few more words.";
  if (typeof detail === "string" && detail.trim()) return detail;
  return `Something went wrong on the server (error ${status}). Please try again.`;
}

export async function requestPlan(query: string, signal?: AbortSignal): Promise<Plan> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/plan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new PlanError(`Could not reach the KapexAI server at ${API_BASE}. Is the backend running?`);
  }

  if (response.ok) return (await response.json()) as Plan;
  let detail: unknown;
  try {
    detail = (await response.json())?.detail;
  } catch {
    detail = undefined;
  }
  throw new PlanError(errorMessage(response.status, detail));
}
