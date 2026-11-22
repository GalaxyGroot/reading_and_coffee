import { test } from "node:test";
import assert from "node:assert/strict";
import { isAbsolute } from "node:path";
import { contentDir, issuesDir, siteUrl } from "../lib/paths.mjs";

test("build locations resolve to absolute paths and the site URL has no trailing slash", () => {
  assert.ok(isAbsolute(contentDir) && isAbsolute(issuesDir));
  assert.ok(!siteUrl.endsWith("/"));
});
