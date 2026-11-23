# Usage

## 0. Walkthrough: a new issue, end to end

1. GitHub > Actions > Convert issue > Run workflow on `main`, `issue_date` = `2026-11-14`. It commits `issues/2026-11-14/` (cover, articles, `full.md`, series folders) to `main`. `issues/` is raw storage; the site does not publish it as articles.
2. `git pull` to get the new folder.
3. Import one series into the vault (AI analysis runs here, locally). Scope it first:
   ```
   python -m scripts.cli run --from-dir issues/2026-11-14/series/the-world-this-week --issue-date 2026-11-14 --limit 3
   ```
   Use `--only SLUG` (repeatable) to pick articles and `--limit N` to cap the count.
4. Review the notes in Obsidian (`<vault>/2026-11-14/`). A note is analysis only: Takeaways, Key Points, Background, Mind Tree, Questions. Each note embeds its mind tree PNG (`<vault>/attachments/<date>_<slug>-mindtree.png`, drawn by `run`).
5. Optional: `python -m scripts.cli render 2026-11-14/<slug> --scene wechat` (or `zsxq`), then try the Obsidian plugins (see [publishing.md](publishing.md)).
6. `python -m scripts.cli approve 2026-11-14/<slug>`, then commit and push to `main`.
6b. Each issue's cover story: add its article titles under the `cover-story` series in `config/series.yaml` (key = issue date), run `python -m scripts.cli series <date>` (or Convert issue) to refresh `issues/<date>/series/`, then analyze `issues/<date>/series/cover-story` like any series. It appears in the `headlines` picker as its own group.
6c. Text check of the Full Text Edition: run `python -m scripts.cli review-text <date>` (needs the AI key and `input/TE_<date>.pdf`). The AI looks only at paragraphs that end mid-sentence, says which are sentences split by the PDF, and proposes rules. You confirm; the rules are saved to `config/text_rules.json` and the issue is rebuilt from the PDF. Commit `config/text_rules.json` with the issue. The Convert issue workflow applies the saved rules and `python -m scripts.check_text` blocks the commit if the text is still broken; no AI runs in GitHub.
7. On the site: the home page shows the issue cover, the issue page lists approved articles, and Weekly headlines shows `issues/<date>/headlines.md`. The Full Text Edition appears for every issue that has `issues/<date>/full.md` (see [deploy.md](deploy.md)).

Flags when redoing work: `--reanalyze` re-runs the model for the selected articles and does not touch notes. `--overwrite-notes` overwrites the selected articles' vault notes, analysis JSON and attachments, so any review edits in that note are lost. The mind tree PNG is written without `--overwrite-notes`, but an existing note only embeds it when `--overwrite-notes` is given.

## 1. Configure AI

Copy `config/ai.example.yaml` to `config/ai.yaml` and export the API key env var it names (see [ai-config.md](ai-config.md)).

## 2. Run the pipeline

```
python -m scripts.cli run input/issue.pdf --issue-date 2026-11-01
```

Options: `--vault PATH` (default `D:\PersonalNotes\ProjectsNotes\wechat_xinqiu_articles`), `--config PATH` (default `<repo>/config/ai.yaml`, independent of the current directory), `--work-dir PATH` (default `work/`, git-ignored), `--only SLUG` (repeatable), `--limit N`, `--min-chars N`, `--reanalyze`, `--overwrite-notes`.

A real issue has dozens of articles, so scope the run and check the cost first:

- `--only SLUG` (repeatable) analyzes and renders just those articles; `--limit N` caps the count.
- Articles whose body is shorter than `--min-chars` (default 800; `0` disables) are skipped and listed: they are contents-page stubs, not articles.
- Before any model call the command prints `N articles found, M to analyze (~M model calls), K skipped (reason)`. Cached analyses make no call, so M is an upper bound.
- Image-only pages with no text layer are reported as `skipped page N (no text layer)`. A PDF with no articles at all (for example a scanned one) exits 1.
- Credentials rejected by the model endpoint (HTTP 401/403) stop the whole run at once.

