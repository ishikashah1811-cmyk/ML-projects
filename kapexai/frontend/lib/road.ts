// The road: every step of a plan drawn as stops on a winding road, with where the user is.
// This file only works out positions and states; components/Road.tsx draws them.

/** done: ticked off. now: you are here. seen: read already in the conversation. ahead: still to come. */
export type NodeState = "done" | "now" | "seen" | "ahead";

/** One stop on the road: its centre, and whether it sits high (label above) or low (label below). */
export interface RoadPoint {
  x: number;
  y: number;
  up: boolean;
}

/** The drawing's fixed sizes, in CSS pixels. */
export const ROAD = {
  /** Height of the whole drawing: labels above, the road, labels below. */
  height: 236,
  /** Where the high and the low stops sit. */
  high: 92,
  low: 148,
  /** Room at each end for the first and last labels. */
  pad: 64,
  /** The gap between a stop and its label. */
  gap: 26,
  /** The widest a label gets. */
  maxLabel: 200,
  /** Closer than this and the labels no longer fit side by side: the road is drawn top to bottom. */
  minSpacing: 72,
};

/** Space between two stops, or Infinity for a single stop. */
export function spacing(count: number, width: number): number {
  return count > 1 ? (width - 2 * ROAD.pad) / (count - 1) : Infinity;
}

/** Whether the road fits across this width; if not, it is drawn top to bottom. */
export function fitsAcross(count: number, width: number): boolean {
  return width >= 480 && spacing(count, width) >= ROAD.minSpacing;
}

/** Where each stop sits, left to right, alternating high and low. The first stop sits low. */
export function roadPoints(count: number, width: number): RoadPoint[] {
  if (count <= 0) return [];
  if (count === 1) return [{ x: width / 2, y: ROAD.low, up: false }];
  const step = spacing(count, width);
  return Array.from({ length: count }, (_, i) => {
    const up = i % 2 === 1;
    return { x: round(ROAD.pad + i * step), y: up ? ROAD.high : ROAD.low, up };
  });
}

/** An S-curve from one stop to the next, as an SVG path. */
export function segment(from: RoadPoint, to: RoadPoint): string {
  const mid = round((to.x - from.x) / 2);
  return `M${from.x} ${from.y} C${round(from.x + mid)} ${from.y} ${round(to.x - mid)} ${to.y} ${to.x} ${to.y}`;
}

/**
 * How wide a label may be. Neighbours put their labels on the other side of the road, so a label
 * can take nearly two gaps' width.
 */
export function labelWidth(count: number, width: number): number {
  const room = count > 1 ? 2 * spacing(count, width) - 16 : width;
  return Math.max(60, Math.min(ROAD.maxLabel, Math.floor(room)));
}

/** A label's left edge: centred on its stop, but kept inside the drawing. */
export function labelLeft(x: number, label: number, width: number): number {
  return Math.max(0, Math.min(width - label, round(x - label / 2)));
}

/**
 * The state of each stop. `current` is where the user is (-1 for nowhere, when every step is done).
 * In the conversation, the steps before the current one have been read (`seen`).
 */
export function nodeStates(done: readonly boolean[], current: number, readBefore: boolean): NodeState[] {
  return done.map((isDone, i) =>
    i === current ? "now" : isDone ? "done" : readBefore && i < current ? "seen" : "ahead",
  );
}

/** Whether the stretch of road leading to stop `i` has been walked: drawn solid rather than dotted. */
export function walked(states: readonly NodeState[], i: number): boolean {
  const reached = states.indexOf("now");
  if (reached >= 0) return i <= reached;
  // Nobody is anywhere: every step is done, or none is.
  return states.length > 0 && states.every((s) => s === "done");
}

function round(n: number): number {
  return Math.round(n * 10) / 10;
}
