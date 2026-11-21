# Docs Index

Keep this current: every new doc, spec, or experience entry must be linked here.

- [AGENT.md](../AGENT.md) - guidance for AI agents working in this repo
- [Design spec](superpowers/specs/2026-11-21-magazine-reading-platform-design.md) - approved platform design
- [Issue pipeline and site design](superpowers/specs/2026-11-21-issue-pipeline-and-site-design.md) - issue folders, cover, series, reading site
- [Implementation plan](superpowers/plans/2026-11-21-magazine-reading-platform.md) - task-by-task plan
- [Issue pipeline and site plan](superpowers/plans/2026-11-21-issue-pipeline-and-site.md) - 6 tasks: issue builder, fetch, series import, site, reader, docs
- [Experience library](experience_library/README.md) - lessons and recurrence rules
- [Spec and release criteria](../spec/README.md) - current version 0.1.0
- [Assets](../assets/README.md) - asset descriptions
- [Scenes](../scenes/README.md) - output templates
- [AI config example](../config/ai.example.yaml) - provider settings template
- [PDF splitting lessons](experience_library/pdf-splitting.md) - Stage 1 findings on a real Economist PDF
- [Analysis JSON schema](../spec/analysis.schema.json) - schema for per-article AI analysis (validated by scripts/analysis_schema.py)
- [AI configuration](ai-config.md) - how to set up config/ai.yaml and run the analysis client
- [Analysis prompt](../scripts/prompts/analysis.md) - prompt template used by scripts/analyze.py
- [Render module](../scripts/render.py) - renders article note from analysis (vault scene)
- [Article note template](../scenes/article.md.j2) - Jinja2 template for the vault scene
- [Usage guide](usage.md) - run the pipeline, review notes in the vault, approve into content/
- [Reading site](../site/README.md) - Astro static site built from content/; `scripts/check_site.py` verifies the build
- [Deploy guide](deploy.md) - GitHub Actions workflows, Cloudflare Workers secrets, `wrangler.jsonc` and first-run checks
- [Publishing guide](publishing.md) - manual 公众号 (Weixin MP Publisher) and 知识星球 (Obsidian to Publish) steps; `cli render --scene wechat|zsxq`
- [Pipeline CLI](../scripts/cli.py) - `run` (scoped with `--only`/`--limit`/`--min-chars`), `convert`, `approve`, `render`
- [Wechat scene template](../scenes/wechat.md.j2) - Jinja2 template for the wechat scene (initial render)
- [Zsxq scene template](../scenes/zsxq.md.j2) - Jinja2 template for the zsxq scene (initial render)
- [Site check script](../scripts/check_site.py) - verifies the built site (used by CI and deploy)
- [CI workflow](../.github/workflows/ci.yml) - tests, site build and check on pull requests and pushes
- [Deploy workflow](../.github/workflows/deploy.yml) - build, check and deploy to Cloudflare Pages on push to main
- [Convert-issue workflow](../.github/workflows/convert-issue.yml) - manual: fetch source, build `issues/<date>/`, commit to main
- [Pipeline lessons](experience_library/pipeline.md) - image collisions, approve swap, wikilink guarantee, degenerate analysis (with recurrence rules)
- [Actions lessons](experience_library/actions.md) - where GitHub Actions and Cloudflare findings are recorded
- [Issue builder](../scripts/issue.py) - `cli issue` builds `issues/<date>/` (cover, articles, full.md, series copies, meta.json)
- [Series config](../config/series.yaml) - recurring series matched by article title
- [Source config](../config/source.yaml) - `source_base_url` for downloading issue PDFs and covers
- [Source fetcher](../scripts/source.py) - `cli fetch` downloads PDF and cover (https only, size cap, magic-byte checks)
