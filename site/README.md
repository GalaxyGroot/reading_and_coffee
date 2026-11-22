# Reading site

Astro static site over `content/` (written by `python -m scripts.cli approve`).

Routes:

| Route | Content |
|---|---|
| `/` | issues newest first, cover thumbnails, count of APPROVED articles; "No issues yet." when empty |
| `/issues/<date>/` | cover, link to Weekly headlines, link to Full Text Edition (only when the flag is on), approved articles grouped by section; empty state when none |
| `/issues/<date>/headlines/` | Weekly headlines: approved articles whose title matches a series in `config/series.yaml`, grouped by series, with `takeaways` from `analysis.json`; empty state when none |
| `/issues/<date>/full/` | Full Text Edition rendered from `issues/<date>/full.md` with a table of contents; built ONLY when `SITE_FULL_EDITION=true` |
| `/<date>/<slug>/` | article reader (vault-note section order: Takeaways, Key Points, Background, Original Text, Mind Tree, Questions) |
| `/issues/<date>/cover.jpg` | the issue cover copied from `issues/<date>/cover.jpg` |
| `/sitemap.xml` | all pages above that were built |

Environment variables (all optional):

- `SITE_FULL_EDITION=true` builds the Full Text Edition pages (default off; `dist` then has no `/issues/*/full/`). Put a Cloudflare Access policy on `/issues/*/full/*` before turning it on. `python scripts/check_site.py --full-edition` mirrors the flag.
- `SITE_URL` canonical/Open Graph base (default `https://reading-and-coffee.daofa.workers.dev`).
- `CONTENT_DIR`, `ISSUES_DIR`, `SERIES_CONFIG` override `../content`, `../issues`, `../config/series.yaml` (used to test the empty states). Astro caches the content store in `site/.astro` and `site/node_modules/.astro`; delete both when you change these paths between builds.

The site never publishes `issues/<date>/articles/` or `series/` text, and `dist` has no `.pdf`/`.md` files or download links. Series matching (`src/lib/series.mjs`) mirrors `scripts/issue.py::match_series`; both are tested against `tests/fixtures/series_cases.json` (`npm test` and `python -m pytest`).

`sitemap.xml` lists page URLs even though the site is `noindex` and may sit behind Cloudflare Access; it is not a secret and carries no article text.

Task 5 hooks in the markup: `data-reader` (article container), `data-toc` (table of contents `<nav>`), `data-theme-toggle`, `data-font="up|down"`, `data-progress`, `data-back-to-top`.

- Obsidian embeds `![[attachments/x.png]]` become normal images (`plugins/remark-wiki-images.mjs`),
  emitted under `dist/_astro/`.
- Dot-directories under `content/` (e.g. `.slug.old`) are ignored.
- Every page carries `noindex, nofollow`; the site is meant to sit behind Cloudflare Access.

```
cd site
npm ci
npm run build            # -> site/dist
npm test                 # series matching
cd .. && python scripts/check_site.py
```

`content/2026-01-03/sample-article/` and `issues/2026-01-03/` (generated cover, `meta.json`, invented `full.md`) are invented SAMPLES so builds never run on empty content. The sample is not a series article, so its Weekly headlines page shows the empty state.
