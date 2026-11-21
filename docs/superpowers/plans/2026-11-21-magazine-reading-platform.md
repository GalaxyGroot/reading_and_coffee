# Magazine Reading Platform Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn Economist 2026 issue PDFs into reviewed, English-only article records with AI analysis, released to a Cloudflare site, 公众号 notes and 知识星球 notes from one source.

**Architecture:** Python pipeline in `scripts/`: (1) PyMuPDF splits a PDF into per-article Markdown with no AI; (2) a configurable AI client produces schema-validated analysis JSON locally; (3) Jinja2 templates in `scenes/` render vault notes. Approved articles are copied into `content/` of this repo; GitHub Actions builds an Astro static site and deploys it to Cloudflare Pages.

**Tech Stack:** Python 3.13, PyMuPDF, PyYAML, jsonschema, Jinja2, pytest; Astro; GitHub Actions; Cloudflare Pages (wrangler).

**Spec:** `docs/superpowers/specs/2026-11-21-magazine-reading-platform-design.md` (copy into this repo in Task 1). Project rules: `AGENT.md`.

## Global Constraints

- English-only content; no Chinese translation.
- Stage 1 (PDF -> Markdown) uses PyMuPDF only: no AI, no tokens, no secrets.
- AI settings in `config/ai.yaml`: `provider` (`openai_compatible` | `anthropic`), `base_url`, `model`, `api_key_env`. Keys only from environment variables; never committed.
- Analysis JSON fields: `takeaways[]`, `key_points[]`, `background[]`, `mind_tree` (nested), `questions[]`.
- Vault review stage: `D:\PersonalNotes\ProjectsNotes\wechat_xinqiu_articles\`; all images in `wechat_xinqiu_articles/attachments/`.
- Release repo `GalaxyGroot/reading_and_coffee`, branch `main`, private; approved articles live in `content/<issue-date>/<slug>/`. Article ID = `<issue-date>/<slug>`.
- Site gated by Cloudflare Access (user configures); repo visibility set by user.
- No auto-publish to 公众号 or 知识星球; human review first.
- New files must be linked in `docs/index.md`; fixed bugs recorded in `docs/experience_library/` with a recurrence rule; `assets/README.md` kept current.
- "Actions working" = a green run on a sample issue.

## Review Focus

1. Scanned or image-only PDF pages (no text layer): converter reports the page as skipped, does not emit empty articles.
2. Two-column pages and sidebars/ads/page furniture: reading order preserved; headers, footers and page numbers excluded from article text.
3. Model returns invalid, truncated, or non-JSON output: retried then the article is flagged, never written as partial analysis.
4. Missing API key env var or malformed `config/ai.yaml`: fails fast with a message naming the missing variable; key value never logged.
5. Re-running on an issue: no duplicated articles, cached analysis is reused (no repeat token spend), and approved `content/` is not overwritten without `--force`.

---

### Task 1: Repo scaffold and docs

**Files:**
- Create: `AGENT.md` (copy from `D:\02-AITools\magazine_wechat_xinqiu\AGENT.md`), `docs/superpowers/specs/2026-11-21-magazine-reading-platform-design.md` (copy), `docs/index.md`, `docs/experience_library/README.md`, `spec/README.md` (current version `0.1.0`, release criteria), `assets/README.md`, `scenes/README.md`, `scripts/__init__.py`, `tests/__init__.py`, `pyproject.toml`, `.gitignore`, `config/ai.example.yaml`
- Modify: `README.md`

**Interfaces:**
- Produces: package `scripts` importable; `pytest` runs from repo root; `.gitignore` excludes `input/`, `work/`, `.env`, `config/ai.yaml`, `node_modules/`.

- [ ] **Step 1: Copy AGENT.md and the design doc into the repo; create the folder skeleton from AGENT.md section 2, each with a README stating its purpose.**
- [ ] **Step 2: Write `pyproject.toml` with deps `pymupdf`, `pyyaml`, `jsonschema`, `jinja2`, `pytest`; `docs/index.md` linking every file created so far; `spec/README.md` with release criteria (sample issue converts, analysis validates, green Actions run, site loads behind Access).**
- [ ] **Step 3: Verify.** Run `python -m pytest -q` → "no tests ran" exit 5 is acceptable; `python -c "import fitz, yaml, jsonschema, jinja2"` → no error.
- [ ] **Step 4: Commit** `chore: scaffold repo structure and docs`.

### Task 2: Stage 1, PDF to article Markdown

**Files:**
- Create: `scripts/pdf_to_md.py`, `tests/test_pdf_to_md.py`, `tests/conftest.py`

**Interfaces:**
- Produces: `convert_pdf(pdf_path: Path, out_dir: Path, issue_date: str) -> list[Article]` where `Article` is a dataclass `(id: str, title: str, section: str, path: Path, images: list[Path], skipped_pages: list[int])`. Writes `out_dir/<slug>.md` with YAML front matter `title, section, issue_date, id, source` and images under `out_dir/attachments/`. `slugify(title: str) -> str`.

- [ ] **Step 1: Write failing tests** in `tests/test_pdf_to_md.py` using a fixture in `conftest.py` that builds a small synthetic PDF with PyMuPDF (two articles, two columns, a repeated footer, one image-only page): `test_splits_two_articles`, `test_front_matter_has_id_and_issue_date`, `test_footer_and_page_numbers_excluded`, `test_two_column_reading_order`, `test_image_only_page_reported_skipped`, `test_rerun_does_not_duplicate_articles`.
- [ ] **Step 2: Run** `python -m pytest tests/test_pdf_to_md.py -v` → FAIL (module missing).
- [ ] **Step 3: Implement `convert_pdf` and `slugify`.** Use `page.get_text("dict")` block/font-size info: largest-font block starts a new article, blocks repeated across >50% of pages are furniture, sort blocks by column then y.
- [ ] **Step 4: Run tests** → PASS.
- [ ] **Step 5: Manual check on a real issue.** Download one 2026 PDF from `Monkfishare/The_Economist` into `input/` (git-ignored), run the converter, open 3 articles and note splitting problems in `docs/experience_library/pdf-splitting.md`; adjust heuristics until the three read correctly.
- [ ] **Step 6: Commit** `feat: PDF to article markdown converter`.

### Task 3: Analysis schema and validator

**Files:**
- Create: `spec/analysis.schema.json`, `scripts/analysis_schema.py`, `tests/test_analysis_schema.py`

**Interfaces:**
- Produces: `validate_analysis(data: dict) -> None` raising `AnalysisInvalid(message: str)`. Required: `takeaways` (3–5 strings), `key_points`, `background`, `questions` (arrays of non-empty strings), `mind_tree` (object `{label: str, children: [node...]}` recursive, max depth 4).

- [ ] **Step 1: Write failing tests:** `test_valid_sample_passes`, `test_missing_field_rejected`, `test_empty_string_rejected`, `test_mind_tree_too_deep_rejected`, `test_takeaways_out_of_range_rejected`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** with `jsonschema`. **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: analysis JSON schema and validator`.

