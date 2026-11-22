# AGENT.md

Guidance for AI agents working in this repository. Use English for development, docs, and code. Article content is English-only: **no Chinese translation**.

## 1. Goal

Design a magazine reading platform that uses AI to help a reader read The Economist quickly and deeply, and present each article in a polished format on three channels: **微信公众号 (WeChat Official Account)**, **知识星球 (Zsxq / Knowledge Planet)**, and a **website on Cloudflare**. All three are rendered from the same approved article record, so they stay in sync.

Each article gives the reader:

- AI-generated **key takeaways** and **key points** for fully understanding the article.
- **Background and related topics** to broaden knowledge.
- A **mind tree** (claims -> evidence -> hidden assumptions) and **questions** that prompt the reader to rephrase the content, building critical thinking, reading depth, and breadth.

A note is analysis only (Takeaways, Key Points, Background, Mind Tree as a PNG, Questions); it does not repeat the article text. The source text stays available in `issues/<date>/articles/` and in the Full Text Edition.

Use: personal study, v1 is publish-only (no reader input collected).

## 2. Repo Structure

| Folder | Purpose |
|---|---|
| `spec/` | Current version, product specification, and product release criteria. |
| `assets/` | Resources used by the product. Must contain a `README.md` explaining each asset in detail. |
| `docs/` | All product-related documents, recorded here. **Whenever a new file is generated, update `docs/index.md`.** |
| `docs/experience_library/` | Development experience, fixed problems, **recurrence-prevention rules (复发规则)**, and lessons learned. |
| `scripts/` | Scripts, testing interfaces, and testing scripts. |
| `scenes/` | Templates for 微信公众号 and 知识星球 (and website) output. |

Rules:

- Keep `docs/index.md` current. Every new doc, spec, or experience entry must be linked there.
- When a bug is fixed, record the problem, root cause, fix, and a recurrence rule in `docs/experience_library/`.
- Update `assets/README.md` whenever an asset is added, changed, or removed.
- The approved design is in `docs/superpowers/specs/2026-11-21-magazine-reading-platform-design.md`.

## 3. Implementation Constraints

### Data source
- Magazine data: **The Economist (TE) 2026 PDF files** from the GitHub repo `Monkfishare/The_Economist`.
- Output style reference: `sorrow233/economist-zh-archive` (https://github.com/sorrow233/economist-zh-archive/tree/main). Use it for Markdown layout only; we do not translate.

### Pipeline
1. **Issue build, no AI (GitHub Actions workflow "Convert issue").** Input `issue_date`. It fetches the source PDF and cover, converts the PDF with **PyMuPDF** (one Markdown file per article, images extracted), and builds `issues/<date>/` (cover, articles, `full.md`, per-series copies, `meta.json`), then commits it to `main`. `issues/` is **raw storage** and is never published by the site as articles. No tokens or secrets.
2. **Series import (local).** Series are defined in `config/series.yaml`: "The world this week" (Politics, Business) and "Cover story" (the cover article(s) of each issue, which cannot be detected from the PDF, so list their titles per issue under `issues:`). After editing the series config, `python -m scripts.cli series <date>` rebuilds `issues/<date>/series/` from the issue's own articles without the PDF. `run --from-dir issues/<date>/series/<slug> --issue-date <date>` imports a series into the vault. **AI analysis** is the only stage that uses AI (takeaways, key points, background, mind tree, questions) and runs **locally**. `run` also draws the mind tree as a PNG (every node in its own box); the note shows only that image, no text outline.
3. **Render.** Templates in `scenes/` turn article Markdown + analysis JSON into the final notes. Output is **Markdown and JSON**.

### AI configuration
- The user sets the AI configuration (`config/ai.yaml`): provider, base URL, model, and the **name** of the environment variable holding the key.
- API keys are read from environment variables only. **Never commit keys.**

### Review and release workflow
1. Generate Markdown into the Obsidian vault `D:\PersonalNotes\ProjectsNotes\wechat_xinqiu_articles`. This is the **review stage**: the developer reviews each article here.
2. Once approved, copy the article into the release repo `GalaxyGroot/reading_and_coffee` (local clone: `github_personal/reading_and_coffee`, branch `main`) under `content/`, keyed by a stable ID (`<issue-date>/<slug>`). Nothing unreviewed is released.
3. The site shows issue covers and **approved** content only. **Weekly headlines** (per issue) come from ONE combined file: after the series notes are reviewed in the vault, run `python -m scripts.cli headlines <date>`: it lists the reviewed notes of each series from the vault, asks which to include, then writes `issues/<date>/headlines.md` (series order, images in `issues/<date>/headlines_images/`; a Convert issue re-run keeps them). Commit and push. Individual articles can still be approved with `approve`. The Full Text Edition (`/issues/<date>/full/`) and Weekly headlines (`/issues/<date>/headlines/`) are always built for every issue that has `full.md` / `headlines.md` (no flag). A push to `main` triggers **Cloudflare's own build** (`cd site && npm ci && npm run build && cd .. && python3 scripts/check_site.py`, then `npx wrangler deploy`), which deploys the site to the Workers site; GitHub `deploy.yml` is manual-only. CI (`ci.yml`) runs tests, build and check. Actions does not produce the 公众号 / 知识星球 files; those are produced locally with `python -m scripts.cli render <id> --scene wechat|zsxq`.
4. 微信公众号: the Obsidian plugin **"Weixin MP Publisher"** generates the 公众号 format; the user reviews before publishing. Never auto-publish.
5. 知识星球: the Obsidian plugin **"Obsidian to Publish"** lays out the articles.

### Git workflow
- Commit directly to `main`. Do not create feature branches or pull requests. Commit messages are 10 words or fewer.

### Access
- The GitHub repo is **private**. The website is gated by **Cloudflare Access**, controlled by the user.

### Images
- Save **all article images** in `wechat_xinqiu_articles/attachments/` (inside the vault) so every output format can reference them.

### Done criteria
- Actions are only "working" after a green run on a sample issue.
