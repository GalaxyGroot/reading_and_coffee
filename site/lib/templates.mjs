// Page templates. Layout and class names follow the economist-zh-archive reference site
// (see ../../NOTICE.md); text is English only.
import { SITE, absoluteUrl, compactDate, escapeHtml as h, formatDate, loadQuote, loadWallpapers, plural, slashDate } from "../config.mjs";
import { groupBySection } from "./content.mjs";

const ICONS = {
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  moon: '<path d="M20 15.5A8.5 8.5 0 118.5 4 7 7 0 0020 15.5z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  top: '<path d="M6 14l6-6 6 6"/>',
};

// The quote layer of the RaC home banner (above the wallpaper and its shade): real text, with a credit link.
export function racQuote(quote) {
  if (!quote) return "";
  return `<figure class="rac-quote" data-rac-quote>
        <blockquote><p>${h(quote.text)}</p></blockquote>
        <figcaption>${h(quote.author)} · <a href="${h(quote.link)}" rel="noopener noreferrer">${h(quote.source)}</a></figcaption>
      </figure>`;
}

function icon(name) {
  return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${ICONS[name]}</svg>`;
}

const THEME_INIT = `(function () {
  var r = document.documentElement, t = null, f = null;
  r.classList.add("js");
  var c = null;
  try { t = localStorage.getItem("reader-theme"); f = localStorage.getItem("reader-font-scale"); c = localStorage.getItem("reader-aside"); } catch (e) {}
  if (c === "collapsed") r.classList.add("aside-collapsed");
  if (t !== "light" && t !== "dark") t = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  r.dataset.theme = t;
  f = Number(f);
  if (f >= 0.9 && f <= 1.2) r.style.setProperty("--reader-scale", f.toFixed(2));
})();`;

function header() {
  return `<header class="site-header">
    <a class="wordmark" href="/" aria-label="${h(SITE.name)} home">
      <span class="wordmark-mark" aria-hidden="true"></span>
      <span>${h(SITE.name)}</span>
    </a>
    <nav class="site-nav" aria-label="Main">
      <a href="/#archive">Issues</a>
      <a href="/about/">About</a>
      <button class="icon-button" type="button" data-theme-toggle aria-pressed="false" aria-label="Toggle dark mode">${icon("moon")}</button>
    </nav>
  </header>`;
}

function footer() {
  return `<footer class="site-footer">
    <div><span class="footer-mark"></span><strong>${h(SITE.name)}</strong></div>
    <p>AI-generated reading notes for personal study. The original articles belong to their rights holders.</p>
    <p>Built from Markdown. Hosted on Cloudflare.</p>
  </footer>`;
}

function layout({ title, description, pathname, body, bodyClass = "", type = "website", image, noindex = true }) {
  const pageTitle = title === SITE.name ? title : `${title} | ${SITE.name}`;
  const canonical = absoluteUrl(pathname);
  const og = absoluteUrl(image ?? SITE.ogImage);
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
  <meta name="theme-color" content="${SITE.accent}">
  <title>${h(pageTitle)}</title>
  <meta name="description" content="${h(description)}">
  <meta name="robots" content="${noindex ? "noindex,nofollow" : "index,follow"}">
  <link rel="canonical" href="${h(canonical)}">
  <meta property="og:site_name" content="${h(SITE.name)}">
  <meta property="og:type" content="${type}">
  <meta property="og:title" content="${h(pageTitle)}">
  <meta property="og:description" content="${h(description)}">
  <meta property="og:url" content="${h(canonical)}">
  <meta property="og:image" content="${h(og)}">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="icon" href="/favicon.svg" type="image/svg+xml">
  <link rel="manifest" href="/site.webmanifest">
  ${bodyClass.includes("home-page") ? '<link rel="preload" href="/assets/rac-banner.png" as="image" fetchpriority="high">' : ""}
  <script>${THEME_INIT}</script>
  <link rel="stylesheet" href="/assets/styles.css">
</head>
<body class="${bodyClass}">
  <a class="skip-link" href="#content">Skip to content</a>
  ${header()}
  ${body}
  ${footer()}
  <script src="/assets/site.js" defer></script>
  <script src="/assets/lightbox.js" defer></script>
</body>
</html>`;
}

function headlineTitles(issue) {
  return issue.headlines ? issue.headlines.toc.map((e) => e.label) : [];
}

