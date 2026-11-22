# Deploy: GitHub Actions and Cloudflare Workers

A push to `main` triggers **Cloudflare's own build**, which deploys the site. GitHub `deploy.yml` is a manual, backup path only. The site is deployed as a **Cloudflare Worker with static assets** (`wrangler.jsonc`, Worker name
`reading-and-coffee`), served at `https://reading-and-coffee.<account>.workers.dev`.

## Requirements

- The GitHub repository must be **Private**.
- Access control is **Cloudflare Access**, configured by you in the Cloudflare dashboard
  (Zero Trust > Access > Applications, protecting the `workers.dev` hostname). This repo does not configure it.
- **Decision recorded 2026-11-21:** the owner has the site publicly reachable (no Access) for now. While the only content is the committed invented sample article, that exposes nothing private. **Before approving any real Economist article into `content/`, put Access in front of the site** (or accept, as the owner, that the full text is public). The original design (spec) is private-with-Access; a public full-text site is a change to that design and is the owner's call.

## Cloudflare build (the deployer)

Cloudflare's Git integration (Workers Builds) builds and deploys on each push to `main`, including the data commits made by the Convert issue workflow. The Worker `reading-and-coffee` already exists (placeholder "Hello world"); the first build from `main` replaces it with the site.

- Build command: `cd site && npm ci && npm run build && cd .. && python3 scripts/check_site.py` (the check is stdlib-only Python). Because the commands are chained with `&&`, a missing `python3` in the Cloudflare build image makes the whole build fail and nothing deploys; if that happens, remove the `&& cd .. && python3 scripts/check_site.py` part and rely on `ci.yml`, which runs the same check on every push.
- Deploy command: `npx wrangler deploy`.
- Leave the build variables `SITE_FULL_EDITION` and `SITE_FULL_EDITION_ACCESS` **unset** (see Full Text Edition and Access).

## Manual backup deploy (`deploy.yml`)

`deploy.yml` runs only by hand (Actions > Deploy > Run workflow), so it is never red on a push. It needs two repository secrets, GitHub repo > Settings > Secrets and variables > Actions (names only): `CLOUDFLARE_API_TOKEN` (Workers Scripts: Edit for this account) and `CLOUDFLARE_ACCOUNT_ID`. It need not be green for the site to deploy.

## Workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `ci.yml` | pull request, push to any branch | `pip install -e .`, `python -m pytest -q`, `npm ci && npm run build` and `npm test` in `site/`, `python scripts/check_site.py`. No secrets. |
| `deploy.yml` | manual only (Actions > Deploy > Run workflow) | Build, check, then `wrangler deploy` (reads `wrangler.jsonc`, uploads `site/dist` to the `reading-and-coffee` Worker). Uses the two secrets. |
| `convert-issue.yml` | manual only, on `main` only | Input `issue_date` (YYYY-MM-DD). Fetches the PDF and cover from the source in `config/source.yaml` (https only, at most 300 MB, 10 minutes per read; the 20 minute job timeout is the real cap), runs `python -m scripts.cli issue`, uploads `issues/<date>` as an artifact for 7 days, then commits only `issues/<date>/` to `main` as `data: add issue <date>` (a rerun for the same date always produces a commit, because `generated_at` is rewritten each run). `permissions: contents: write` for this workflow only; runs are serialised (`concurrency: convert-issue`), the job runs only on `main` and only if the repository is private, and it does `git pull --rebase origin main` before pushing; no secrets, no AI; 20 minute timeout. |

To run a manual workflow: GitHub > Actions > pick the workflow > Run workflow, fill the inputs.

### Running Convert issue

GitHub > Actions > Convert issue > Run workflow (branch `main`) > `issue_date` = e.g. `2026-11-14`. The workflow commits the result directly to `main`; on any other branch the job is skipped. The source location is `config/source.yaml` (`source_base_url`), which currently reads:

```yaml
source_base_url: https://raw.githubusercontent.com/Monkfishare/The_Economist/main
```

Deployment relies on **Cloudflare's own build reacting to the push** to `main`. `deploy.yml` is not involved (GitHub also does not start workflows for pushes made with the workflow's `GITHUB_TOKEN`).

Notes: the repository grows by each issue's images (`issues/<date>/articles/attachments/`), so watch GitHub size limits. Converting the date `2026-01-03` would overwrite the committed invented sample issue.

## Full Text Edition and Access

The build emits `/issues/<date>/full/` (the whole issue text) only when BOTH `SITE_FULL_EDITION=true` AND `SITE_FULL_EDITION_ACCESS=confirmed` are set (exact values; a two-key guard in `site/lib/paths.mjs`). With either missing, `dist` has no such path. `python scripts/check_site.py --full-edition` mirrors it (and defaults on when both variables are set).

**The Access path rule `/issues/*/full/*` on the `workers.dev` hostname has never been exercised.** Path-scoped Access applications may require a hostname in a zone you control; `workers.dev` may only allow whole-hostname protection. Before setting either variable, verify from a logged-out browser that these are blocked: `/issues/<date>/full/`, `/issues/<date>/full` (no trailing slash), and an image URL under `/issues/<date>/full/attachments/`. Full-edition images are written under `/issues/<date>/full/attachments/`, inside the `/issues/*/full/*` path rule. If only whole-hostname Access is possible, the site as a whole must be gated before enabling the edition.

## Manual verification on first run

1. Confirm the repo is Private. (Secrets are needed only for the manual `deploy.yml`.)
2. Push a branch; confirm `ci.yml` is green.
3. Decide access: either create the Cloudflare Access application for the `workers.dev` hostname now, or knowingly leave it public while only the sample article exists (see Requirements). Do not approve real articles until this is decided.
4. Merge to `main`; confirm Cloudflare's build runs and succeeds (Workers Builds log). `deploy.yml` does not run on push.
5. Open `https://reading-and-coffee.<account>.workers.dev`; confirm the site (not "Hello world") loads, and that Access prompts for login if you enabled it.
6. Run `convert-issue.yml` with a real issue date; confirm the artifact (kept 7 days) and the `data: add issue <date>` commit on `main` containing only `issues/<date>/`, and that Cloudflare builds it.
7. Record failures and fixes in `docs/experience_library/actions.md`.
