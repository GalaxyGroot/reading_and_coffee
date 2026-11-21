# Magazine Reading Platform: Design

Date: 2026-11-21. Status: draft, awaiting approval.

## Intent
Help one reader (personal study) read The Economist faster and more deeply. Each article is published in Obsidian as the **English original plus AI analysis** that builds knowledge, critical thinking, and reading depth and breadth. Output is then laid out for 微信公众号 and 知识星球. **No Chinese translation.**

## Goals
- Turn an Economist 2026 issue PDF into one clean Markdown file per article, with images.
- For each article, produce: key takeaways, key points, background/related topics (breadth), a mind tree (claims -> evidence -> hidden assumptions), and rephrasing / critical-thinking questions.
- Write results into the Obsidian vault, ready for the Weixin MP Publisher plugin (公众号, reviewed before publish) and the Obsidian to Publish plugin (知识星球).

## Non-goals
- Translation into Chinese.
- Collecting reader input or replies (v1 is publish-only).
- Auto-publishing. A human always reviews first.
- Multi-user hosting or public distribution (personal study only).

## Anti-goals
- Spending tokens on PDF extraction.
- Committing API keys.
- Analysis that only summarizes and does not push the reader to think.

## Constraints
- Source: Economist 2026 PDFs from `Monkfishare/The_Economist`. Format reference for the Markdown output: `sorrow233/economist-zh-archive`.
- Vault output: `D:\PersonalNotes\ProjectsNotes\wechat_xinqiu_articles\`; all images in `wechat_xinqiu_articles/attachments/`.
- Stage 1 must run without any token or secret (PyMuPDF), so it works in GitHub Actions.
- AI settings are user-configured; keys come from environment variables only.
- Repo layout and doc rules are in `AGENT.md` (`spec/`, `assets/`, `docs/`, `scripts/`, `scenes/`; update `docs/index.md` for new files).

## Approaches considered
- **A. Scripted pipeline (chosen, refined by the user):** deterministic PDF->Markdown, then AI post-processing to JSON, then template rendering. Repeatable and testable; article splitting is the hard part.
- **B. Claude Code does it per session:** fast start, but manual, not repeatable, format drifts.
- **C. Obsidian-native (Templater + AI plugin):** little code, but does not solve PDF extraction.

The user chose A and asked that PDF conversion use PyMuPDF with no AI, and that AI be used only for analysis.

## Design
**Stage 1: PDF -> Markdown (no AI).** `scripts/pdf_to_md` uses PyMuPDF to detect article boundaries (headline, section, byline, two-column order), write `<issue>/<slug>.md` with front matter (title, section, issue date, source), and save images to `attachments/`. Runs locally or in GitHub Actions.

**Stage 2: Analysis (AI).** `scripts/analyze` reads each article Markdown and calls the configured model. It must return JSON that validates against a schema in `spec/`: `takeaways[]`, `key_points[]`, `background[]`, `mind_tree` (nested), `questions[]`. Invalid JSON is retried, then flagged. Results are cached next to the article so reruns cost nothing.

**AI configuration (my proposal).** `config/ai.yaml`: `provider` (`openai_compatible` | `anthropic`), `base_url`, `model`, `api_key_env` (name of the env var). Keys never live in the repo. Stage 2 runs locally for that reason.

**Stage 3: Render.** Templates in `scenes/` turn article Markdown + analysis JSON into the final vault note (English original, takeaways, background, mind tree, questions). Mind tree is emitted as nested Markdown/Mermaid so both plugins can lay it out.

**First milestone.** One issue, a few articles end to end, to prove article splitting and analysis quality before full issues.

## Release workflow and repo (added 2026-11-21)
- Release repo: `GalaxyGroot/reading_and_coffee` (local clone `github_personal/reading_and_coffee`, branch `main`).
- **Obsidian vault = review stage** (developer reviews each article). **Repo = release stage.** Only approved articles are copied from the vault into the repo's `content/`, keyed by a stable article ID (`<issue-date>/<slug>`). Nothing unreviewed is published.
- One approved record (Markdown + analysis JSON) feeds all three readers so they stay in sync: Cloudflare Pages website, 公众号 note, 知识星球 note.
- GitHub Actions (no secrets for AI): PDF->Markdown, build static site (my pick: Astro), deploy to Cloudflare Pages on push to `main`. AI analysis stays local; its JSON is committed with the article.
- "Done" for Actions means a green run on a sample issue.
- **Decided (user):** the GitHub repo is private for now, and the website sits behind Cloudflare Access, with the user controlling who is allowed in. The user will set repo visibility and Access policy themselves.

## Left to the builder
Exact splitting heuristics, JSON schema fields, prompt wording, Mermaid vs nested list for the mind tree, caching format, test fixtures.