function issueDescription(issue) {
  const parts = [];
  if (issue.headlines) parts.push(`Weekly headlines: ${headlineTitles(issue).join(" and ")}`);
  if (issue.articles.length) parts.push(plural(issue.articles.length, "approved article"));
  return parts.length ? `${parts.join("; ")}.` : "Nothing published for this issue yet.";
}

function cover(issue, cls, lazy = true) {
  if (!issue.hasCover) return "";
  return `<img class="${cls}" src="/issues/${issue.date}/cover.jpg" alt="Cover of the issue of ${issue.date}" width="300" height="400"${lazy ? ' loading="lazy"' : ""}>`;
}

function readerLinks(issue) {
  return `<a href="/issues/${issue.date}/">This issue</a>
        <a href="/issues/${issue.date}/headlines/">Weekly headlines</a>${issue.full ? `
        <a href="/issues/${issue.date}/full/">Full text</a>` : ""}`;
}

function typeControls() {
  return `<div class="type-controls" aria-label="Text size">
          <button type="button" data-font="down" aria-label="Smaller text">${icon("minus")}</button>
          <button type="button" data-font="up" aria-label="Larger text">${icon("plus")}</button>
        </div>`;
}

function readerShell({ label, tag, toc, toolbar, html, end }) {
  const links = toc.map((e) => `<a href="#${h(e.id)}" data-title="${h(e.label)}" aria-label="${h(e.label)}">${h(e.label)}</a>`).join("");
  return `<div class="reading-progress" aria-hidden="true"><span data-progress></span></div>
  <main id="content" class="reader-shell" data-reader>
    <aside class="reader-aside" id="toc-panel">
      <div class="reader-edition"><span>${h(tag)}</span><strong>${h(label)}</strong></div>
      <nav data-toc aria-label="Contents">${links}</nav>
      <button class="aside-handle" type="button" data-aside-handle aria-label="Hide or show the contents list (double-click)" aria-expanded="true" title="Double-click to hide or show the list"></button>
    </aside>
    <article class="reader-article">
      <div class="reader-toolbar">
        ${toolbar}
        <button class="toc-toggle" type="button" data-toc-toggle aria-controls="toc-panel" aria-expanded="false">Contents</button>
        ${typeControls()}
      </div>
      <div class="reader-markdown">${html}</div>
      <footer class="article-end">${end}</footer>
    </article>
  </main>
  <button class="back-to-top" type="button" data-back-to-top aria-label="Back to top">${icon("top")}</button>`;
}

