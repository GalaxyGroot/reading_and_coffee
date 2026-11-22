// Series matching: must stay identical to scripts/issue.py::match_series
// (shared cases live in ../tests/fixtures/series_cases.json).
import { readFileSync } from "node:fs";
import { parse } from "yaml";

export function norm(text) {
  return String(text ?? "")
    .replace(/\u2019/g, "'")
    .replace(/\u2018/g, "'")
    .toLowerCase()
    .replace(/ß/g, "ss")
    .split(/\s+/)
    .filter(Boolean)
    .join(" ");
}

export function loadSeries(path) {
  const data = parse(readFileSync(path, "utf-8"));
  const entries = Array.isArray(data) ? data : data?.series;
  if (!Array.isArray(entries)) throw new Error(`${path}: expected a list of series`);
  return entries.map((e) => ({
    slug: String(e.slug),
    name: String(e.name),
    titles: (e.titles ?? []).map(String),
    title_prefixes: (e.title_prefixes ?? []).map(String),
    exclude_titles: (e.exclude_titles ?? []).map(String),
  }));
}

export function matchSeries(title, series) {
  const t = norm(title);
  const slugs = [];
  for (const s of series) {
    if (s.exclude_titles.some((x) => norm(x) === t)) continue;
    if (
      s.titles.some((x) => norm(x) === t) ||
      s.title_prefixes.some((p) => norm(p) && t.startsWith(norm(p)))
    ) {
      slugs.push(s.slug);
    }
  }
  return slugs;
}
