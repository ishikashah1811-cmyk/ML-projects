import assert from "node:assert/strict";
import { test } from "node:test";

import {
  OTHER_PRODUCT,
  asRadio,
  canSkip,
  forLine,
  initialValues,
  mergeAnswers,
  missingRequired,
  replanAnswers,
} from "../lib/intake.ts";
import type { Question, Understood } from "../lib/types.ts";

const q = (id: Question["id"], extra: Partial<Question> = {}): Question => ({
  id,
  kind: "choice",
  text: `Question ${id}`,
  required: false,
  options: [],
  default: null,
  ...extra,
});

test("initialValues prefers an earlier answer, then the default, then empty", () => {
  const questions = [q("product"), q("market", { default: "not_sure" }), q("direction", { default: "local" })];
  assert.deepEqual(initialValues(questions, { direction: "national" }), {
    product: "", market: "not_sure", direction: "national",
  });
});

test("missingRequired lists required questions without an answer", () => {
  const questions = [q("product", { required: true }), q("product_query", { required: true }), q("market")];
  const missing = missingRequired(questions, { product: "100630", product_query: "   " });
  assert.deepEqual(missing.map((x) => x.id), ["product_query"]);
});

test("an unmatched product can be skipped, so a service business is not asked forever", () => {
  const describe = q("product_query", { kind: "text", required: true });
  const market = q("market", { required: true });
  assert.equal(canSkip(describe), true);
  assert.equal(canSkip(q("product", { required: true })), false);
  assert.equal(canSkip(market), false);

  const skipped = { product_query: "", product: OTHER_PRODUCT, market: "" };
  assert.deepEqual(missingRequired([describe, market], skipped).map((x) => x.id), ["market"]);
  assert.deepEqual(missingRequired([describe], { product_query: "", product: "" }).map((x) => x.id), ["product_query"]);
  // Sent as product "other", which the backend already reads as "plan without trade figures".
  assert.deepEqual(mergeAnswers({ product_query: "marketing services" }, { product: OTHER_PRODUCT }), {
    product_query: "marketing services",
    product: OTHER_PRODUCT,
  });
});

test("mergeAnswers keeps earlier answers, replaces with new ones, and ignores blanks", () => {
  const merged = mergeAnswers({ product_query: "rice", market: "ARE" }, { product: " 100630 ", direction: "", market: "GBR" });
  assert.deepEqual(merged, { product_query: "rice", market: "GBR", product: "100630" });
});

test("the path and product choices are radio buttons; countries and text are not", () => {
  assert.equal(asRadio(q("product")), true);
  assert.equal(asRadio(q("direction")), true);
  assert.equal(asRadio(q("market")), false);
  assert.equal(asRadio(q("product_query", { kind: "text" })), false);
});

test("replanAnswers keeps earlier answers and applies the changes", () => {
  const before = { product: "080450", market: "ARE" };
  assert.deepEqual(replanAnswers(before, { direction: "export", product: "", market: "GBR", city: "" }), {
    product: "080450", market: "GBR", direction: "export",
  });
});

test("a product described again replaces the earlier product choice", () => {
  const after = replanAnswers({ product: "080450" }, { direction: "import", product: "  cashew nuts ", market: "not_sure", city: "" });
  assert.deepEqual(after, { direction: "import", product_query: "cashew nuts", market: "not_sure" });
});

test("a local plan takes a city, and no market", () => {
  const after = replanAnswers({ product_query: "papad" }, { direction: "local", product: "", market: "GBR", city: " Pune " });
  assert.deepEqual(after, { product_query: "papad", direction: "local", city: "Pune" });
});

const understood = (extra: Partial<Understood>): Understood => ({
  direction: "local", home: { key: "IND", name: "India" }, home_assumed: false, product: null,
  counterpart: null, product_words: "papad", city: null, ...extra,
});
const line = (u: Understood) => forLine(u).map((p) => (p.strong ? `[${p.text}]` : p.text)).join("");

test("the for-line follows the path", () => {
  assert.equal(line(understood({ city: "Pune" })), "Selling [papad] in [Pune]");
  assert.equal(line(understood({})), "Selling [papad] in [your city or town]");
  assert.equal(line(understood({ direction: "national", product_words: "candles" })), "Selling [candles] across [India]");
  assert.equal(
    line(understood({ direction: "export", product: { key: "080450", name: "Mangoes" }, counterpart: { key: "ARE", name: "United Arab Emirates" } })),
    "Exporting [Mangoes (HS 080450)] from India to [United Arab Emirates]",
  );
  assert.equal(line(understood({ direction: "import", product_words: "cashews" })), "Importing [cashews] into India from [any market]");
});