export function homePage({ issues, articles }) {
  const latest = issues[0];
  const headlineCount = issues.reduce((n, i) => n + (i.headlines ? i.headlines.articleCount : 0), 0);
  const rows = issues.map((issue, index) => `<article class="archive-row reveal" style="--delay:${index * 45}ms">
    <div class="archive-date"><span>${compactDate(issue.date)}</span><small>${index === 0 ? "LATEST" : `ISSUE ${String(issues.length - index).padStart(2, "0")}`}</small></div>
    <div class="archive-cover">${cover(issue, "archive-thumb")}</div>
    <div class="archive-summary">
      <h3><a href="/issues/${issue.date}/">Issue: ${slashDate(issue.date)}</a></h3>
      <p>${h(issueDescription(issue))}</p>
    </div>
    <div class="archive-meta">${issue.headlines ? `<span>${plural(issue.headlines.articleCount, "headline article")}</span>` : ""}${issue.articles.length ? `<span>${plural(issue.articles.length, "approved article")}</span>` : ""}${issue.headlines ? "<span>Weekly headlines</span>" : ""}${issue.full ? "<span>Full text</span>" : ""}</div>
    <a class="row-arrow" href="/issues/${issue.date}/" aria-label="Open the issue of ${issue.date}">${icon("arrow")}</a>
  </article>`).join("");
  const start = latest ? (latest.headlines ? `/issues/${latest.date}/headlines/` : `/issues/${latest.date}/`) : "/#archive";
  const quote = loadQuote();
  const body = `<main id="content">
    <section class="rac${quote ? " has-quote" : ""}" data-rac data-wallpapers="${h(JSON.stringify(loadWallpapers()))}">
      <div class="rac-image" aria-hidden="true"></div>
      <div class="rac-shade" aria-hidden="true"></div>
      <div class="rac-copy">
        <p class="eyebrow">WEEKLY MAGAZINE · READING NOTES</p>
        <p class="rac-brand">${h(SITE.name)}</p>
        <h1>The week,<br>by the coffee mug.</h1>
        <p class="rac-deck">Weekly headlines with takeaways, background, a mind tree and questions, plus the full text of each issue, filed by week for slow and critical reading.</p>
        <a class="primary-link" href="${start}">${latest ? "Read the latest issue" : "Browse the issues"} ${icon("arrow")}</a>
      </div>
      ${racQuote(quote)}
      <p class="rac-credit" data-rac-credit hidden></p>
      ${latest ? `<div class="rac-index"><span>${plural(issues.length, "ISSUE")}</span><span>${compactDate(latest.date)}</span></div>` : ""}
    </section>

    <section class="proof-band" aria-label="Archive at a glance">
      <p><strong>${issues.length}</strong><span>issues filed</span></p>
      <p><strong>${headlineCount}</strong><span>headline articles</span></p>
      <p><strong>${articles.length}</strong><span>approved articles</span></p>
      <p><strong>100%</strong><span>built from Markdown</span></p>
    </section>

    <section class="archive-section" id="archive">
      <div class="section-intro">
        <p class="eyebrow dark">WEEKLY EDITIONS</p>
        <h2>Issues</h2>
        <p>Start with the weekly headlines for the main arguments, then read the full text for the detail.</p>
      </div>
      <div class="archive-list">${rows || '<p class="empty-state">No issues yet.</p>'}</div>
    </section>

    <section class="method-section reveal">
      <p class="eyebrow dark">READING SYSTEM</p>
      <h2>One issue, two reading speeds.</h2>
      <div class="method-columns">
        <div><span>01</span><h3>Weekly headlines</h3><p>The week's digest articles with takeaways, so you can see what changed in a few minutes.</p></div>
        <div><span>02</span><h3>Full Text Edition</h3><p>The whole issue in magazine order, with contents, text size and dark mode, for reading at length.</p></div>
      </div>
    </section>
  </main>`;
  return layout({ title: SITE.name, description: SITE.description, pathname: "/", body, bodyClass: "home-page" });
}

export function issuePage(issue) {
  const sections = groupBySection(issue.articles).map(([section, items]) => `<section class="issue-section">
      <h2>${h(section)}</h2>
      <ul>${items.map((a) => `<li><a href="/${a.id}/">${h(a.title)}</a></li>`).join("")}</ul>
    </section>`).join("");
  const cards = [`<article>
        <p>01 · WEEKLY HEADLINES</p><h2>Weekly headlines</h2>
        <p>${issue.headlines ? `Takeaways, background, a mind tree and questions for ${h(headlineTitles(issue).join(" and "))}.` : "No weekly headlines for this issue yet."}</p>
        <a class="edition-read" href="/issues/${issue.date}/headlines/">Start reading ${icon("arrow")}</a>
      </article>`];
  if (issue.full) {
    cards.push(`<article>
        <p>02 · FULL TEXT EDITION</p><h2>Full Text Edition</h2>
        <p>The whole issue in magazine order, with a table of contents and reader controls.</p>
        <a class="edition-read" href="/issues/${issue.date}/full/">Start reading ${icon("arrow")}</a>
      </article>`);
  }
  const body = `<main id="content" class="issue-page">
    <header class="issue-masthead${issue.hasCover ? " has-cover" : ""}">
      ${cover(issue, "issue-cover", false)}
      <div>
        <p class="eyebrow dark">WEEKLY EDITION · ${compactDate(issue.date)}</p>
        <h1>Issue: ${slashDate(issue.date)}</h1>
        <p class="issue-description">${h(issueDescription(issue))}</p>
        <dl class="issue-facts">
          <div><dt>Approved articles</dt><dd>${issue.articles.length}</dd></div>
          <div><dt>Headline articles</dt><dd>${issue.headlines ? issue.headlines.articleCount : 0}</dd></div>
          <div><dt>Editions</dt><dd>${issue.full ? "Headlines · Full text" : "Headlines"}</dd></div>
        </dl>
      </div>
    </header>
    <section class="edition-picker" aria-label="Choose an edition">${cards.join("")}</section>
    ${sections ? `<div class="issue-articles"><p class="eyebrow dark">IN THIS ISSUE</p>${sections}</div>` : ""}
    <nav class="back-nav"><a href="/#archive">&larr; All issues</a></nav>
  </main>`;
  return layout({
    title: `Issue ${issue.date}`,
    description: `Approved reading notes and editions for the issue of ${formatDate(issue.date)}.`,
    pathname: `/issues/${issue.date}/`,
    body,
    image: issue.hasCover ? `/issues/${issue.date}/cover.jpg` : undefined,
  });
}

