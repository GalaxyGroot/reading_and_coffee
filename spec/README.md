# Spec

Current version: `0.1.0`

Product specification lives in `../docs/superpowers/specs/2026-11-21-magazine-reading-platform-design.md`.

## Release criteria

- A sample issue converts from PDF to per-article Markdown with images.
- Analysis JSON for sample articles validates against the schema.
- A green GitHub Actions run on the sample issue.
- The Convert issue Action produces `issues/<date>/` with the cover and series folders.
- The site shows the issue cover and approved articles.
- The Full Text Edition stays off (`SITE_FULL_EDITION` and `SITE_FULL_EDITION_ACCESS` unset) until a Cloudflare Access rule for `/issues/*/full/*` is configured.
- Vault notes are analysis only (no Original Text section) and embed the mind tree PNG, which draws every leaf node in its own box, in place of a text outline.
- The site loads behind Cloudflare Access.

## Analysis schema

Analysis JSON format is defined by `analysis.schema.json` (takeaways 3-5, key_points, background, questions, mind_tree max depth 4) and validated with `scripts/analysis_schema.py`.
