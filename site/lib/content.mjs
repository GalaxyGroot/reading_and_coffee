// Site data: approved articles and Weekly headlines (content/), issues (issues/ metadata + cover only).
// Raw issue text (issues/<date>/articles, series) is never read; only full.md, and only
// Full text is shown for every issue that has issues/<date>/full.md (owner decision 2026-11-22).
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { basename, dirname, join, posix, relative } from "node:path";
import { parse } from "yaml";
import { contentDir, issuesDir } from "./paths.mjs";
import { parseFrontMatter, renderMarkdown } from "./markdown.mjs";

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
  if (!existsSync(file)) return null;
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

/** issues/<date>/headlines.md (written by `python -m scripts.cli headlines <date>`), or null. */
export function loadHeadlines(date) {
  const dir = join(issuesDir, date);
  const file = join(dir, "headlines.md");
  if (!existsSync(file)) return null;
  const { data, body } = parseFrontMatter(readFileSync(file, "utf-8"), parse);
  const articles = Array.isArray(data.articles) ? data.articles.map(String) : [];
  const rendered = renderMarkdown(body, {
    baseDir: dir,
    // Only the headlines image folder may be read; raw issue text and images stay unpublished.
    root: join(dir, "headlines_images"),
    // The page is /issues/<date>/headlines/, so images sit under it.
    place: (abs) => ({ src: `attachments/${basename(abs)}`, to: posix.join("issues", date, "headlines", "attachments", basename(abs)) }),
  });
  return { ...rendered, articleCount: articles.length };
}

export function loadSite() {
  const articles = loadArticles();
  const dates = new Set(articles.map((a) => a.issueDate).filter((d) => DATE.test(d)));
  for (const d of dirs(issuesDir)) if (DATE.test(d) && existsSync(join(issuesDir, d, "meta.json"))) dates.add(d);
  const issues = [...dates].sort((a, b) => b.localeCompare(a)).map((date) => {
    const mine = articles.filter((a) => a.issueDate === date).sort((x, y) => x.id.localeCompare(y.id));
    const full = loadFullEdition(date);
    return {
      date,
      hasCover: existsSync(join(issuesDir, date, "cover.jpg")),
      articles: mine,
      headlines: loadHeadlines(date),
      full,
    };
  });
  return { articles, issues };
}
