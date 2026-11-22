import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { matchSeries } from "../src/lib/series.mjs";

const root = fileURLToPath(new URL("../../", import.meta.url));
const fixture = JSON.parse(readFileSync(`${root}tests/fixtures/series_cases.json`, "utf-8"));

for (const c of fixture.cases) {
  test(`series match: ${JSON.stringify(c.title)}`, () => {
    assert.deepEqual(matchSeries(c.title, fixture.series), c.expected_slugs);
  });
}
