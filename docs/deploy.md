# Deploy: GitHub Actions and Cloudflare Pages

## Requirements

- The GitHub repository must be **Private**.
- Access control is **Cloudflare Access**, configured by you in the Cloudflare dashboard
  (Zero Trust > Access > Applications, protecting the Pages domain). This repo does not configure it.
- **Before the first deploy with real content**, Access must already cover both `reading-and-coffee.pages.dev` and `*.reading-and-coffee.pages.dev` (the wildcard covers per-deployment preview URLs), or the Pages preview-access setting must be on. Until then the committed sample article is the only content in the repo, so a deploy exposes nothing private. Do not merge real articles into `main` before this is in place.

## Secrets to add

GitHub repo > Settings > Secrets and variables > Actions > New repository secret (names only):

- `CLOUDFLARE_API_TOKEN` (token with Cloudflare Pages: Edit permission)
- `CLOUDFLARE_ACCOUNT_ID`

Cloudflare Pages project name: `reading-and-coffee` (create it first, as a Direct Upload project).

## Workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `ci.yml` | pull request, push to any branch | `pip install -e .`, `python -m pytest -q`, `npm ci && npm run build` in `site/`, `python scripts/check_site.py`. No secrets. |
| `deploy.yml` | push to `main`, manual (Actions > Deploy > Run workflow) | Build, check, then `wrangler pages deploy site/dist` to `reading-and-coffee`. Uses the two secrets. |
| `convert-issue.yml` | manual only | Inputs `pdf_url` (https) and `issue_date` (YYYY-MM-DD). Downloads the PDF (at most 300 MB, 10 minutes), runs stage 1 only (`python -m scripts.cli convert`), uploads the Markdown and attachments as an artifact `issue-<date>-markdown` kept for 7 days. No secrets, no AI. Jobs time out after 20 minutes. |

To run a manual workflow: GitHub > Actions > pick the workflow > Run workflow, fill the inputs.

## Manual verification on first run

1. Add the two secrets; confirm the repo is Private.
2. Push a branch; confirm `ci.yml` is green.
3. **Create the Cloudflare Access application** for `reading-and-coffee.pages.dev` and `*.reading-and-coffee.pages.dev` (or enable Pages preview access). Do this BEFORE merging to `main`. Only the committed sample article is public-safe content until it is done.
4. Merge to `main`; confirm `deploy.yml` is green.
5. Open the Pages URL (and a preview URL); confirm Cloudflare Access prompts for login and the site loads after login.
6. Run `convert-issue.yml` with a sample issue; download the artifact (kept 7 days) and confirm it contains article Markdown.
7. Record failures and fixes in `docs/experience_library/actions.md`.
