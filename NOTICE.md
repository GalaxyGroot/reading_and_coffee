# Notice

## Site layout, styles and script adapted from economist-zh-archive

The reading site copies the look and structure of the economist-zh-archive reference site, by the owner's decision (2026-11-21 for the styles and script, 2026-11-22 for the whole layout).

- `site/assets/styles.css`, `site/assets/site.js`: copied from the reference `site/assets/` and adapted (English fonts, no Chinese text, reveal animation only when JavaScript runs, cover and list additions).
- `site/lib/templates.mjs`: the page structure and class names follow the reference `site/lib/templates.mjs`; the text is new and English, and the pages (Weekly headlines, Full Text Edition, article notes) are our own.
- `site/build.mjs`: same idea as the reference build (plain Node, markdown-it, no framework); the code is written for this repository.
- `site/assets/rac-banner.png` (named `editorial-hero.png` in the reference), `site/assets/og-cover.png`: copied unchanged from the reference.
- Source licensing: the source repository has no license file. The owner accepted the risk of copying these files.
- Not copied: the reference articles, downloads (Markdown, EPUB, PDF), and Python scripts.

Adapted files carry a header comment stating the same.
