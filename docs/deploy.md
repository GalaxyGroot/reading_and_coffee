# Deploy: GitHub Actions and Cloudflare Workers

The site is deployed as a **Cloudflare Worker with static assets** (`wrangler.jsonc`, Worker name
`reading-and-coffee`), served at `https://reading-and-coffee.<account>.workers.dev`.

## Requirements

- The GitHub repository must be **Private**.
- Access control is **Cloudflare Access**, configured by you in the Cloudflare dashboard
  (Zero Trust > Access > Applications, protecting the `workers.dev` hostname). This repo does not configure it.
- **Decision recorded 2026-11-21:** the owner has the site publicly reachable (no Access) for now. While the only content is the committed invented sample article, that exposes nothing private. **Before approving any real Economist article into `content/`, put Access in front of the site** (or accept, as the owner, that the full text is public). The original design (spec) is private-with-Access; a public full-text site is a change to that design and is the owner's call.

## Secrets to add

GitHub repo > Settings > Secrets and variables > Actions > New repository secret (names only):

- `CLOUDFLARE_API_TOKEN` (token with Workers Scripts: Edit permission for this account)
- `CLOUDFLARE_ACCOUNT_ID`

The Worker `reading-and-coffee` already exists (placeholder "Hello world"); the first deploy from `main` replaces it with the site. **Choose one deployer.** Cloudflare's Git integration (Workers Builds) deploys the site on each push to `main`, including the data commits made by the Convert issue workflow (pushes made with the workflow token do not trigger `deploy.yml`). If you use it, `deploy.yml` is redundant and may fail without secrets. Otherwise use `deploy.yml` with the secrets above and do not connect the Cloudflare Git integration, or every push builds twice.

- Cloudflare build command: `cd site && npm ci && npm run build`; deploy command: `npx wrangler deploy`.
- Leave the build environment variable `SITE_FULL_EDITION` **unset** until an Access policy for `/issues/*/full/*` exists.

## Workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `ci.yml` | pull request, push to any branch | `pip install -e .`, `python -m pytest -q`, `npm ci && npm run build` in `site/`, `python scripts/check_site.py`. No secrets. |
| `deploy.yml` | push to `main`, manual (Actions > Deploy > Run workflow) | Build, check, then `wrangler deploy` (reads `wrangler.jsonc`, uploads `site/dist` to the `reading-and-coffee` Worker). Uses the two secrets. |
| `convert-issue.yml` | manual only, on `main` only | Input `issue_date` (YYYY-MM-DD). Fetches the PDF and cover from the source in `config/source.yaml` (https only, at most 300 MB, 10 minutes), runs `python -m scripts.cli issue`, uploads `issues/<date>` as an artifact for 7 days, then commits only `issues/<date>/` to `main` as `data: add issue <date>` (nothing is committed if nothing changed). `permissions: contents: write` for this workflow only; no secrets, no AI; 20 minute timeout. |

To run a manual workflow: GitHub > Actions > pick the workflow > Run workflow, fill the inputs.

### Running Convert issue

GitHub > Actions > Convert issue > Run workflow (branch `main`) > `issue_date` = e.g. `2026-11-14`. The workflow commits the result directly to `main`; on any other branch the job is skipped. The source location is `config/source.yaml` (`source_base_url`), which currently reads:

```yaml
source_base_url: https://raw.githubusercontent.com/Monkfishare/The_Economist/main
```

Deployment relies on **Cloudflare's own build reacting to the push** to `main`. `deploy.yml` is **not** triggered by that commit: GitHub does not start workflows for pushes made with the workflow's `GITHUB_TOKEN`. To deploy through `deploy.yml` instead, run it manually (Actions > Deploy > Run workflow).

## Full Text Edition and Access

`SITE_FULL_EDITION=true` makes the build emit `/issues/<date>/full/` (the whole issue text). Default is off, and then `dist` has no such path. Before setting it: in Cloudflare Zero Trust > Access > Applications, add a self-hosted application for the site hostname with path `/issues/*/full/*` and an allow policy for yourself. Then set `SITE_FULL_EDITION=true` as a build variable (Cloudflare build) or in the deploy workflow environment, and rebuild. `python scripts/check_site.py --full-edition` mirrors the flag.

## Manual verification on first run

1. Add the two secrets; confirm the repo is Private.
2. Push a branch; confirm `ci.yml` is green.
3. Decide access: either create the Cloudflare Access application for the `workers.dev` hostname now, or knowingly leave it public while only the sample article exists (see Requirements). Do not approve real articles until this is decided.
4. Merge to `main`; confirm `deploy.yml` is green.
5. Open `https://reading-and-coffee.<account>.workers.dev`; confirm the site (not "Hello world") loads, and that Access prompts for login if you enabled it.
6. Run `convert-issue.yml` with a real issue date; confirm the artifact (kept 7 days) and the `data: add issue <date>` commit on `main` containing only `issues/<date>/`.
7. Record failures and fixes in `docs/experience_library/actions.md`.