export function headlinesPage(issue) {
  const toc = issue.headlines ? issue.headlines.toc : [];
  const html = `<h1>Weekly headlines</h1>
<p><em>The issue of ${h(formatDate(issue.date))}</em></p>
${issue.headlines ? issue.headlines.html : '<p class="empty-state">No weekly headlines for this issue yet.</p>'}`;
  const body = readerShell({
    label: "Headlines",
    tag: compactDate(issue.date),
    toc,
    toolbar: readerLinks(issue),
    html,
    end: `<p>End of the weekly headlines</p><a href="/issues/${issue.date}/">Back to the issue ${icon("arrow")}</a>`,
  });
  return layout({
    title: `Weekly headlines ${issue.date}`,
    description: `Takeaways, background, mind trees and questions for the weekly headlines of the issue of ${formatDate(issue.date)}.`,
    pathname: `/issues/${issue.date}/headlines/`,
    body,
    bodyClass: "reader-page",
    type: "article",
  });
}

export function articlePage(article, issue) {
  const body = readerShell({
    label: article.section,
    tag: compactDate(article.issueDate),
    toc: article.toc,
    toolbar: readerLinks(issue),
    html: `<h1>${h(article.title)}</h1><p><em>${h(article.section)} · Issue ${h(article.issueDate)}</em></p>${article.html}`,
    end: `<p>End of the notes</p><a href="/issues/${issue.date}/">Back to the issue ${icon("arrow")}</a>`,
  });
  return layout({
    title: `${article.title} (${article.issueDate})`,
    description: `${article.title}: takeaways and reading notes, ${article.section}, issue of ${formatDate(article.issueDate)}.`,
    pathname: `/${article.id}/`,
    body,
    bodyClass: "reader-page",
    type: "article",
  });
}

export function fullPage(issue) {
  const body = readerShell({
    label: "Full text",
    tag: compactDate(issue.date),
    toc: issue.full.toc,
    toolbar: readerLinks(issue),
    html: `<h1>Full Text Edition</h1><p><em>The issue of ${h(formatDate(issue.date))}</em></p>${issue.full.html}`,
    end: `<p>End of the issue</p><a href="/issues/${issue.date}/headlines/">Read the weekly headlines ${icon("arrow")}</a>`,
  });
  return layout({
    title: `Full Text Edition ${issue.date}`,
    description: `Full text of the issue of ${formatDate(issue.date)}.`,
    pathname: `/issues/${issue.date}/full/`,
    body,
    bodyClass: "reader-page",
    type: "article",
  });
}

export function aboutPage() {
  const body = `<main id="content" class="about-page">
    <p class="eyebrow dark">ABOUT THE ARCHIVE</p>
    <h1>Each week's reading,<br>kept in one place.</h1>
    <div class="about-copy">
      <p>${h(SITE.name)} is a personal reading room for a weekly magazine. Each issue is filed with its cover, a set of weekly headlines, and the full text.</p>
      <h2>How the notes are made</h2>
      <p>The text of each issue is converted from the source PDF without any AI. The reading notes (takeaways, key points, background, a mind tree and questions) are written by an AI model, then reviewed by the owner before they appear here. Nothing unreviewed is shown as an article.</p>
      <h2>Please note</h2>
      <p>The notes are for personal study. They are not an official publication and may contain errors. The original articles, images and trademarks belong to their rights holders.</p>
      <a class="primary-link dark-link" href="/#archive">Browse the issues ${icon("arrow")}</a>
    </div>
  </main>`;
  return layout({ title: "About", description: `What ${SITE.name} is, how its notes are made, and what to keep in mind when reading them.`, pathname: "/about/", body });
}

export function notFoundPage() {
  const body = `<main id="content" class="not-found"><p>404</p><h1>This page is not in the table of contents.</h1><a class="primary-link dark-link" href="/">Back to the issues ${icon("arrow")}</a></main>`;
  return layout({ title: "Page not found", description: "The page you asked for does not exist. Go back to the list of issues.", pathname: "/404.html", body });
}
