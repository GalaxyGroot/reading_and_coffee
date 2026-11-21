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

The Worker `reading-and-coffee` already exists (placeholder "Hello world"); the first deploy from `main` replaces it with the site. Do not also connect Cloudflare's own Git integration to this repo, or every push builds twice.

## Workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `ci.yml` | pull request, push to any branch | `pip install -e .`, `python -m pytest -q`, `npm ci && npm run build` in `site/`, `python scripts/check_site.py`. No secrets. |
| `deploy.yml` | push to `main`, manual (Actions > Deploy > Run workflow) | Build, check, then `wrangler deploy` (reads `wrangler.jsonc`, uploads `site/dist` to the `reading-and-coffee` Worker). Uses the two secrets. |
| `convert-issue.yml` | manual only | Inputs `pdf_url` (https) and `issue_date` (YYYY-MM-DD). Downloads the PDF (at most 300 MB, 10 minutes), runs stage 1 only (`python -m scripts.cli convert`), uploads the Markdown and attachments as an artifact `issue-<date>-markdown` kept for 7 days. No secrets, no AI. Jobs time out after 20 minutes. |

To run a manual workflow: GitHub > Actions > pick the workflow > Run workflow, fill the inputs.

## Manual verification on first run

1. Add the two secrets; confirm the repo is Private.
2. Push a branch; confirm `ci.yml` is green.
3. Decide access: either create the Cloudflare Access application for the `workers.dev` hostname now, or knowingly leave it public while only the sample article exists (see Requirements). Do not approve real articles until this is decided.
4. Merge to `main`; confirm `deploy.yml` is green.
5. Open `https://reading-and-coffee.<account>.workers.dev`; confirm the site (not "Hello world") loads, and that Access prompts for login if you enabled it.
6. Run `convert-issue.yml` with a sample issue; download the artifact (kept 7 days) and confirm it contains article Markdown.
7. Record failures and fixes in `docs/experience_library/actions.md`.
