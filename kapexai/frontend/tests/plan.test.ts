import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { errorMessage } from "../lib/api.ts";
import {
  ALL_PARTNERS,
  day,
  displayFact,
  exactFact,
  factScope,
  longDate,
  market,
  normalizePlan,
  percent,
  planKey,
  readySteps,
  scopeNotes,
  shortNumber,
  sourceNumbers,
  splitFacts,
  stages,
  suggestedQuestions,
  VERDICT_LABELS,
} from "../lib/plan.ts";
import type { Fact, Plan, Step } from "../lib/types.ts";

// NOTE: all values below are made-up test data, not real trade figures.

const fact = (id: string, value: number, unit = "USD", period = "2024", tags: Record<string, string> = {}): Fact => ({
  id,
  label: `Test fact ${id}`,
  value,
  unit,
  source_name: "Test",
  url: "https://example.com",
  data_period: period,
  retrieved_at: "2026-10-20T10:00:00Z",
  quote: null,
  tags,
});

const step = (id: string, depends_on: string[] = []): Step => ({
  id,
  title: `Step ${id}`,
  kind: "research",
  description: "Do it.",
  depends_on,
  first_action: "",
  done_when: "",
  needs: [],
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

const RICE = { product: "100630", product_name: "Rice; semi-milled or wholly milled, whether or not polished or glazed" };

test("factScope gives the product group a figure counts, in the tariff's words", () => {
  assert.deepEqual(factScope(fact("r", 5, "USD", "2024", RICE)), {
    code: "100630",
    short: "rice: semi-milled or wholly milled, whether or not polished or glazed",
    full: "rice: semi-milled or wholly milled, whether or not polished or glazed",
  });
  assert.equal(factScope(fact("x", 5)), null); // not a trade figure
});

test("factScope shortens a long name at a word, keeping the full one", () => {
  const name =
    "Crustaceans; frozen, shrimps and prawns, excluding cold-water varieties, in shell or not; smoked, cooked or not";
  const scope = factScope(fact("s", 5, "USD", "2024", { product: "030617", product_name: name }))!;
  assert.equal(scope.short, "crustaceans: frozen, shrimps and prawns, excluding cold-water…");
  assert.ok(scope.short.length <= 71);
  assert.equal(
    scope.full,
    "crustaceans: frozen, shrimps and prawns, excluding cold-water varieties, in shell or not, smoked, cooked or not",
  );
});

test("factScope reads plans made before the product_name tag from the label", () => {
  const old = {
    ...fact("o", 5, "USD", "2024", { product: "830629" }),
    label: "Value of India's exports of statuettes and other ornaments; of base metal (HS 830629) to all countries",
  };
  assert.equal(factScope(old)?.full, "statuettes and other ornaments: of base metal");
});

test("scopeNotes notes each product group once per text", () => {
  const facts = {
    a: fact("a", 1, "USD", "2024", RICE),
    b: fact("b", 2, "USD", "2024", RICE),
    c: fact("c", 3, "USD", "2024", { product: "090230", product_name: "Tea, black" }),
  };
  const notes = scopeNotes(splitFacts("{a} then {b}, and tea {c}; {zz}.", facts));
  assert.deepEqual(
    notes.map((n) => n?.code ?? null),
    ["100630", null, null, null, "090230", null, null, null],
  );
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
    ...(plan.assessment ? [plan.assessment.headline, ...plan.assessment.reasons, ...plan.assessment.risks] : []),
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

// ---------- market chart ----------

const traded = (id: string, value: number, partner: string, period = "2025", extra: Record<string, string> = {}) =>
  fact(id, value, "USD", period, {
    measure: "trade_value", partner, reporter: "India", flow: "export", product: "080450", ...extra,
  });

const planWith = (facts: Fact[]) =>
  ({ facts: Object.fromEntries(facts.map((f) => [f.id, f])) }) as unknown as Plan;

test("market charts the latest year's partners, biggest first, with the focus marked", () => {
  const m = market(planWith([
    traded("f1", 200, ALL_PARTNERS),
    traded("f2", 160, ALL_PARTNERS, "2024"),
    fact("f3", 90, "kg", "2025", { measure: "net_weight", partner: ALL_PARTNERS }),
    traded("f4", 30, "USA"),
    traded("f5", 50, "United Arab Emirates", "2025", { focus: "yes" }),
    traded("f6", 99, "Japan", "2024"), // older year: not a bar
  ]))!;
  assert.equal(m.period, "2025");
  assert.deepEqual(m.bars.map((b) => [b.partner, b.focus]), [["United Arab Emirates", true], ["USA", false]]);
  assert.deepEqual([m.total?.id, m.previous?.id, m.weight?.id], ["f1", "f2", "f3"]);
  assert.equal(m.change, 0.25);
  assert.equal(m.share, 0.25);
  assert.deepEqual([m.reporter, m.flow, m.product], ["India", "export", "080450"]);
});

test("market is null without trade figures, and skips what it cannot compute", () => {
  assert.equal(market(planWith([fact("f1", 5)])), null);
  const m = market(planWith([traded("f1", 30, "USA")]))!;
  assert.equal(m.total, undefined);
  assert.equal(m.change, undefined);
  assert.equal(m.share, undefined);
});

test("the sample plan has a chart", () => {
  const plan = JSON.parse(readFileSync(new URL("../mocks/sample-plan.json", import.meta.url), "utf8")) as Plan;
  const m = market(plan)!;
  assert.equal(m.bars[0].partner, "United Arab Emirates");
  assert.ok(m.bars[0].focus && m.change !== undefined && m.share !== undefined);
});

test("percent", () => {
  assert.equal(percent(0.0333), "3.3%");
  assert.equal(percent(-0.25), "-25%");
});

// ---------- checklist ----------

test("readySteps are the ones whose prerequisites are done", () => {
  const steps = [step("a"), step("b", ["a"]), step("c", ["a", "b"]), step("d")];
  assert.deepEqual([...readySteps(steps, new Set())], ["a", "d"]);
  assert.deepEqual([...readySteps(steps, new Set(["a"]))], ["b", "d"]);
  assert.deepEqual([...readySteps(steps, new Set(["a", "b", "c", "d"]))], []);
});

test("planKey is stable and differs between plans", () => {
  const a = { query: "q", title: "t", steps: [step("s1")] } as unknown as Plan;
  const b = { query: "q", title: "t", steps: [step("s2")] } as unknown as Plan;
  assert.equal(planKey(a), planKey({ ...a }));
  assert.notEqual(planKey(a), planKey(b));
});

test("suggested questions name the target market when there is one", () => {
  const plan = JSON.parse(readFileSync(new URL("../mocks/sample-plan.json", import.meta.url), "utf8")) as Plan;
  assert.ok(suggestedQuestions(plan).includes("How does United Arab Emirates compare with the other markets?"));
  assert.equal(suggestedQuestions(planWith([fact("f1", 5)])).length, 3);
});

test("normalizePlan fills what an older backend leaves out", () => {
  const old = {
    query: "q", title: "t", frameworks: [], insufficient_data: [], disclaimers: [],
    steps: [{ id: "s1", title: "Do it", kind: "research", description: "d", depends_on: [], fact_ids: [] }],
    facts: { f1: { ...fact("f1", 5), tags: undefined } },
  } as unknown as Plan;
  const plan = normalizePlan(old);
  assert.equal(plan.summary, "");
  assert.deepEqual([plan.steps[0].first_action, plan.steps[0].done_when, plan.steps[0].needs], ["", "", []]);
  assert.deepEqual(plan.facts.f1.tags, {});
  assert.equal(market(plan), null);
  assert.equal(plan.assessment, null);
});

test("normalizePlan fills the lists of an assessment that leaves them out", () => {
  const partial = { query: "q", title: "t", steps: [], facts: {}, assessment: { verdict: "hard" } } as unknown as Plan;
  assert.deepEqual(normalizePlan(partial).assessment, {
    verdict: "hard", headline: "", reasons: [], risks: [], fact_ids: [],
  });
});

test("the sample plan opens with an assessment that cites its figures", () => {
  const plan = JSON.parse(readFileSync(new URL("../mocks/sample-plan.json", import.meta.url), "utf8")) as Plan;
  const a = plan.assessment;
  assert.ok(a);
  assert.equal(VERDICT_LABELS[a.verdict], "Promising, with conditions");
  assert.ok(a.fact_ids.length > 0 && a.risks.length > 0);
});

test("verdicts match the backend's labels, and dates read as a report date", () => {
  assert.deepEqual(VERDICT_LABELS, {
    promising: "Promising",
    promising_if: "Promising, with conditions",
    hard: "Hard",
    unclear: "Not enough data to judge",
  });
  assert.equal(longDate(new Date(2026, 11, 4, 12)), "4 December 2026");
});
