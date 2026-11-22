# Issue Pipeline and Reading Site: Design Addendum

Date: 2026-11-21. Status: approved in outline by the owner, awaiting approval of this write-up.
Extends `2026-11-21-magazine-reading-platform-design.md` (the base design still applies).

## Intent
Make an issue a first-class unit. A GitHub Action fetches the source PDF and cover for an issue, converts the PDF to text-only Markdown, and stores the result. The reading site shows each issue with its cover and the articles the owner has approved. Selected series (first: "The world this week") are prepared as a folder the owner imports into the Obsidian vault for analysis, review, and 公众号 / 知识星球 publishing.

## Goals
- One manual workflow run per issue, input = issue date only (`YYYY-MM-DD`).
- Per issue, stored in the repo: `cover.jpg`, text-only Markdown of every article, and per-series folders. (Text-only Markdown, but the issue's article images are kept as files under `articles/attachments/` and linked from the Markdown.)
- Site: home page listing issues (cover thumbnails), an issue page (cover, approved articles), a reader page with table of contents, font-size control, dark/light theme and a reading-progress bar, plus SEO basics (title, description, canonical, Open Graph, sitemap) and a build check for broken links and duplicate titles.
- Local command to bring a series from an issue into the vault and analyze it.
- Two reader editions per issue (added after owner review of the reference site): **Weekly headlines** (`/issues/<date>/headlines/`, the approved series articles with their AI analysis, the same notes made for 公众号 and 知识星球) and **Full Text Edition** (`/issues/<date>/full/`, the source Markdown `full.md` rendered in magazine order with table of contents and reader controls). The reference site renders Markdown into pages; it does not embed the PDF.

## Non-goals
- Downloadable PDF or EPUB on the site (owner decision: do not republish the source PDF).
- Scheduled weekly runs (later), any second PDF source, reader comments, translation.
- Running the AI in GitHub Actions (key stays local).

## Anti-goals
- Publishing unreviewed article text. Raw converted text must never be built into the site.
- Any key or secret in the Action. The Action needs none for conversion.

## Constraints
- Source PDF and `cover.jpg` come from the TE 2026 source repo at `TE/2026/<date>/TE_<date>.pdf` and `.../cover.jpg`. The base URL lives in one config constant, never typed into the workflow.
- Raw output lives in `issues/<date>/`, which the Astro site does not read as articles. The site renders only `content/` (approved) plus each issue's cover and metadata.
- The Action commits to `main` with `contents: write` only on that workflow. Pushes by the workflow token do not trigger other workflows; deployment relies on the owner's Cloudflare build reacting to any push to `main`.
- All earlier constraints hold: English-only, vault is the review stage, `approve` is the only path into `content/`, private repo, commit messages of 10 words or fewer.
- Site keeps `noindex` until the owner decides on Access / indexing.
- **Full Text Edition is off by default.** It is built only when both build settings `SITE_FULL_EDITION=true` and `SITE_FULL_EDITION_ACCESS=confirmed` are set (two-key guard). It contains the whole issue's unreviewed text, so the owner first puts a Cloudflare Access policy on the path `/issues/*/full/*` (headlines, covers and approved articles stay public), then turns the setting on. No Markdown or PDF download links are offered; if a Markdown download is added later it sits under the same path rule.

## Approaches considered
- **A. Action stores raw output in `issues/`, site renders only approved content (chosen).** Keeps the review gate; the cover and issue list still appear automatically.
- **B. Action output goes straight to `content/`.** Fastest, but publishes all ~75 unreviewed articles. Rejected.
- **C. Action output only as a workflow artifact.** No repo growth, but the site cannot show the cover and the owner must download by hand. Rejected.

## Design
**Workflow `convert-issue.yml` (changed).** Input: `issue_date`. Builds the two download URLs from the config constant, downloads the source PDF and `cover.jpg` (https only, size and time limits as today), validates the cover is a JPEG, runs stage 1, then writes `issues/<date>/`:
- `cover.jpg`
- `meta.json` (`issue_date`, `article_count`, `generated_at`, source file sha256s)
- `articles/<slug>.md` (all articles, front matter as today)
- `full.md` (all articles in order, text only, one file)
- `series/<series-slug>/<slug>.md` (copies of the articles that match each series in `config/series.yaml`)
It commits only `issues/<date>/`, with a message of 10 words or fewer, directly to `main`. Re-running a date overwrites that folder.

**Series config `config/series.yaml`.** Each series has a slug, a display name, and matchers on article title or section (first entry: `the-world-this-week`, matching the "Politics" and "Business" digests; the KAL cartoon is excluded). Matching is by title and section, because the PDF's slugs and sections vary.

**Local import.** `python -m scripts.cli run` gains a way to read articles from `issues/<date>/series/<slug>/` instead of converting a PDF, then analyzes and writes vault notes exactly as today (same `--only`, `--limit`, `--min-chars`, review and `approve` flow). The vault note and images keep today's layout.

**Site.** Home lists issues (newest first) with cover thumbnails. The issue page shows the cover, links to the two editions, and, per series and section, the approved articles as links; unapproved ones are not listed. Weekly headlines is the series view of approved articles with takeaways; Full Text Edition is a single reader page from `issues/<date>/full.md` (flag-gated). The reader page adds the table of contents, font-size control, dark/light theme and progress bar, built in Astro; the reader CSS and JS are adapted from the reference site's `styles.css` and `site.js` by the owner's decision (option B, 2026-11-21; that repo has no license file, so the owner accepts the risk and `NOTICE.md` credits the source), while its page templates, build code and images are not copied. A `check` step fails the build on duplicate titles, broken internal links, missing covers for listed issues, and unrendered front matter.

## Left to the builder
Exact visual design and CSS, the cover thumbnail size and format, how the cover is copied into the site build, the matcher syntax in `series.yaml`, the file names and test fixtures, the Action's git author name.

## Note format change (owner decision, 2026-11-21)
- Vault notes, the 公众号 / 知识星球 scene files and approved site articles no longer contain the **Original Text** section. A note is analysis only: Takeaways, Key Points, Background, Mind Tree, Questions. The source text stays available in `issues/<date>/articles/` and, behind the two-key guard, in the Full Text Edition.
- The **Mind Tree** section shows only the PNG. The nested text outline is no longer rendered into notes (the `mind_tree` JSON stays in `analysis.json` because the PNG is drawn from it).
- In the PNG **every node is drawn in its own box** (rounded rectangle with the text inside, border in the colour of its top-level branch, fill tinted by depth: stronger for level 2, lighter for level 3, lightest from level 4); the root keeps its grey title box.
- This also means approved articles on the site no longer republish the article text.

## Change (owner decision, 2026-11-22)
- The two-key guard is removed. The Full Text Edition is built for every issue with `issues/<date>/full.md`, and Weekly headlines for every issue with `issues/<date>/headlines.md`. Reading text uses Georgia.
