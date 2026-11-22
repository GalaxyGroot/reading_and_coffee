# Issue Pipeline and Reading Site Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A manual GitHub Action turns an issue date into `issues/<date>/` (cover, text-only Markdown, series folders); the Astro site shows issue covers and approved articles with a proper reader; a local command imports a series into the Obsidian vault.

**Architecture:** Python modules in `scripts/` (testable without network) do fetch, issue building and series matching; the workflow only calls them and commits `issues/<date>/`. The Astro site reads `issues/*/meta.json` + `cover.jpg` and approved `content/` only, never the raw article text.

**Tech Stack:** Python 3.13, PyMuPDF, PyYAML, pytest; Astro 5.14.1 (Node 20); GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-11-21-issue-pipeline-and-site-design.md` (extends `2026-11-21-magazine-reading-platform-design.md`).

## Global Constraints

- English-only content; no translation.
- Source PDF and `cover.jpg` URLs: `<base>/TE/2026/<date>/TE_<date>.pdf` and `<base>/TE/2026/<date>/cover.jpg`; `<base>` lives only in `config/source.yaml` as `source_base_url`.
- Workflow input is `issue_date` (`YYYY-MM-DD`) only; https only; download limits 300 MB and 600 s as today; no secrets in the conversion workflow.
- Raw output lives in `issues/<date>/`; the site must never render `issues/<date>/articles` or `series/` text. It renders `content/` (approved), each issue's `cover.jpg` and `meta.json`, and `issues/<date>/full.md` ONLY as the Full Text Edition page when the build env var `SITE_FULL_EDITION=true` (default off; `dist` must contain no `/issues/*/full/` pages otherwise). No PDF or Markdown download links.
- No downloadable PDF or EPUB on the site. Pages keep `<meta name="robots" content="noindex, nofollow">`.
- Reader CSS/JS: owner decision 2026-11-21 (option B): copy and adapt `styles.css` and `site.js` from the reference repo (local copy at `D:/02-AITools/magazine_wechat_xinqiu/economist-zh-archive-main/site/assets/`). That repo has no license file; the owner accepts the risk. Do NOT copy its images (`editorial-hero.png`, `og-cover.png`) or its page templates/build code. Every copied file keeps a header comment crediting the source, and `NOTICE.md` records it.
- Commit messages: 10 words or fewer, one line. Tests run with `python -m pytest -q`; keep output warning-free.
- Article id stays `<issue-date>/<slug>`; images stay `<issue_date>_<slug>-p<pno>-<n>.png`.

## Review Focus

1. Cover file that is missing, not a JPEG, or an HTML error page: the run fails with a clear message and writes nothing (Task 1, Task 2).
2. A date with no source folder (404): fails fast naming the date, no partial `issues/<date>/` left (Task 2).
3. Series matcher hitting nothing or a stub: empty series folder is reported, not silently created (Task 1).
4. Re-running a date: overwrites cleanly, no duplicate or stale files (Task 1).
5. Site build with an issue that has a cover but zero approved articles, and with zero issues: builds, shows a clear empty state (Task 4).

---

### Task 1: Issue builder and series config

**Files:**
- Create: `scripts/issue.py`, `config/series.yaml`, `tests/test_issue.py`
- Modify: `scripts/cli.py` (add `issue` subcommand), `docs/index.md`

**Interfaces:**
- Consumes: `scripts.pdf_to_md.convert_pdf(pdf_path, out_dir, issue_date)` and the `Article` dataclass.
- Produces:
  - `class IssueError(Exception)`.
  - `@dataclass Series(slug: str, name: str, titles: list[str], title_prefixes: list[str], exclude_titles: list[str])`.
  - `load_series(path: Path) -> list[Series]`.
  - `match_series(title: str, series: list[Series]) -> list[str]` (slugs; case-insensitive exact title, or prefix; excluded titles never match).
  - `build_issue(pdf_path: Path, cover_path: Path, issue_date: str, out_root: Path, series_path: Path) -> IssueResult` where `IssueResult(article_count: int, series_counts: dict[str, int])`. Validates `cover_path` starts with bytes `FF D8 FF` else `IssueError`. Builds into a temp dir then replaces `out_root/<issue_date>/` so a failure leaves nothing behind. Writes `cover.jpg`, `meta.json` (`issue_date`, `article_count`, `generated_at` ISO UTC, `source: {pdf_sha256, cover_sha256}`, `series: {slug: [article slugs]}`), `articles/<slug>.md`, `articles/attachments/*`, `full.md` (front matter-free text of all articles in order, each under `## <title>`), `series/<slug>/<slug>.md` copies (images referenced as in the article).
  - CLI: `python -m scripts.cli issue <pdf> --cover <jpg> --issue-date YYYY-MM-DD [--out-root issues] [--series config/series.yaml]`; prints one line per series with its count and a warning line `series <slug>: 0 articles matched` when empty; exit 1 on `IssueError`.
  - `config/series.yaml` first entry: slug `the-world-this-week`, name `The world this week`, titles `["Politics", "Business"]`, title_prefixes `["The world this week"]`, exclude_titles `["KAL's cartoon", "KAL’s cartoon"]`.

- [ ] **Step 1: Write failing tests** in `tests/test_issue.py` using the synthetic PDF fixtures from `tests/conftest.py`: `test_match_series_exact_prefix_and_exclude`, `test_build_issue_writes_expected_layout`, `test_meta_json_fields_and_hashes`, `test_cover_must_be_jpeg` (HTML bytes rejected, nothing written), `test_failure_leaves_no_partial_issue_dir`, `test_rerun_replaces_without_stale_files`, `test_empty_series_reported_with_zero_count`, `test_series_copies_match_articles`.
- [ ] **Step 2: Run** `python -m pytest tests/test_issue.py -q` → FAIL (module missing).
- [ ] **Step 3: Implement** `scripts/issue.py` and the `issue` subcommand; matching is by title (the PDF's slugs and sections vary).
- [ ] **Step 4: Run** the new tests and the full suite → PASS.
- [ ] **Step 5: Real check:** run the command on `input/TE_2026-11-14.pdf` with `--cover` set to a downloaded `cover.jpg` (fetch it from the source folder into git-ignored `input/`); report article count and series counts in your report (expect "Politics" and "Business" digests matched).
- [ ] **Step 6: Commit** `feat: build issue folders with series`.

### Task 2: Source fetch and the convert workflow

**Files:**
- Create: `config/source.yaml`, `scripts/source.py`, `tests/test_source.py`
- Modify: `scripts/cli.py` (add `fetch`), `.github/workflows/convert-issue.yml`, `docs/deploy.md`

**Interfaces:**
- Consumes: `build_issue` / the `issue` subcommand (Task 1).
- Produces:
  - `config/source.yaml`: `source_base_url: https://raw.githubusercontent.com/Monkfishare/The_Economist/main` (the only place the repo name appears).
  - `class SourceError(Exception)`.
  - `source_urls(issue_date: str, base_url: str) -> tuple[str, str]` (pdf url, cover url); validates the date format and that the base is https.
  - `fetch_issue(issue_date: str, dest_dir: Path, base_url: str, opener=urllib.request.urlopen, max_bytes: int = 300_000_000, timeout: int = 600) -> tuple[Path, Path]` downloading `TE_<date>.pdf` and `cover.jpg` into `dest_dir`; `SourceError` naming the date on HTTP 404; enforces https-only (including redirects) and the size cap; verifies the PDF starts with `%PDF-`.
  - CLI: `python -m scripts.cli fetch --issue-date D --out-dir DIR [--source config/source.yaml]`.
  - Workflow: `workflow_dispatch` input `issue_date` only; validate the date inside the workflow via env var (never `${{ inputs.* }}` inside `run:`); steps: checkout, setup python 3.13, install, `fetch`, `issue`, then commit only `issues/<date>/` to `main` with message `data: add issue <date>` using `permissions: contents: write` on this workflow only, `timeout-minutes: 20`, no secrets; if nothing changed, exit 0 without a commit. Also upload the issue folder as an artifact for 7 days.

- [ ] **Step 1: Write failing tests** (fake `opener`, no network): `test_source_urls_exact_values` (assert both URLs for `2026-11-14`), `test_bad_date_rejected`, `test_non_https_base_rejected`, `test_404_names_the_date`, `test_pdf_magic_checked`, `test_size_cap_enforced`, `test_redirect_to_http_rejected`.
- [ ] **Step 2–4:** run FAIL, implement, run PASS (full suite).
- [ ] **Step 5:** Write the workflow; validate it parses and that no `${{ inputs.` appears inside a `run:` block (add a test `test_workflow_has_no_inputs_in_run` that parses the YAML). Update `docs/deploy.md` (how to run it, that it commits to `main`, that Cloudflare's build deploys, that `deploy.yml` is not triggered by that commit).
- [ ] **Step 6: Commit** `feat: fetch source PDF and cover, workflow`.

### Task 3: Import a series into the vault

**Files:**
- Modify: `scripts/cli.py`, `tests/test_cli.py`, `docs/usage.md`

**Interfaces:**
- Consumes: `issues/<date>/series/<slug>/*.md` with the article front matter written by Task 1.
- Produces: `python -m scripts.cli run --from-dir issues/<date>/series/<slug> --issue-date D [same flags]`; `pdf` becomes optional and mutually exclusive with `--from-dir`; with `--from-dir` the PDF conversion step is skipped and the articles are read from that folder (images from `issues/<date>/articles/attachments/`); the rest (selection flags, analysis, vault notes, `approve`) behaves exactly as today.

- [ ] **Step 1: Write failing tests** (temp dirs, fake client): `test_run_from_dir_writes_vault_notes`, `test_from_dir_and_pdf_are_mutually_exclusive`, `test_from_dir_missing_folder_clear_error`, `test_from_dir_copies_referenced_images`, `test_from_dir_rerun_idempotent`.
- [ ] **Step 2–4:** FAIL, implement, PASS (full suite).
- [ ] **Step 5: Commit** `feat: import series folders into vault`.

### Task 4: Site data layer and pages

**Files:**
- Create: `site/src/pages/issues/[date].astro`, `site/src/lib/issues.ts` (loader), extend `site/src/content.config.ts`
- Modify: `site/src/pages/index.astro`, `site/src/pages/[...id].astro`, `site/src/layout.astro`, `scripts/check_site.py`, `tests/test_check_site.py`, `site/README.md`

**Interfaces:**
- Consumes: `issues/*/meta.json` and `issues/*/cover.jpg`; approved `content/<date>/<slug>/index.md`.
- Produces: routes `/` (issues newest first, cover thumbnails, article counts of *approved* articles only), `/issues/<date>/` (cover, links to both editions, approved articles grouped by section, empty state when none), `/issues/<date>/headlines/` (Weekly headlines: approved series articles from `content/` whose title matches a series in `config/series.yaml`, each with its takeaways from `analysis.json` and a link to the article; empty state when none), `/issues/<date>/full/` (Full Text Edition rendered from `issues/<date>/full.md` with table of contents, built ONLY when env `SITE_FULL_EDITION` is `true`; the issue page shows the link only in that case), `/<date>/<slug>/` (reader, existing URL); cover images emitted to `/issues/<date>/cover.jpg` in the build; `sitemap.xml`; required page hooks for Task 5: `data-reader` on the article container, `data-toc` on the table of contents `<nav>` (links to heading ids), `data-theme-toggle` and `data-font="up|down"` buttons, `data-progress` bar element, `data-back-to-top`.
- `check_site.py` extended (`--full-edition` flag mirrors the env var): every listed issue's cover exists in `dist`; no `issues/<date>/articles` or `series/` text reachable in `dist`; no `dist/issues/*/full/` unless the flag is given (and then every issue with a `full.md` has one); no PDF or `.md` download files in `dist`; no duplicate `<title>`; internal links resolve; no literal `---` front matter or `undefined` in pages; exit non-zero with messages.

- [ ] **Step 1: Write failing tests** for the new `check_site.py` logic on temp dist dirs: `test_raw_issue_text_must_not_be_published`, `test_missing_cover_flagged`, `test_duplicate_title_flagged`, `test_broken_internal_link_flagged`, `test_full_edition_absent_by_default`, `test_full_edition_present_when_flag_given`, `test_download_files_flagged`.
- [ ] **Step 2–3:** FAIL, then implement the checks.
- [ ] **Step 4:** Implement the loader and pages. Add a committed sample issue `issues/2026-01-03/` (`cover.jpg` small generated image, `meta.json`) next to the existing sample article so the build always has content; zero-issue and zero-approved states render a clear message.
- [ ] **Step 5:** `npm ci && npm run build` in `site/`, then `python scripts/check_site.py`; both succeed; record output.
- [ ] **Step 6: Commit** `feat: issue pages and reader data layer`.

### Task 5: Reader experience, CSS and JS

**Files:**
- Create: `site/public/site.css`, `site/public/site.js` (or Astro-bundled equivalents)
- Modify: `site/src/layout.astro`, `site/src/pages/index.astro`, `site/src/pages/issues/[date].astro`, `site/src/pages/[...id].astro` (markup only)

**Interfaces:**
- Consumes: the data hooks from Task 4.
- Produces: light and dark themes (persisted in `localStorage`, default follows `prefers-color-scheme`, no flash on load); font-size control (steps of 0.05, range 0.9–1.2, persisted); reading-progress bar; table of contents generated from `h2`/`h3` with the current section highlighted; back-to-top button; responsive cover grid; comfortable reading measure (about 65–75 characters); `prefers-reduced-motion` respected; keyboard-focusable controls with visible focus; contrast meeting WCAG AA in both themes; per-page `<title>`, description, canonical, Open Graph tags.

- [ ] **Step 1:** Start from the reference repo's `styles.css` and `site.js` (copy into `site/public/`, adapt): translate or remove Chinese text and selectors for features we do not have, drop references to its image assets and hero section, rename classes to match our markup (our hooks already use its `data-*` names: `data-theme-toggle`, `data-font`, `data-progress`, `data-back-to-top`, `data-reader`, `data-toc`), keep JS dependency-free, add a header comment crediting the source in each file, and create `NOTICE.md` in the repo root stating which files were adapted from where, that the source repo has no license file, and that the owner accepted this on 2026-11-21. Add anything our pages need that the reference lacks (cover grid, headlines list, empty states).
- [ ] **Step 2:** Add a Python test `tests/test_site_assets.py` asserting the hooks exist in the built HTML for the sample article (`data-reader`, `data-toc`, `data-theme-toggle`, both `data-font` buttons, `data-progress`) and that `site.css`/`site.js` are referenced and present in `dist`.
- [ ] **Step 3:** Build, run `check_site.py` and the new test; take a headless-browser screenshot of the home, issue and reader pages at desktop and mobile widths if a browser tool is available, otherwise note it as "visual check pending user".
- [ ] **Step 4: Commit** `feat: reader styles and scripts`.

### Task 6: Mind tree PNG

**Files:**
- Create: `scripts/mindtree.py`, `tests/test_mindtree.py`
- Modify: `scripts/render.py` (Mind Tree section), `scripts/cli.py` (`run` writes the PNG, `render`/`approve` carry it), `pyproject.toml` (add `matplotlib`), `docs/usage.md`

**Interfaces:**
- Consumes: the analysis `mind_tree` (`{label, children[]}`, depth <= 4, long English sentence labels up to ~200 characters).
- Produces: `render_mindtree(tree: dict, title: str, out_path: Path) -> Path` drawing a left-to-right tree with matplotlib (Agg backend, no display): central rounded root box at the left, curved Bezier branches, one colour per top-level branch inherited by its descendants, nodes as text with a coloured underline (the style of the owner's example image: root box, coloured smooth branches, level-1 labels bold), labels wrapped to about 38 characters per line, canvas size computed from the node and line counts (no overlapping text), 200 dpi PNG with white background, deterministic output for identical input. `mindtree_filename(issue_date: str, slug: str) -> str` returns `<issue_date>_<slug>-mindtree.png`. `run` writes the PNG to `<vault>/attachments/<filename>` (same same-name-different-bytes protection as other images) and the vault note's Mind Tree section shows `![[attachments/<filename>]]` ABOVE the existing nested bullet list (the list stays for text search and accessibility); the wechat and zsxq scenes show `![](attachments/<filename>)` above the list; `approve` copies the PNG because it is an embedded image; the Astro site shows it through the existing wiki-image plugin.

- [ ] **Step 1: Write failing tests**: `test_png_is_written_and_valid` (PNG magic, width > height * 0.8, size > 20 KB), `test_deterministic_for_same_input` (bytes equal), `test_long_labels_wrapped_no_overflow` (wrapped lines <= 40 chars; assert via a helper `wrap_label`), `test_branch_colors_inherited` (helper `assign_colors(tree)` gives all descendants of a top-level branch the same colour, different branches different colours), `test_single_node_tree_ok`, `test_filename_format`, `test_render_note_embeds_image_above_bullets` (vault scene `![[attachments/..-mindtree.png]]` before the first `- ` bullet of the Mind Tree section; wechat/zsxq standard link), `test_run_writes_mindtree_png_to_vault_attachments`, `test_rerun_does_not_rewrite_identical_png`.
- [ ] **Step 2-4:** FAIL, implement, PASS (full suite).
- [ ] **Step 5: Real check:** render the PNG for the two real analyses in the owner's vault (`politics.analysis.json`, `business.analysis.json` under `D:/PersonalNotes/ProjectsNotes/wechat_xinqiu_articles/2026-11-14/`) into `work/mindtree-check/` (NOT the vault), open the PNGs with the Read tool to inspect them visually, and fix overlap or unreadable text; report what you saw.
- [ ] **Step 6: Commit** `feat: mind tree PNG for notes`.

### Task 7: Docs and agent rules

**Files:**
- Modify: `AGENT.md` (and its copy `D:/02-AITools/magazine_wechat_xinqiu/AGENT.md`), `docs/usage.md`, `docs/index.md`, `spec/README.md`, `docs/experience_library/` (one entry if a real problem occurred)

- [ ] **Step 1:** Update `AGENT.md` section 3 (pipeline: issue Action, `issues/` raw storage, series import, site shows only approved content) and `docs/usage.md` (run the workflow, `git pull`, `run --from-dir`, review, `approve`, push). Keep each addition short.
- [ ] **Step 2:** Link every new file in `docs/index.md`; update `spec/README.md` release criteria (Action produces an issue folder, site shows cover and approved articles).
- [ ] **Step 3: Commit** `docs: issue pipeline and site usage`.

### Task 8: Analysis-only notes and boxed mind tree leaves

**Files:** Modify `scripts/mindtree.py`, `scripts/render.py`, `scripts/cli.py` (if it reads sections), `tests/test_mindtree.py`, `tests/test_render.py`, `tests/test_cli.py` and any test that asserts an Original Text section or the bullet outline; docs (`AGENT.md`, `docs/usage.md`, `docs/publishing.md`, `site/README.md`).

**Interfaces:** `render_mindtree` keeps its signature; leaf nodes are drawn as rounded boxes (fill = a light tint of the branch colour, border = the branch colour, text dark, same wrapping and no-overlap guarantees as today). `render_note` (all scenes) outputs the sections Takeaways, Key Points, Background, Mind Tree (only the image line: `![[attachments/<file>]]` in the vault scene, `![](attachments/<file>)` in wechat/zsxq), Questions. No Original Text section and no nested bullet list. When no PNG exists (render failed) the Mind Tree section is omitted with no empty heading.

- [ ] **Step 1:** Tests first: `test_leaf_boxes_drawn` (rendered PNG differs from the no-box rendering and a helper `leaf_nodes(tree)` returns exactly the nodes without children), `test_note_has_no_original_text_section`, `test_mind_tree_section_is_image_only` (no `- ` bullets between the Mind Tree heading and the next heading), `test_mind_tree_section_omitted_without_png`, scenes wechat/zsxq likewise, `scene_from_note` still works on notes in the new format and on older notes that still have an Original Text section (it must not crash; leave such old sections untouched).
- [ ] **Step 2-4:** FAIL, implement, PASS (full suite).
- [ ] **Step 5:** Real check offline: re-render the PNGs for the real Politics and Business analyses into `work/mindtree-check/` and open them with the Read tool; boxes must not overlap or clip; iterate until clean. Do NOT write into the owner's vault.
- [ ] **Step 6:** Update docs to the new note format; commit with a one-line message of 10 words or fewer.
