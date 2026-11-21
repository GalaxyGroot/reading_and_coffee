# Reading site

Astro static site over `content/` (written by `python -m scripts.cli approve`).

- `/` lists issues (newest first) with each article's title and section.
- `/<issue-date>/<slug>/` shows one article in vault-note section order
  (Takeaways, Key Points, Background, Original Text, Mind Tree, Questions).
- Obsidian embeds `![[attachments/x.png]]` become normal images (`plugins/remark-wiki-images.mjs`),
  emitted under `dist/_astro/`.
- Dot-directories under `content/` (e.g. `.slug.old`) are ignored.
- Every page carries `noindex, nofollow`; the site is meant to sit behind Cloudflare Access.

```
cd site
npm install
npm run build            # -> site/dist
cd .. && python scripts/check_site.py
```

`content/2026-01-03/sample-article/` is an invented SAMPLE so builds never run on empty content.