### Task 4: AI config and analysis client

**Files:**
- Create: `scripts/ai_config.py`, `scripts/analyze.py`, `scripts/prompts/analysis.md`, `tests/test_ai_config.py`, `tests/test_analyze.py`

**Interfaces:**
- Consumes: `validate_analysis` (Task 3).
- Produces: `load_ai_config(path: Path) -> AIConfig` `(provider, base_url, model, api_key: str)` raising `ConfigError` naming the missing env var; `analyze_article(md_path: Path, cfg: AIConfig, client: ModelClient, retries: int = 2) -> dict` writing `<article>.analysis.json` next to the Markdown and returning it; `ModelClient` is a Protocol `complete(prompt: str) -> str` with `OpenAICompatibleClient` and `AnthropicClient` implementations using plain HTTPS (`urllib`) to avoid extra SDKs.

- [ ] **Step 1: Write failing tests with a fake `ModelClient`:** `test_missing_env_var_names_variable_not_value`, `test_valid_response_writes_analysis_json`, `test_invalid_json_retried_then_flagged` (raises `AnalysisFailed`, no file written), `test_fenced_json_is_extracted`, `test_cached_analysis_skips_client_call`, `test_force_reanalyzes`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** config loading, prompt building from `prompts/analysis.md` (instructs English-only output, JSON only, schema fields), fence stripping, retry loop, cache check.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Live check.** User creates `config/ai.yaml` from `ai.example.yaml`; run `python -m scripts.analyze <one article.md>`; read the output for quality and record prompt notes in `docs/experience_library/`.
- [ ] **Step 6: Commit** `feat: configurable AI analysis client`.

### Task 5: Render templates for vault notes

**Files:**
- Create: `scripts/render.py`, `scenes/article.md.j2`, `tests/test_render.py`

**Interfaces:**
- Consumes: article Markdown + analysis dict.
- Produces: `render_note(article_md: str, front_matter: dict, analysis: dict, scene: str = "vault") -> str`; mind tree rendered as nested bullet list; images referenced as `![[attachments/<file>]]` for the vault scene. Section order: takeaways, background, original text, mind tree, questions.

- [ ] **Step 1: Write failing tests:** `test_sections_in_order`, `test_mind_tree_nested_bullets`, `test_special_characters_in_title_escaped_in_front_matter`, `test_images_point_to_attachments`.
- [ ] **Step 2–4: Run FAIL, implement with Jinja2, run PASS. Step 5: Commit** `feat: render article notes from templates`.

### Task 6: Pipeline CLI and approve step

