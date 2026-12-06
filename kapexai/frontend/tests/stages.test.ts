import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { normalizePlan } from "../lib/plan.ts";
import {
  keyNumbers,
  numbersSource,
  portion,
  profileQuestions,
  stageNames,
  stepOrder,
  withoutFigures,
  withProfile,
} from "../lib/stages.ts";
import type { Fact, Plan, Step } from "../lib/types.ts";

// NOTE: all values below are made-up test data, not real trade figures.

const trade = (id: string, value: number, partner: string, period = "2024", focus = false): Fact => ({
  id,
  label: `Test ${id}`,
  value,
  unit: "USD",
  source_name: "UN Comtrade",
  url: "https://example.com",
  data_period: period,
  retrieved_at: "2026-10-20T10:00:00Z",
  quote: null,
  tags: {
    measure: "trade_value",
    partner,
    reporter: "India",
    flow: "export",
    product: "080450",
    ...(focus ? { focus: "yes" } : {}),
  },
});

const step = (id: string, depends_on: string[] = []): Step => ({
  id,
  title: id,
  kind: "research",
  description: "",
  depends_on,
  first_action: "",
  done_when: "",
  needs: [],
  fact_ids: [],
});

const plan = (facts: Fact[], steps: Step[] = [step("s1")], direction: Plan["direction"] = "export"): Plan =>
  normalizePlan({
    query: "q",
    direction,
    title: "t",
    steps,
    facts: Object.fromEntries(facts.map((f) => [f.id, f])),
  } as unknown as Plan);

// ---------- about you ----------

test("both profile questions are asked, in the words of the path", () => {
  const qs = profileQuestions("export", {});
  assert.deepEqual(
    qs.map((q) => q.id),
    ["experience", "stage"],
  );
  assert.equal(qs[0].text, "Have you exported anything before?");
  assert.equal(profileQuestions("import", {})[0].text, "Have you imported anything before?");
  assert.equal(profileQuestions("local", {})[0].text, "Have you run a business like this before?");
  assert.deepEqual(
    qs[0].options.map((o) => o.value),
    ["new", "experienced"],
  );
  assert.deepEqual(
    qs[1].options.map((o) => o.value),
    ["idea", "selling"],
  );
});

test("answered profile questions are not asked again", () => {
  assert.deepEqual(
    profileQuestions("national", { experience: "new" }).map((q) => q.id),
    ["stage"],
  );
  assert.deepEqual(profileQuestions("national", { experience: "new", stage: "idea" }), []);
});

test("profile questions come in Hindi too", () => {
  assert.match(profileQuestions("export", {}, "hi")[0].text, /[ऀ-ॿ]/);
});

test("a profile answer is added, an unknown one is ignored", () => {
  assert.deepEqual(withProfile({ direction: "local" }, "experience", "new"), { direction: "local", experience: "new" });
  assert.deepEqual(withProfile({}, "stage", "selling"), { stage: "selling" });
  assert.deepEqual(withProfile({}, "stage", "growing"), {});
});

// ---------- stages and steps ----------

test("the last stage is the numbers only when there are numbers", () => {
  assert.equal(stageNames(true).at(-1), "The numbers");
  assert.equal(stageNames(false).at(-1), "What’s next");
  assert.equal(stageNames(false).length, 5);
});

test("steps come after what they depend on", () => {
  const steps = [step("a"), step("c", ["b"]), step("b", ["a"]), step("d")];
  assert.deepEqual(
    stepOrder(plan([], steps)).map((s) => s.id),
    ["a", "d", "b", "c"],
  );
});

test("sentences with figures are left out until the numbers", () => {
  assert.equal(
    withoutFigures("Find out what buyers want. Exports reached {f1}, and the UAE bought {f4}. Then pick a grade!"),
    "Find out what buyers want. Then pick a grade!",
  );
  assert.equal(withoutFigures("Exports reached {f1}."), "");
  assert.equal(withoutFigures("कोड लें। निर्यात {f1} रहा। फिर शुरू करें।"), "कोड लें। फिर शुरू करें।");
  assert.equal(withoutFigures("No figures here, so all of it stays."), "No figures here, so all of it stays.");
});

test("no step of the sample plan is left empty before the numbers", () => {
  const sample = normalizePlan(JSON.parse(readFileSync(new URL("../mocks/sample-plan.json", import.meta.url), "utf8")));
  for (const s of sample.steps) assert.ok(withoutFigures(s.description), s.id);
});

// ---------- the numbers ----------

