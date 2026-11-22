import { getCollection } from "astro:content";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { contentDir, fullEdition, issuesDir, seriesConfig } from "./paths.mjs";
import { loadSeries, matchSeries } from "./series.mjs";

const DATE = /^\d{4}-\d{2}-\d{2}$/;

export interface Issue {
  date: string;
  hasCover: boolean;
  /** True only when the flag is on AND issues/<date>/full.md exists. */
  hasFull: boolean;
  meta: Record<string, any> | null;
  /** Approved articles only, sorted by id. */
  articles: any[];
}

export async function getIssues(): Promise<Issue[]> {
  const entries = await getCollection("articles");
  const dates = new Set<string>();
  if (existsSync(issuesDir)) {
    for (const d of readdirSync(issuesDir, { withFileTypes: true })) {
      if (d.isDirectory() && DATE.test(d.name) && existsSync(join(issuesDir, d.name, "meta.json"))) {
        dates.add(d.name);
      }
    }
  }
  for (const a of entries) if (DATE.test(a.data.issue_date)) dates.add(a.data.issue_date);
  return [...dates]
    .sort((a, b) => b.localeCompare(a))
    .map((date) => {
      const metaPath = join(issuesDir, date, "meta.json");
      return {
        date,
        hasCover: existsSync(join(issuesDir, date, "cover.jpg")),
        hasFull: fullEdition && existsSync(join(issuesDir, date, "full.md")),
        meta: existsSync(metaPath) ? JSON.parse(readFileSync(metaPath, "utf-8")) : null,
        articles: entries
          .filter((a) => a.data.issue_date === date)
          .sort((x, y) => x.id.localeCompare(y.id)),
      };
    });
}

export function groupBySection(articles: any[]): [string, any[]][] {
  const map = new Map<string, any[]>();
  for (const a of articles) map.set(a.data.section, [...(map.get(a.data.section) ?? []), a]);
  return [...map.entries()];
}

export function takeawaysOf(id: string): string[] {
  const p = join(contentDir, id, "analysis.json");
  if (!existsSync(p)) return [];
  try {
    const t = JSON.parse(readFileSync(p, "utf-8")).takeaways;
    return Array.isArray(t) ? t.map(String) : [];
  } catch {
    return [];
  }
}

/** Approved articles of one issue grouped by series (config order); empty series are dropped. */
export function seriesGroups(articles: any[]) {
  const series = loadSeries(seriesConfig);
  return series
    .map((s) => ({
      series: s,
      items: articles
        .filter((a) => matchSeries(a.data.title, [s]).length > 0)
        .map((a) => ({ article: a, takeaways: takeawaysOf(a.id) })),
    }))
    .filter((g) => g.items.length > 0);
}

export function issueCountLabel(n: number): string {
  return `${n} approved article${n === 1 ? "" : "s"}`;
}