**Files:**
- Create: `scripts/cli.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `convert_pdf`, `analyze_article`, `render_note`.
- Produces: `python -m scripts.cli run <pdf> --issue-date YYYY-MM-DD [--vault PATH]` (convert, analyze, render into vault, copy images to `<vault>/attachments/`); `python -m scripts.cli approve <article-id> [--vault PATH] [--force]` copies the reviewed note, analysis JSON and images into `content/<issue-date>/<slug>/`, refusing to overwrite without `--force`; exits non-zero on any failure.

- [ ] **Step 1: Write failing tests** (temp vault and temp repo): `test_run_writes_note_and_attachments`, `test_approve_copies_into_content`, `test_approve_refuses_overwrite_without_force`, `test_run_twice_is_idempotent`, `test_unapproved_article_never_in_content`.
- [ ] **Step 2–4: FAIL, implement, PASS. Step 5: Commit** `feat: pipeline CLI with review and approve`.

### Task 7: Astro website

**Files:**
- Create: `site/` (Astro project: `package.json`, `astro.config.mjs`, `src/pages/index.astro`, `src/pages/[...id].astro`, `src/content/config.ts`), `site/README.md`

**Interfaces:**
- Consumes: `content/<issue-date>/<slug>/` (note Markdown + `analysis.json`).
- Produces: static build (`npm run build` → `site/dist`) with an issue index and one page per article showing the same section order as the vault note.

- [ ] **Step 1:** Add a fixture article under `content/` (from Task 2/6 output) and a build check script `scripts/check_site.py` asserting `site/dist/<id>/index.html` exists and contains the takeaways heading.
- [ ] **Step 2:** Run `npm run build` in `site/` → expect failure before pages exist; implement pages; rebuild → success; run `python scripts/check_site.py` → exit 0.
- [ ] **Step 3: Commit** `feat: Astro reading site`.

### Task 8: GitHub Actions and Cloudflare Pages

**Files:**
- Create: `.github/workflows/ci.yml`, `.github/workflows/deploy.yml`, `.github/workflows/convert-issue.yml`, `docs/deploy.md`

**Interfaces:**
- Produces: `ci.yml` (on PR/push: install, `pytest`); `deploy.yml` (on push to `main`: build site, deploy with `cloudflare/wrangler-action` using secrets `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`); `convert-issue.yml` (manual dispatch with a PDF URL and issue date: runs stage 1 only, uploads Markdown as an artifact, no secrets used).

- [ ] **Step 1:** Write the three workflows; `docs/deploy.md` lists the secrets the user must add and the Pages project name.
- [ ] **Step 2:** User adds the secrets and confirms the repo is Private. Push to a branch; confirm `ci.yml` is green.
- [ ] **Step 3:** Merge to `main`; confirm `deploy.yml` is green and the site loads behind Cloudflare Access. Run `convert-issue.yml` on a sample issue; confirm the artifact contains article Markdown.
- [ ] **Step 4:** Record any failures and fixes in `docs/experience_library/actions.md`. **Commit** `ci: tests, deploy and convert workflows`.

### Task 9: 公众号 and 知识星球 scenes

**Files:**
- Create: `scenes/wechat.md.j2`, `scenes/zsxq.md.j2`, `docs/publishing.md`; Modify: `scripts/render.py` (scene parameter), `tests/test_render.py`

**Interfaces:**
- Produces: `render_note(..., scene="wechat" | "zsxq")`; both keep images as vault-relative `attachments/` links and a plain-heading layout suited to the corresponding plugin. `docs/publishing.md` documents the manual steps with Weixin MP Publisher (review before publish) and Obsidian to Publish.

- [ ] **Step 1: Write failing tests:** `test_wechat_scene_has_no_obsidian_wikilinks`, `test_zsxq_scene_has_all_sections`, `test_unknown_scene_raises`.
- [ ] **Step 2–4: FAIL, implement, PASS.**
- [ ] **Step 5: Manual check.** Open one rendered note in each plugin, record layout problems and adjustments in `docs/experience_library/`.
- [ ] **Step 6: Commit** `feat: wechat and zsxq scenes`.

### Task 10: First milestone, one real issue end to end

**Files:**
- Create: `docs/milestone-1.md`

- [ ] **Step 1:** Run `cli run` on one real 2026 issue; review five articles in the vault; fix splitting or prompt issues found (each fix with a regression test and an experience-library entry).
- [ ] **Step 2:** `cli approve` the five articles; push; confirm Actions deploy is green and the five articles appear on the site.
- [ ] **Step 3:** Render the 公众号 and 知识星球 notes for one article and verify each in its plugin.
- [ ] **Step 4:** Update `docs/index.md` and `spec/README.md` with version `0.1.0` status against the release criteria. **Commit** `docs: milestone 1 results`.
