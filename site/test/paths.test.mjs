import { test } from "node:test";
import assert from "node:assert/strict";
import { fullEditionEnabled } from "../src/lib/paths.mjs";

test("full edition needs both exact keys", () => {
  assert.equal(fullEditionEnabled({}), false);
  assert.equal(fullEditionEnabled({ SITE_FULL_EDITION: "true" }), false);
  assert.equal(fullEditionEnabled({ SITE_FULL_EDITION_ACCESS: "confirmed" }), false);
  assert.equal(fullEditionEnabled({ SITE_FULL_EDITION: "true", SITE_FULL_EDITION_ACCESS: "yes" }), false);
  assert.equal(fullEditionEnabled({ SITE_FULL_EDITION: "1", SITE_FULL_EDITION_ACCESS: "confirmed" }), false);
  assert.equal(fullEditionEnabled({ SITE_FULL_EDITION: "true", SITE_FULL_EDITION_ACCESS: "confirmed" }), true);
});
