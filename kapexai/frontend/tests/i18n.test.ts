import assert from "node:assert/strict";
import { test } from "node:test";

import { errorMessage } from "../lib/api.ts";
import { STRINGS } from "../lib/i18n.ts";
import { forLine } from "../lib/intake.ts";
import { askExample, displayFact, exactFact, longDate, percent, shortNumber, suggestedQuestions } from "../lib/plan.ts";
import type { Fact, Plan, Understood } from "../lib/types.ts";

const DEVANAGARI = /[ऀ-ॿ]/;

/** Every string in a tree of strings, arrays, records and functions (called with sample arguments). */
function leaves(value: unknown, path = ""): [string, string][] {
  if (typeof value === "string") return [[path, value]];
  if (typeof value === "function") return [[path, String(value("x", true, "x", "x"))]];
  if (Array.isArray(value)) return value.flatMap((v, i) => leaves(v, `${path}[${i}]`));
  if (value && typeof value === "object") return Object.entries(value).flatMap(([k, v]) => leaves(v, `${path}.${k}`));
  return [];
}

test("every English string has a Hindi one, in Devanagari", () => {
  const en = leaves(STRINGS.en);
  const hi = new Map(leaves(STRINGS.hi));
  assert.equal(hi.size, en.length);
  // Words that are the same in both, or names: nothing else may be left in English.
  const same = new Set([".country"]); // country names stay as Comtrade writes them, India aside
  for (const [path] of en) {
    assert.ok(hi.has(path), `missing in Hindi: ${path}`);
    if (!same.has(path)) assert.match(hi.get(path)!, DEVANAGARI, `not translated: ${path}`);
  }
});

test("numbers and dates in Hindi use the Indian system", () => {
  assert.equal(shortNumber(27006969, "hi"), "2.7 करोड़");
  assert.equal(shortNumber(950000, "hi"), "9,50,000");
  assert.equal(shortNumber(27006969), "27 million");
  const fact = {
    id: "f1", label: "Exports", value: 27006969.36, unit: "USD", source_name: "Test", url: "https://example.com",
    data_period: "2025", retrieved_at: "2026-12-05T10:00:00Z", quote: null, tags: {},
  } satisfies Fact;
  assert.equal(displayFact(fact, "hi"), "2.7 करोड़ USD (2025)");
  assert.equal(exactFact(fact, "hi"), "2,70,06,969.36 USD (2025)");
  assert.equal(percent(0.333, "hi"), "33.3%");
  assert.equal(longDate(new Date(2026, 11, 4, 12), "hi"), "4 दिसंबर 2026");
});

const understood = (extra: Partial<Understood>): Understood => ({
  direction: "local", home: { key: "IND", name: "India" }, home_assumed: false, product: null,
  counterpart: null, product_words: "पापड़", city: "इंदौर", ...extra,
});
const line = (u: Understood) => forLine(u, "hi").map((p) => (p.strong ? `[${p.text}]` : p.text)).join("");

test("the for-line follows Hindi word order", () => {
  assert.equal(line(understood({})), "[इंदौर] में [पापड़] बेचना");
  assert.equal(line(understood({ city: null })), "[अपने शहर] में [पापड़] बेचना");
  assert.equal(line(understood({ direction: "national" })), "पूरे [भारत] में [पापड़] बेचना");
  assert.equal(
    line(understood({ direction: "export", product: { key: "080450", name: "Mangoes" }, counterpart: { key: "ARE", name: "United Arab Emirates" } })),
    "भारत से [United Arab Emirates] को [Mangoes (HS 080450)] का निर्यात",
  );
  assert.equal(line(understood({ direction: "import", product_words: "काजू" })), "[किसी भी देश] से भारत में [काजू] का आयात");
});

test("suggested questions, the example question and errors are in Hindi", () => {
  const plan = { direction: "local", facts: {} } as unknown as Plan;
  assert.ok(suggestedQuestions(plan, "hi").every((q) => DEVANAGARI.test(q)));
  assert.match(askExample(plan, "hi"), /घर से बेच/);
  assert.match(errorMessage(422, undefined, "hi"), DEVANAGARI);
  assert.match(errorMessage(500, undefined, "hi"), /एरर 500/);
  assert.equal(errorMessage(400, "सर्वर का संदेश", "hi"), "सर्वर का संदेश");
});
