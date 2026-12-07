// Static build: content/ (approved notes) + issues/ (cover, metadata, optional full.md) -> site/dist.
// No framework. Run from the site/ folder: `node build.mjs`.
import { copyFileSync, mkdirSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { SITE, absoluteUrl } from "./config.mjs";
import { loadSite } from "./lib/content.mjs";
import { issuesDir } from "./lib/paths.mjs";
import { aboutPage, articlePage, fullPage, headlinesPage, homePage, issuePage, notFoundPage } from "./lib/templates.mjs";

const HERE = import.meta.dirname;
const DIST = resolve(HERE, "dist");

function write(rel, content) {
  const target = join(DIST, rel);
  mkdirSync(dirname(target), { recursive: true });
  writeFileSync(target, content);
}

function copy(from, rel) {
  const target = join(DIST, rel);
  mkdirSync(dirname(target), { recursive: true });
  copyFileSync(from, target);
}

const xml = (v) => String(v).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");

// Empty dist without removing the folder itself (it can be locked by an editor or server).
mkdirSync(DIST, { recursive: true });
for (const entry of readdirSync(DIST)) rmSync(join(DIST, entry), { recursive: true, force: true });

const site = loadSite();
const pages = ["/", "/about/"];
const copied = new Map(); // dist path -> source, to catch two sources for one file
const warnings = [];

function place(assets) {
  for (const { from, to } of assets) {
    if (copied.has(to) && copied.get(to) !== from) throw new Error(`two different images map to dist/${to}`);
    copied.set(to, from);
    copy(from, to);
  }
}

write("index.html", homePage(site));
write("about/index.html", aboutPage());
write("404.html", notFoundPage());

for (const issue of site.issues) {
  write(`issues/${issue.date}/index.html`, issuePage(issue));
  write(`issues/${issue.date}/headlines/index.html`, headlinesPage(issue));
  pages.push(`/issues/${issue.date}/`, `/issues/${issue.date}/headlines/`);
  if (issue.hasCover) copy(join(issuesDir, issue.date, "cover.jpg"), `issues/${issue.date}/cover.jpg`);
  if (issue.headlines) {
    place(issue.headlines.assets);
    warnings.push(...issue.headlines.warnings.map((w) => `${issue.date} headlines: ${w}`));
  }
  if (issue.full) {
    write(`issues/${issue.date}/full/index.html`, fullPage(issue));
    pages.push(`/issues/${issue.date}/full/`);
    place(issue.full.assets);
    warnings.push(...issue.full.warnings.map((w) => `${issue.date} full text: ${w}`));
  }
  for (const article of issue.articles) {
    write(`${article.id}/index.html`, articlePage(article, issue));
    pages.push(`/${article.id}/`);
    place(article.assets);
    warnings.push(...article.warnings.map((w) => `${article.id}: ${w}`));
  }
}

function copyTree(from, rel) {  // assets may hold folders (the wallpaper pool)
  for (const entry of readdirSync(from, { withFileTypes: true })) {
    if (entry.isDirectory()) copyTree(join(from, entry.name), `${rel}/${entry.name}`);
    else copy(join(from, entry.name), `${rel}/${entry.name}`);
  }
}
copyTree(join(HERE, "assets"), "assets");

write("favicon.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="10" fill="#a12b1f"/><text x="32" y="42" text-anchor="middle" font-family="Georgia, serif" font-size="27" font-weight="700" fill="#f5efe5">RaC</text></svg>');
write("site.webmanifest", JSON.stringify({
  name: SITE.name,
  short_name: SITE.name,
  description: SITE.description,
  start_url: "/",
  display: "standalone",
  background_color: "#f3eee5",
  theme_color: SITE.accent,
  lang: "en",
  icons: [{ src: "/favicon.svg", sizes: "any", type: "image/svg+xml" }],
}, null, 2));
write("sitemap.xml", `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${pages.map((p) => `<url><loc>${xml(absoluteUrl(p))}</loc></url>`).join("")}</urlset>\n`);
write("_headers", `/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=()
  X-Frame-Options: SAMEORIGIN
`);

for (const w of warnings) console.warn(`warning: ${w}`);
console.log(`Built ${pages.length} pages (${site.issues.length} issues, ${site.articles.length} approved articles; ${site.issues.filter((i) => i.full).length} with full text).`);
