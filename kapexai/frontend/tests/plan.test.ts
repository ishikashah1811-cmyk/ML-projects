import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { errorMessage } from "../lib/api.ts";
import { day, displayFact, exactFact, shortNumber, sourceNumbers, splitFacts, stages } from "../lib/plan.ts";
import type { Fact, Plan, Step } from "../lib/types.ts";

// NOTE: all values below are made-up test data, not real trade figures.

const fact = (id: string, value: number, unit = "USD", period = "2024"): Fact => ({
  id,
  label: `Test fact ${id}`,
  value,
  unit,
  source_name: "Test",
  url: "https://example.com",
  data_period: period,
  retrieved_at: "2026-10-20T10:00:00Z",
  quote: null,
});

const step = (id: string, depends_on: string[] = []): Step => ({
  id,
  title: `Step ${id}`,
  kind: "research",
  description: "Do it.",
  depends_on,
  fact_ids: [],
});

const FACTS = { f1: fact("f1", 1234.5), f2: fact("f2", 20) };

test("splitFacts keeps text and facts in order", () => {
  assert.deepEqual(splitFacts("Exports were {f1}, then {f2}.", FACTS), [
    { kind: "text", text: "Exports were " },
    { kind: "fact", id: "f1", fact: FACTS.f1 },
    { kind: "text", text: ", then " },
    { kind: "fact", id: "f2", fact: FACTS.f2 },
    { kind: "text", text: "." },
  ]);
});

test("splitFacts handles text without placeholders and placeholders at the edges", () => {
  assert.deepEqual(splitFacts("No data here.", FACTS), [{ kind: "text", text: "No data here." }]);
  assert.deepEqual(splitFacts("{f1}", FACTS), [{ kind: "fact", id: "f1", fact: FACTS.f1 }]);
  assert.deepEqual(splitFacts("", FACTS), []);
});

test("splitFacts marks unknown ids instead of dropping them", () => {
  const [, missing] = splitFacts("Duty is {f9}.", FACTS);
  assert.deepEqual(missing, { kind: "fact", id: "f9", fact: undefined });
});

test("displayFact matches the backend's Fact.display()", () => {
  // Same cases as backend/tests/test_schemas.py::test_display_formatting
  const cases: [number, string][] = [
    [1234.5, "1,234.5 USD million (2024)"],
    [100, "100 USD million (2024)"],
    [0.05, "0.05 USD million (2024)"],
    [0, "0 USD million (2024)"],
  ];
  for (const [value, expected] of cases) {
    assert.equal(displayFact(fact("f1", value, "USD million")), expected);
  }
  assert.equal(displayFact(fact("f1", -3.2, "%")), "-3.2 % (2024)");
  assert.equal(displayFact(fact("f1", 27006969.36, "USD")), "27 million USD (2024)");
  assert.equal(exactFact(fact("f1", 27006969.36, "USD")), "27,006,969.36 USD (2024)");
});

test("shortNumber matches the backend's short_number()", () => {
  // Same cases as backend/tests/test_schemas.py::test_short_number
  const cases: [number, string][] = [
    [27006969.36, "27 million"],
    [159477262.93, "159.5 million"],
    [1.2e9, "1.2 billion"],
    [2450000, "2.5 million"],
    [-27006969.36, "-27 million"],
    [999999, "999,999"],
    [999950000, "1 billion"],
    [1e12, "1 trillion"],
    [3.5e15, "3,500,000,000,000,000"],
    [2.675, "2.68"],
  ];
  for (const [value, expected] of cases) assert.equal(shortNumber(value), expected);
});

test("sourceNumbers follows the order of plan.facts", () => {
  const plan = { facts: { f2: FACTS.f2, f1: FACTS.f1 } } as unknown as Plan;
  assert.deepEqual([...sourceNumbers(plan)], [["f2", 1], ["f1", 2]]);
});

test("stages groups steps that can run side by side", () => {
  const steps = [step("s1"), step("s2", ["s1"]), step("s3", ["s2"]), step("s4", ["s1"]),
                 step("s5", ["s3", "s4"])];
  assert.deepEqual(stages(steps).map((g) => g.map((s) => s.id)), [["s1"], ["s2", "s4"], ["s3"], ["s5"]]);
});

test("stages handles steps listed before what they depend on", () => {
  assert.deepEqual(stages([step("a", ["b"]), step("b")]).map((g) => g.map((s) => s.id)), [["b"], ["a"]]);
});

test("stages ignores unknown and circular dependencies instead of hanging", () => {
  const groups = stages([step("a", ["ghost"]), step("b", ["c"]), step("c", ["b"])]);
  assert.deepEqual(groups.flat().map((s) => s.id).sort(), ["a", "b", "c"]);
});

test("the sample plan renders into stages using only facts it has", () => {
  const plan = JSON.parse(readFileSync(new URL("../mocks/sample-plan.json", import.meta.url), "utf8")) as Plan;
  assert.equal(stages(plan.steps).flat().length, plan.steps.length);
  const texts = [
    ...plan.steps.map((s) => s.description),
    ...plan.frameworks.flatMap((f) => f.groups.flatMap((g) => g.claims.map((c) => c.text))),
  ];
  for (const text of texts) {
    for (const seg of splitFacts(text, plan.facts)) {
      if (seg.kind === "fact") assert.ok(seg.fact, `unknown fact ${seg.id}`);
    }
  }
});

test("day gives the UTC date", () => {
  assert.equal(day("2026-10-20T23:30:00Z"), "2026-10-20");
  assert.equal(day("not a date"), "not a date");
});

test("errorMessage", () => {
  assert.match(errorMessage(422, [{ msg: "too short" }]), /few more words/);
  assert.equal(errorMessage(422, "unknown country 'ATL'"), "unknown country 'ATL'");
  assert.equal(errorMessage(400, "We plan businesses."), "We plan businesses.");
  assert.equal(errorMessage(503, "The plan generator is unavailable right now."),
               "The plan generator is unavailable right now.");
  assert.match(errorMessage(500, undefined), /error 500/);
});
