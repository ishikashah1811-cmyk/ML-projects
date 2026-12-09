// My roads: the plans a user has made, kept in their own browser (localStorage) so they can come
// back to them. Nothing here is sent to the server. Ticked steps are kept per plan, under doneKey().

import { normalizePlan, planKey } from "./plan.ts";
import type { Answers, Plan, Understood } from "./types";

export const ROADS_KEY = "kapexai:roads";
/** The most roads kept; the oldest goes first. */
export const MAX_ROADS = 12;

/** The part of window.localStorage used here, so tests can pass a stand-in. */
export interface Store {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** What a plan was made from, so it can be asked about or made again. */
export interface RoadContext {
  query: string;
  answers: Answers;
  understood: Understood | null;
}

export interface SavedRoad {
  key: string;
  savedAt: string;
  plan: Plan;
  context: RoadContext;
}

/** Where a plan's ticked steps are kept. */
export function doneKey(key: string): string {
  return `kapexai:done:${key}`;
}

/** A road to save, for a plan just made. */
export function newRoad(plan: Plan, context: RoadContext, now: Date = new Date()): SavedRoad {
  return { key: planKey(plan), savedAt: now.toISOString(), plan, context };
}

/** The saved roads, newest first. Anything unreadable is left out rather than breaking the page. */
export function readRoads(store: Store): SavedRoad[] {
  let raw: unknown;
  try {
    raw = JSON.parse(store.getItem(ROADS_KEY) ?? "[]");
  } catch {
    return [];
  }
  if (!Array.isArray(raw)) return [];
  const roads: SavedRoad[] = [];
  for (const item of raw) {
    if (!isRoad(item)) continue;
    try {
      roads.push({ ...item, plan: normalizePlan(item.plan) });
    } catch {
      // A plan saved by an older version that no longer reads: skip it.
    }
  }
  return roads;
}

/** The list with `road` first, any older copy of the same plan dropped, and at most `max` kept. */
export function withRoad(roads: readonly SavedRoad[], road: SavedRoad, max: number = MAX_ROADS): SavedRoad[] {
  return [road, ...roads.filter((r) => r.key !== road.key)].slice(0, max);
}

/**
 * Save a road. If the browser is out of room, the oldest roads are dropped until it fits.
 * Returns false if it could not be saved at all (storage blocked, or the plan alone is too big).
 */
export function saveRoad(store: Store, road: SavedRoad): boolean {
  let roads = withRoad(readRoads(store), road);
  while (roads.length > 0) {
    try {
      store.setItem(ROADS_KEY, JSON.stringify(roads));
      return true;
    } catch {
      if (roads.length === 1) return false;
      roads = roads.slice(0, -1);
    }
  }
  return false;
}

/** Remove a road and its ticks. Returns the roads left. */
export function removeRoad(store: Store, key: string): SavedRoad[] {
  const roads = readRoads(store).filter((r) => r.key !== key);
  try {
    store.setItem(ROADS_KEY, JSON.stringify(roads));
    store.removeItem(doneKey(key));
  } catch {
    // Storage blocked: nothing was saved in the first place.
  }
  return roads;
}

/** How many of a road's steps are ticked. */
export function doneCount(store: Store, road: SavedRoad): number {
  let saved: unknown;
  try {
    saved = JSON.parse(store.getItem(doneKey(road.key)) ?? "[]");
  } catch {
    return 0;
  }
  if (!Array.isArray(saved)) return 0;
  const ids = new Set(saved);
  return road.plan.steps.filter((s) => ids.has(s.id)).length;
}

/** The browser's storage, or null where it is blocked (some private modes). */
export function browserStore(): Store | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function isRoad(item: unknown): item is SavedRoad {
  if (!item || typeof item !== "object") return false;
  const r = item as Partial<SavedRoad>;
  return (
    typeof r.key === "string" &&
    typeof r.savedAt === "string" &&
    !!r.plan &&
    typeof r.plan === "object" &&
    typeof r.plan.title === "string" &&
    Array.isArray(r.plan.steps) &&
    !!r.context &&
    typeof r.context.query === "string"
  );
}