test("shares read as a picture, not a percentage, where they can", () => {
  assert.equal(portion(0.35), "about 1 in every 3 dollars");
  assert.equal(portion(0.17), "about 1 in every 6 dollars");
  assert.equal(portion(0.6), "more than half");
  assert.equal(portion(0.45), "45%");
  assert.equal(portion(0.02), "2%");
});

const MANGOES = [
  trade("f1", 60_000_000, "all countries"),
  trade("f2", 52_000_000, "all countries", "2023"),
  trade("f4", 21_000_000, "United Arab Emirates", "2024", true),
  trade("f5", 9_500_000, "United Kingdom"),
  trade("f7", 8_100_000, "USA"),
  trade("f8", 3_000_000, "Netherlands"),
];

test("three numbers: your market, the trend, the other markets", () => {
  const numbers = keyNumbers(plan(MANGOES));
  assert.equal(numbers.length, 3);
  const [market, trend, others] = numbers;

  assert.equal(market.kicker, "Your market: United Arab Emirates");
  assert.equal(market.big, "21 million USD");
  assert.equal(
    market.plain,
    "What United Arab Emirates paid for this product from India in 2024. " +
      "That is about 1 in every 3 dollars of what India earns selling it abroad.",
  );
  assert.deepEqual(
    market.facts.map((f) => f.id),
    ["f4", "f1"],
  );

  assert.equal(trend.kicker, "The market is growing");
  assert.equal(trend.big, "52 million → 60 million USD");
  assert.equal(trend.plain, "India’s exports of this product, all countries, 2023 to 2024.");

  assert.equal(others.kicker, "Other big buyers");
  assert.equal(others.big, "United Kingdom and USA");
  assert.match(others.plain, /^United Kingdom \(9\.5 million USD\) and USA \(8\.1 million USD\) buy a lot of it too\./);
});

test("with no market chosen, the biggest buyer leads and is not listed again", () => {
  const facts = MANGOES.map((f) => (f.id === "f4" ? trade("f4", 21_000_000, "United Arab Emirates") : f));
  const [lead, , others] = keyNumbers(plan(facts));
  assert.equal(lead.kicker, "The biggest buyer: United Arab Emirates");
  assert.equal(others.big, "United Kingdom and USA");
});

test("a shrinking or steady market says so", () => {
  const down = [trade("t", 40, "all countries"), trade("p", 50, "all countries", "2023")];
  assert.equal(keyNumbers(plan(down))[0].kicker, "The market is shrinking");
  const flat = [trade("t", 50.5, "all countries"), trade("p", 50, "all countries", "2023")];
  assert.equal(keyNumbers(plan(flat))[0].kicker, "The market is steady");
});

test("with one year only, the whole market is shown", () => {
  const [lead, whole] = keyNumbers(plan([trade("t", 60_000_000, "all countries"), trade("a", 30_000_000, "UAE")]));
  assert.equal(lead.kicker, "The biggest buyer: UAE");
  assert.ok(lead.plain.endsWith("That is 50% of what India earns selling it abroad."));
  assert.equal(whole.kicker, "The whole market");
  assert.equal(whole.big, "60 million USD");
});

test("import plans talk about suppliers", () => {
  const facts = MANGOES.map((f) => ({ ...f, tags: { ...f.tags, flow: "import" } }));
  const [market, trend, others] = keyNumbers(plan(facts, [step("s1")], "import"));
  assert.equal(market.kicker, "Your supplier: United Arab Emirates");
  assert.match(market.plain, /^What India paid United Arab Emirates/);
  assert.match(trend.plain, /imports/);
  assert.equal(others.kicker, "Other big suppliers");
});

test("plans without trade figures have no numbers", () => {
  assert.deepEqual(keyNumbers(plan([], [step("s1")], "local")), []);
  assert.equal(numbersSource(plan([], [step("s1")], "local")), "");
});

test("the source line names the source and the product code", () => {
  assert.equal(
    numbersSource(plan(MANGOES)),
    "Source: UN Comtrade, HS 080450, which can be broader than your product.",
  );
});

test("the sample plan has three numbers and a take", () => {
  const sample = normalizePlan(JSON.parse(readFileSync(new URL("../mocks/sample-plan.json", import.meta.url), "utf8")));
  assert.equal(keyNumbers(sample).length, 3);
  assert.ok(sample.take.length > 0 && !/\d/.test(sample.take));
  assert.ok(sample.take_why.length > 0);
  assert.equal(stepOrder(sample).length, sample.steps.length);
});

test("Hindi numbers use Hindi words", () => {
  const [market] = keyNumbers(plan(MANGOES), "hi");
  assert.match(market.kicker, /[ऀ-ॿ]/);
  assert.match(market.plain, /[ऀ-ॿ]/);
});
