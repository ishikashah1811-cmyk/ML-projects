import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { normalizePlan } from "../lib/plan.ts";
import {
  fitsAcross,
  labelLeft,
  labelWidth,
  nodeStates,
  ROAD,
  roadPoints,
  segment,
  walked,
} from "../lib/road.ts";
import {
  doneCount,
  doneKey,
  MAX_ROADS,
  newRoad,
  readRoads,
  removeRoad,
  ROADS_KEY,
  type SavedRoad,
  saveRoad,
  type Store,
  withRoad,
} from "../lib/roads.ts";
import type { Plan } from "../lib/types.ts";

// ---------- the road drawing ----------

test("stops alternate low and high, from one padded edge to the other", () => {
  const points = roadPoints(5, 1000);
  assert.deepEqual(
    points.map((p) => p.x),
    [64, 282, 500, 718, 936],
  );
  assert.deepEqual(
    points.map((p) => p.up),
    [false, true, false, true, false],
  );
  assert.equal(points[0].y, ROAD.low);
  assert.equal(points[1].y, ROAD.high);
});

test("one stop sits in the middle; no steps, no stops", () => {
  assert.deepEqual(roadPoints(1, 600), [{ x: 300, y: ROAD.low, up: false }]);
  assert.deepEqual(roadPoints(0, 600), []);
});

test("each stretch of road is an S-curve between two stops", () => {
  const [a, b] = roadPoints(2, 600);
  assert.equal(segment(a, b), "M64 148 C300 148 300 92 536 92");
});

test("a long road on a narrow screen is drawn top to bottom", () => {
  assert.equal(fitsAcross(7, 666), true);
  assert.equal(fitsAcross(12, 666), false);
  assert.equal(fitsAcross(3, 390), false);
});

test("labels take up to two gaps, never more than the most, and stay inside the drawing", () => {
  assert.equal(labelWidth(5, 1000), ROAD.maxLabel);
  assert.equal(labelWidth(7, 666), 163);
  assert.equal(labelLeft(64, 160, 666), 0);
  assert.equal(labelLeft(602, 160, 666), 506);
  assert.equal(labelLeft(300, 160, 666), 220);
});

test("in the report: ticked steps are done, the next one is where you are", () => {
  assert.deepEqual(nodeStates([true, true, false, false], 2, false), ["done", "done", "now", "ahead"]);
});

test("in the conversation: steps before this one have been read", () => {
  assert.deepEqual(nodeStates([false, true, false, false], 2, true), ["seen", "done", "now", "ahead"]);
});

test("the road is solid up to where you are, dotted after", () => {
  const states = nodeStates([true, false, false], 1, false);
  assert.deepEqual(
    [0, 1, 2].map((i) => walked(states, i)),
    [true, true, false],
  );
  const finished = nodeStates([true, true, true], -1, false);
  assert.ok(walked(finished, 2));
});

// ---------- my roads ----------

/** A stand-in for localStorage, which can be made to run out of room. */
class FakeStore implements Store {
  items = new Map<string, string>();
  limit = Infinity;
  getItem(key: string) {
    return this.items.get(key) ?? null;
  }
  setItem(key: string, value: string) {
    if (value.length > this.limit) throw new Error("QuotaExceededError");
    this.items.set(key, value);
  }
  removeItem(key: string) {
    this.items.delete(key);
  }
}

const sample = normalizePlan(JSON.parse(readFileSync(new URL("../mocks/sample-plan.json", import.meta.url), "utf8")));
const context = { query: "q", answers: {}, understood: null };
const planNamed = (title: string): Plan => ({ ...sample, title });
const road = (title: string, at = "2026-12-01T10:00:00Z"): SavedRoad => newRoad(planNamed(title), context, new Date(at));

test("a new road goes first, a plan made again replaces its older copy, and the list is capped", () => {
  const a = road("A");
  const b = road("B");
  assert.deepEqual(
    withRoad([a], b).map((r) => r.plan.title),
    ["B", "A"],
  );
  assert.deepEqual(
    withRoad([b, a], road("A", "2026-12-02T10:00:00Z")).map((r) => r.plan.title),
    ["A", "B"],
  );
  const many = Array.from({ length: MAX_ROADS + 3 }, (_, i) => road(`P${i}`));
  assert.equal(many.reduce<SavedRoad[]>((list, r) => withRoad(list, r), []).length, MAX_ROADS);
});

test("roads are saved and read back, newest first", () => {
  const store = new FakeStore();
  assert.ok(saveRoad(store, road("A")));
  assert.ok(saveRoad(store, road("B")));
  assert.deepEqual(
    readRoads(store).map((r) => r.plan.title),
    ["B", "A"],
  );
});

test("out of room, the oldest roads are dropped until the new one fits", () => {
  const store = new FakeStore();
  saveRoad(store, road("A"));
  saveRoad(store, road("B"));
  // Room for two roads, not three.
  store.limit = (store.getItem(ROADS_KEY) ?? "").length;
  assert.ok(saveRoad(store, road("C")));
  assert.deepEqual(
    readRoads(store).map((r) => r.plan.title),
    ["C", "B"],
  );
  store.limit = 10;
  assert.equal(saveRoad(store, road("D")), false);
});

test("unreadable saved roads are skipped, not fatal", () => {
  const store = new FakeStore();
  store.setItem(ROADS_KEY, "not json");
  assert.deepEqual(readRoads(store), []);
  store.setItem(ROADS_KEY, JSON.stringify([{ key: "x" }, road("A"), 42]));
  assert.deepEqual(
    readRoads(store).map((r) => r.plan.title),
    ["A"],
  );
});

test("removing a road removes its ticks too; ticks are counted per road", () => {
  const store = new FakeStore();
  const a = road("A");
  saveRoad(store, a);
  store.setItem(doneKey(a.key), JSON.stringify([sample.steps[0].id, "gone"]));
  assert.equal(doneCount(store, a), 1);
  assert.deepEqual(removeRoad(store, a.key), []);
  assert.equal(store.getItem(doneKey(a.key)), null);
});
