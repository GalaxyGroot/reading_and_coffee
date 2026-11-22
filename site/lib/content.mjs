// Site data: approved articles (content/), issues (issues/ metadata + cover only) and series groups.
// Raw issue text (issues/<date>/articles, series) is never read; only full.md, and only
// when the two-key guard is on.
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { basename, dirname, join, posix, relative } from "node:path";
import { parse } from "yaml";
import { contentDir, fullEdition, issuesDir, seriesConfig } from "./paths.mjs";
import { parseFrontMatter, renderMarkdown } from "./markdown.mjs";
import { loadSeries, matchSeries } from "./series.mjs";

const DATE = /^\d{4}-\d{2}-\d{2}$/;
const REQUIRED = ["title", "section", "issue_date", "id"];

function dirs(base) {
  if (!existsSync(base)) return [];
  return readdirSync(base, { withFileTypes: true })
    .filter((d) => d.isDirectory() && !d.name.startsWith("."))
    .map((d) => d.name)
    .sort();
}

export function takeawaysOf(dir) {
  const p = join(dir, "analysis.json");
  if (!existsSync(p)) return [];
  try {
    const t = JSON.parse(readFileSync(p, "utf-8")).takeaways;
    return Array.isArray(t) ? t.map(String) : [];
  } catch {
    return [];
  }
}

export function loadArticles(base = contentDir) {
  const articles = [];
  for (const date of dirs(base)) {
    for (const slug of dirs(join(base, date))) {
      const dir = join(base, date, slug);
      const file = join(dir, "index.md");
      if (!existsSync(file)) continue;
      const { data, body } = parseFrontMatter(readFileSync(file, "utf-8"), parse);
      for (const key of REQUIRED) {
        if (data[key] === undefined || data[key] === null || data[key] === "") {
          throw new Error(`${file}: front matter is missing "${key}"`);
        }
      }
      const id = `${date}/${slug}`;
      const rendered = renderMarkdown(body, {
        baseDir: dir,
        root: dir,
        // Same relative URL the note uses: /<id>/attachments/x.png
        place: (abs) => {
          const rel = relative(dir, abs).split("\\").join("/");
          return { src: rel, to: posix.join(id, rel) };
        },
      });
      articles.push({
        id,
        title: String(data.title),
        section: String(data.section),
        issueDate: String(data.issue_date),
        takeaways: takeawaysOf(dir),
        ...rendered,
      });
    }
  }
  return articles;
}

export function loadFullEdition(date) {
  const file = join(issuesDir, date, "full.md");
  if (!fullEdition || !existsSync(file)) return null;
  const { body } = parseFrontMatter(readFileSync(file, "utf-8"), parse);
  const root = join(issuesDir, date);
  const to = (name) => posix.join("issues", date, "full", "attachments", name);
  return renderMarkdown(body, {
    baseDir: root,
    root,
    // Images live under the full page's own path so one Access path rule covers them.
    place: (abs) => ({ src: `attachments/${basename(abs)}`, to: to(basename(abs)) }),
  });
}

export function groupBySection(articles) {
  const map = new Map();
  for (const a of articles) map.set(a.section, [...(map.get(a.section) ?? []), a]);
  return [...map.entries()];
}

/** Approved articles grouped by series (config order); empty series are dropped. */
export function seriesGroups(articles, series) {
  return series
    .map((s) => ({ series: s, items: articles.filter((a) => matchSeries(a.title, [s]).length > 0) }))
    .filter((g) => g.items.length > 0);
}

export function loadSite() {
  const articles = loadArticles();
  const series = loadSeries(seriesConfig);
  const dates = new Set(articles.map((a) => a.issueDate).filter((d) => DATE.test(d)));
  for (const d of dirs(issuesDir)) if (DATE.test(d) && existsSync(join(issuesDir, d, "meta.json"))) dates.add(d);
  const issues = [...dates].sort((a, b) => b.localeCompare(a)).map((date) => {
    const mine = articles.filter((a) => a.issueDate === date).sort((x, y) => x.id.localeCompare(y.id));
    const full = loadFullEdition(date);
    return {
      date,
      hasCover: existsSync(join(issuesDir, date, "cover.jpg")),
      articles: mine,
      groups: seriesGroups(mine, series),
      full,
    };
  });
  return { articles, issues, series };
}
