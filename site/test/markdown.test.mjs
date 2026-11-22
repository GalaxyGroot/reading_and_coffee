import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { renderMarkdown } from "../lib/markdown.mjs";

function fixture() {
  const root = mkdtempSync(join(tmpdir(), "md-"));
  mkdirSync(join(root, "attachments"));
  writeFileSync(join(root, "attachments", "a b.png"), "x");
  writeFileSync(join(root, "..", "outside.png"), "x");
  return root;
}
const place = (abs) => ({ src: `attachments/${basename(abs)}`, to: "t" });

test("Obsidian embeds become images and are reported as assets", () => {
  const root = fixture();
  const r = renderMarkdown("![[attachments/a b.png]]", { baseDir: root, root, place });
  assert.match(r.html, /<img src="attachments\/a%20b\.png"/);
  assert.equal(r.assets.length, 1);
  assert.deepEqual(r.warnings, []);
});

test("images outside the folder or missing are warned about, not copied", () => {
  const root = fixture();
  const r = renderMarkdown("![](../outside.png)\n\n![](attachments/none.png)", { baseDir: root, root, place });
  assert.equal(r.assets.length, 0);
  assert.equal(r.warnings.length, 2);
});

test("raw HTML in Markdown is not passed through", () => {
  const root = fixture();
  const r = renderMarkdown("<script>alert(1)</script>\n\nhello", { baseDir: root, root, place });
  assert.ok(!r.html.includes("<script>"));
});

test("h2 headings give a table of contents with unique ids", () => {
  const root = fixture();
  const r = renderMarkdown("## Politics\n\ntext\n\n## Politics\n\n### sub", { baseDir: root, root, place });
  assert.deepEqual(r.toc.map((t) => t.id), ["politics", "politics-2"]);
});
