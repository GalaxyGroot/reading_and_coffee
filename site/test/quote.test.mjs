import { test } from "node:test";
import assert from "node:assert/strict";
import { loadQuote, parseQuote } from "../config.mjs";
import { racQuote } from "../lib/templates.mjs";

const GOOD = { text: "Ring out the false, ring in the true.", author: "Alfred Lord Tennyson", date: "2026-12-06",
  source: "BrainyQuote", link: "https://www.brainyquote.com/quote_of_the_day" };

test("parseQuote keeps a complete quote and drops anything unusable", () => {
  assert.deepEqual(parseQuote(GOOD), { text: GOOD.text, author: GOOD.author, source: "BrainyQuote", link: GOOD.link });
  for (const bad of [null, undefined, "x", [], {}, { ...GOOD, text: "" }, { ...GOOD, author: " " },
    { ...GOOD, text: 5 }, { ...GOOD, link: "http://example.com" }, { ...GOOD, link: "javascript:alert(1)" }]) {
    assert.equal(parseQuote(bad), null, JSON.stringify(bad));
  }
});

test("loadQuote reads the quote file the daily job writes (or nothing)", () => {
  const quote = loadQuote();
  assert.ok(quote === null || (quote.text && quote.author && quote.link.startsWith("https://")));
});

test("racQuote renders a quote layer with an author and a credit link", () => {
  const html = racQuote(parseQuote(GOOD));
  assert.match(html, /^<figure class="rac-quote" data-rac-quote>/);
  assert.match(html, /<blockquote><p>Ring out the false, ring in the true\.<\/p><\/blockquote>/);
  assert.match(html, /Alfred Lord Tennyson/);
  assert.match(html, /<a href="https:\/\/www\.brainyquote\.com\/quote_of_the_day" rel="noopener noreferrer">BrainyQuote<\/a>/);
});

test("racQuote escapes the text and renders nothing without a quote", () => {
  const html = racQuote({ text: '<script>alert("x")</script>', author: "A & B", source: "S", link: "https://x.test/?a=1&b=2" });
  assert.ok(!html.includes("<script>") && html.includes("&lt;script&gt;") && html.includes("A &amp; B"));
  assert.ok(html.includes("a=1&amp;b=2"));
  assert.equal(racQuote(null), "");
});