The PDF is split into `work/<issue-date>/`, each article is analyzed, and notes are written to `<vault>/<issue-date>/<slug>.md` with `<slug>.analysis.json` beside them and images in `<vault>/attachments/`. A failed article is reported on stderr and skipped; the command exits 1 at the end.

Re-running is safe: cached analyses are reused (no model calls, as long as the article text is unchanged) and existing vault notes are kept, so your review edits survive.

- `--reanalyze` re-runs the model for the selected articles. It does not touch vault notes.
- `--overwrite-notes` overwrites the selected articles' existing vault notes, analysis JSON and attachments. A reviewed note is never overwritten without it.
- Both apply only to the articles selected by `--only`/`--limit`/`--min-chars`; without `--only` that is every selected article. To refresh one article: `--only SLUG --reanalyze --overwrite-notes`.

Image files are named `<issue-date>_<slug>-p<page>-<n>.png` so issues never collide in the shared `attachments/` folder. If a same-named image with different bytes already exists in the vault, that article is reported as failed unless `--overwrite-notes` is given.

### Import a series from an issue folder

Issues built by the `issue` command (and pushed to the repo) carry per-series folders. To review one series without converting a PDF again:

```
git pull
python -m scripts.cli run --from-dir issues/2026-11-14/series/the-world-this-week --issue-date 2026-11-14
```

`--from-dir` replaces the `pdf` argument (give exactly one of them; both or neither is an error). All other options and behaviour are as above (`--only`, `--limit`, `--min-chars`, `--reanalyze`, `--overwrite-notes`, cache, vault layout). Images come from the series folder's own `attachments/`, falling back to `issues/<date>/articles/attachments/`; an article whose image is missing in both, or whose front matter `issue_date` differs from `--issue-date`, is reported as failed and skipped (exit 1 at the end). Nothing under `issues/` or `work/` is written. Then review in Obsidian and approve as below.

### Mind tree picture

`run` also draws the analysis `mind_tree` as a left-to-right PNG (coloured curved branches, one colour per top-level branch) and writes it to `<vault>/attachments/<issue-date>_<slug>-mindtree.png`. The note's Mind Tree section embeds it (`![[attachments/...]]`) as the only content of that section: notes contain no text outline and no Original Text section (the article text stays in `issues/<date>/articles/`). Every node of the tree is drawn in its own rounded box with its text inside (border in its branch colour, fill tinted by depth). If drawing fails the Mind Tree heading is omitted. The picture is deterministic for the same analysis. An existing identical file is left alone; a file of the same name with different content is an error unless `--overwrite-notes` is given. If the note already exists and is kept, only the PNG is written and one line tells you that `--overwrite-notes` is needed for the note to embed it. To refresh a picture and its note after `--reanalyze` or editing the tree, rerun with `--overwrite-notes` (this overwrites the note). If drawing fails for an article, a warning is printed, the note is written without the picture (and without the Mind Tree heading), and the run continues. `approve` copies the PNG with the other embedded images.

## 3. Review

Open the vault in Obsidian and edit the notes. Nothing is published yet.

## 4. Approve

```
python -m scripts.cli approve 2026-11-01/tea-and-sympathy
```

Copies the note (as `index.md`), `analysis.json` and referenced images into `content/<issue-date>/<slug>/`. Before copying it checks the note's front matter: valid YAML with non-empty string `title`, `section`, `issue_date` (quote it, `'2026-11-01'`) and `id`, and `id` equal to the approved id; otherwise nothing is copied. It refuses to overwrite an existing target unless `--force` is given. Only approved articles appear in `content/`.

Deploys happen when a push to `main` triggers Cloudflare's own build (`cd site && npm ci && npm run build && cd .. && python3 scripts/check_site.py`); GitHub `deploy.yml` is manual-only. See [deploy.md](deploy.md).
