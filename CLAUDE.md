# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

`AGENT.md` holds the product goal, repo layout rules and the full pipeline description; read it first and do not duplicate it here. The notes below are what is not obvious from it.

## Commands

```bash
pip install -e .                       # Python 3.11+ (3.13 in CI): pymupdf, pyyaml, jinja2, matplotlib, pytest
python -m pytest -q                    # all Python tests
python -m pytest tests/test_review_text.py::test_join_paragraphs_fixes_full_text_without_the_pdf -q   # one test
python -m scripts.check_text issues/<date>      # the text check CI runs on every issue folder
cd site && npm ci && npm run build && npm test  # static site -> site/dist (plain Node, markdown-it)
python scripts/check_site.py                    # checks the built site
python -m scripts.cli <command>                 # run | convert | issue | fetch | approve | series | headlines | cover | review-text | render
```

Run everything from the repo root. `ci.yml` runs: check_text on every `issues/*/`, pytest, site build, `npm test`, `check_site.py`.

## Architecture

The weekly flow spans three places; a change often touches more than one:

1. **GitHub Action `convert-issue.yml`** (manual, runs only because the repo is private): `scripts.cli fetch` downloads the source PDF, `scripts.cli issue` builds `issues/<date>/` (articles, `full.md`, `series/`, `meta.json`), then `scripts.check_text` blocks the commit on broken text. The PDF is never committed (`*.pdf` is gitignored), so the PDF exists only inside the runner unless you fetch it yourself.
2. **Local steps** (owner's machine, AI key from an env var named in `config/ai.yaml`): `run --from-dir` writes AI notes into the Obsidian vault (outside this repo); `headlines` combines reviewed vault notes into `issues/<date>/headlines.md`; `review-text` is the local AI review of `full.md`.
3. **Cloudflare Workers Builds** on push to `main`: `cd site && npm ci && npm run build`, `check_site.py`, `wrangler deploy` of `site/dist`. The site (`site/build.mjs`, `site/lib/*`) reads only `issues/<date>/full.md` and `headlines.md` (plus `content/` for approved notes); raw `articles/` and `series/` are never published.

### Text repair: converter and rules (the part that spans many files)

`full.md` paragraphs split across lines by the PDF are repaired in two layers, with no AI in GitHub:

- `scripts/pdf_to_md.py` `continues(prev, nxt, rules)` decides whether two PDF paragraphs are one sentence. **Learned rules in `config/text_rules.json` decide first**, the built-in heuristic (`MIN_BROKEN`, `_DROP_CAP`, `_NOTE`) is the fallback.
- `scripts/text_rules.py` defines the rules file: `keep_exact`, `keep_next`, `join_next` (regexes tested against the next paragraph) and `join_pairs`, `keep_pairs` (`prev_tail`, `next_head`). `config/text_review.json` records reviewed cases.
- `scripts/review_text.py` is the local AI review: only suspect paragraphs plus their successor go to the AI. Its proposed regexes pass `vet_rule` (must start with `^`, match every covered case, not match any case with the opposite verdict, including `tests/fixtures/text_cases.json`), otherwise they fall back to exact pair rules. `join_paragraphs` fixes `full.md` in place without the PDF.
- `scripts/check_text.py` is the gate used by the Action and CI (tiny text, replacement characters, split sentences, ratio over `MAX_RATIO`). When the heuristic changes, update `tests/fixtures/text_cases.json`.

### Home RaC banner wallpapers

`.github/workflows/wallpapers.yml` runs daily (and by hand): `python -m scripts.cli wallpapers` (`scripts/wallpapers.py`) picks one random week of the last 12 months from the Bing Wallpaper Archive, shrinks its 7 images to 1920px and replaces `site/assets/wallpapers/` (+ `wallpapers.json` with title and copyright), then commits to `main`, which triggers the Cloudflare build. The build embeds the manifest in the home page (`data-wallpapers`); `site/assets/site.js` picks one at random per visit and fades it in over the default banner. The workflow adds a commit to `main` every day, so pull before pushing.

### Series

`config/series.yaml` defines "The world this week" and "Cover story". Cover-story titles cannot be detected from the PDF, so each issue's titles are listed under `issues:` (`scripts/series_edit.py`, `cli cover`). `cli series <date>` rebuilds `issues/<date>/series/` without the PDF.

## Local tools outside this repo

`D:\02-AITools\magazine_wechat_xinqiu` (not in git, do not move into the repo) holds numbered `.bat` files (`0_open_window.bat` .. `5_commit_push.bat`), the tkinter window `ui\gui.py` / `ui\gui_core.py` (its tests: `cd ui && python -m pytest -q`) and `docs\develop_log.md`. The UI bootstraps this repo onto `sys.path` and calls `scripts.*` directly, so renaming a function the UI imports (`scripts.cli`, `scripts.check_text`, `scripts.review_text`, `scripts.series_edit`, `scripts.headlines`, `scripts.issue`) breaks it.

## Gotchas

- Commit straight to `main`, commit message at most 10 words, no body (long messages broke pushes).
- `.bat` files must be ASCII with CRLF; `chcp` and `for /f ('cmd')` swallow redirected stdin.
- The repo is private but the deployed site is public and shows full text.
- Never commit keys, `config/ai.yaml` content with secrets, `.env*`, or PDFs (`scripts/check_private.py` enforces this).
