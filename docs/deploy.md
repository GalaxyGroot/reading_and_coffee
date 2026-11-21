# Deploy: GitHub Actions and Cloudflare Pages

## Requirements

- The GitHub repository must be **Private**.
- Access control is **Cloudflare Access**, configured by you in the Cloudflare dashboard
  (Zero Trust > Access > Applications, protecting the Pages domain). This repo does not configure it.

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
| `convert-issue.yml` | manual only | Inputs `pdf_url` (https) and `issue_date` (YYYY-MM-DD). Downloads the PDF, runs stage 1 only (`python -m scripts.cli convert`), uploads the Markdown and attachments as an artifact `issue-<date>-markdown`. No secrets, no AI. |

To run a manual workflow: GitHub > Actions > pick the workflow > Run workflow, fill the inputs.

## Manual verification on first run

1. Add the two secrets; confirm the repo is Private.
2. Push a branch; confirm `ci.yml` is green.
3. Merge to `main`; confirm `deploy.yml` is green.
4. Open the Pages URL; confirm Cloudflare Access prompts for login and the site loads after login.
5. Run `convert-issue.yml` with a sample issue; download the artifact and confirm it contains article Markdown.
6. Record failures and fixes in `docs/experience_library/actions.md`.
