import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { loadSeries, matchSeries } from "../src/lib/series.mjs";

const root = fileURLToPath(new URL("../../", import.meta.url));
const cases = JSON.parse(readFileSync(`${root}tests/fixtures/series_cases.json`, "utf-8"));
const series = loadSeries(`${root}config/series.yaml`);

for (const c of cases) {
  test(`series match: ${JSON.stringify(c.title)}`, () => {
    assert.deepEqual(matchSeries(c.title, series), c.expected_slugs);
  });
}

test("a title can match several series; exclude wins per series", () => {
  const two = [
    { slug: "a", name: "A", titles: ["x"], title_prefixes: [], exclude_titles: [] },
    { slug: "b", name: "B", titles: [], title_prefixes: ["x"], exclude_titles: ["x"] },
    { slug: "c", name: "C", titles: [], title_prefixes: ["x"], exclude_titles: [] },
  ];
  assert.deepEqual(matchSeries("X", two), ["a", "c"]);
});
