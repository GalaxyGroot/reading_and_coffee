// Markdown rendering for approved notes and the Full Text Edition.
// Images are resolved against a base directory, validated to stay inside `root`,
// and reported as assets for the build to copy; HTML in Markdown is never passed through.
import { existsSync, statSync } from "node:fs";
import { extname, relative, resolve, sep } from "node:path";
import MarkdownIt from "markdown-it";
import markdownItAnchor from "markdown-it-anchor";

const IMAGE_EXT = new Set([".png", ".jpg", ".jpeg", ".gif", ".webp"]);
const WIKI = /!\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]/g;

export function parseFrontMatter(text, parseYaml) {
  const src = text.replace(/\r\n/g, "\n");
  const m = src.match(/^---\n([\s\S]*?)\n---\n?/);
  if (!m) return { data: {}, body: src };
  return { data: parseYaml(m[1]) ?? {}, body: src.slice(m[0].length).trimStart() };
}

export function slugify(value) {
  return String(value)
    .toLowerCase()
    .replace(/<[^>]+>/g, "")
    .replace(/[\s/]+/g, "-")
    .replace(/[^\p{Letter}\p{Number}-]/gu, "")
    .replace(/^-+|-+$/g, "") || "section";
}

function uniqueSlugger() {
  const seen = new Map();
  return (value) => {
    const base = slugify(value);
    const n = (seen.get(base) ?? 0) + 1;
    seen.set(base, n);
    return n === 1 ? base : `${base}-${n}`;
  };
}

/**
 * Render Markdown to HTML.
 * @param body      Markdown text (front matter already removed)
 * @param opts.baseDir  directory relative image paths are read from
 * @param opts.root     images must stay inside this directory
 * @param opts.place    (absFile) => { src, to } : URL written into the page and the dist-relative
 *                      destination the build copies the file to
 * @returns { html, toc: [{id, label}], assets: [{from, to}], warnings: [] }
 */
export function renderMarkdown(body, { baseDir, root, place }) {
  const md = new MarkdownIt({ html: false, linkify: true, typographer: true })
    .use(markdownItAnchor, { slugify: uniqueSlugger(), permalink: false });
  const assets = [];
  const warnings = [];
  const text = body.replace(WIKI, (_, name) => `![](<${name.trim()}>)`);
  const tokens = md.parse(text, {});

  const toc = [];
  for (let i = 0; i < tokens.length; i += 1) {
    const t = tokens[i];
    if (t.type === "heading_open" && t.tag === "h2") {
      toc.push({ id: t.attrGet("id"), label: tokens[i + 1]?.content || "Section" });
    }
    for (const child of t.children ?? []) {
      if (child.type !== "image") continue;
      const original = child.attrGet("src") ?? "";
      if (/^[a-zA-Z][a-zA-Z0-9+.-]*:|^\/\//.test(original)) continue; // external: left as written
      let decoded = original;
      try { decoded = decodeURI(original); } catch { /* keep as is */ }
      const abs = resolve(baseDir, decoded);
      const inside = relative(root, abs);
      if (inside.startsWith("..") || inside.split(sep).includes("..") || resolve(root, inside) !== abs) {
        warnings.push(`image outside its folder: ${original}`);
        continue;
      }
      if (!IMAGE_EXT.has(extname(abs).toLowerCase()) || !existsSync(abs) || !statSync(abs).isFile()) {
        warnings.push(`image not found: ${original}`);
        continue;
      }
      const placed = place(abs);
      child.attrSet("src", encodeURI(placed.src));
      child.attrSet("loading", "lazy");
      assets.push({ from: abs, to: placed.to });
    }
  }
  return { html: md.renderer.render(tokens, md.options, {}), toc, assets, warnings };
}

