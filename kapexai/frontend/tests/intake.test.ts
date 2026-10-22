import assert from "node:assert/strict";
import { test } from "node:test";

import { asRadio, initialValues, mergeAnswers, missingRequired, replanAnswers } from "../lib/intake.ts";
import type { Question } from "../lib/types.ts";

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
  const questions = [q("product"), q("market", { default: "not_sure" }), q("home", { default: "IND" })];
  assert.deepEqual(initialValues(questions, { home: "PAK" }), { product: "", market: "not_sure", home: "PAK" });
});

test("missingRequired lists required questions without an answer", () => {
  const questions = [q("product", { required: true }), q("product_query", { required: true }), q("market")];
  const missing = missingRequired(questions, { product: "100630", product_query: "   " });
  assert.deepEqual(missing.map((x) => x.id), ["product_query"]);
});

test("mergeAnswers keeps earlier answers, replaces with new ones, and ignores blanks", () => {
  const merged = mergeAnswers({ product_query: "rice", home: "IND" }, { product: " 100630 ", home: "", market: "GBR" });
  assert.deepEqual(merged, { product_query: "rice", home: "IND", product: "100630", market: "GBR" });
});

test("product choices are radio buttons; countries and text are not", () => {
  assert.equal(asRadio(q("product")), true);
  assert.equal(asRadio(q("home")), false);
  assert.equal(asRadio(q("market")), false);
  assert.equal(asRadio(q("product_query", { kind: "text" })), false);
});

test("replanAnswers keeps earlier answers and applies the changes", () => {
  const before = { product: "080450", market: "ARE", home: "IND" };
  assert.deepEqual(replanAnswers(before, { direction: "export", product: "", home: "", market: "GBR" }), {
    product: "080450", market: "GBR", home: "IND", direction: "export",
  });
});

test("a product described again replaces the earlier product choice", () => {
  const after = replanAnswers({ product: "080450" }, { direction: "import", product: "  cashew nuts ", home: "IND", market: "not_sure" });
  assert.deepEqual(after, { direction: "import", product_query: "cashew nuts", home: "IND", market: "not_sure" });
});
