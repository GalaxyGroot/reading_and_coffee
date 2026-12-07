import { readFileSync } from "node:fs";
import { siteUrl } from "./lib/paths.mjs";

export const SITE = {
  name: "Reading and Coffee",
  url: siteUrl,
  description: "An English reading room for weekly magazine issues: weekly headlines with AI analysis, and the full text edition.",
  accent: "#a12b1f",
  ogImage: "/assets/og-cover.png",
};

// Home RaC banner wallpapers: the pool kept by scripts/wallpapers.py; the browser picks one per visit.
export function loadWallpapers() {
  try {
    const list = JSON.parse(readFileSync(new URL("./assets/wallpapers/wallpapers.json", import.meta.url), "utf-8"));
    return list.filter((w) => w && typeof w.file === "string")
      .map((w) => ({ f: w.file, t: w.title || "", c: w.copyright || "" }));
  } catch {
    return [];
  }
}

// Daily quote for the RaC home banner: written by scripts/quote.py; shown with a credit link.
export function parseQuote(raw) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const clean = (v) => (typeof v === "string" ? v.trim() : "");
  const quote = { text: clean(raw.text), author: clean(raw.author), source: clean(raw.source), link: clean(raw.link) };
  return quote.text && quote.author && quote.source && quote.link.startsWith("https://") ? quote : null;
}

export function loadQuote() {
  try {
    return parseQuote(JSON.parse(readFileSync(new URL("./assets/quote.json", import.meta.url), "utf-8")));
  } catch {
    return null;
  }
}

export function escapeHtml(value = "") {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

export function absoluteUrl(pathname = "/") {
  return `${SITE.url}${pathname.startsWith("/") ? pathname : `/${pathname}`}`;
}

export function formatDate(dateString) {
  return new Intl.DateTimeFormat("en-GB", { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" })
    .format(new Date(`${dateString}T00:00:00Z`));
}

export function slashDate(dateString) {
  return dateString.replaceAll("-", "/");
}

export function compactDate(dateString) {
  return dateString.replaceAll("-", ".");
}

export function plural(n, one, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}
