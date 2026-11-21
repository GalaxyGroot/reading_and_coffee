# Pipeline lessons (vault, approve, render, analysis)

## Image name collision and `approve --force` swap
- Problem: images were named `<slug>-p<page>-<n>.png`, so two issues with a same-slug article overwrote each other's image in the shared vault `attachments/`. Separately, `approve --force` removed the old article before the new one was in place, so a failed copy lost both.
- Root cause: names carried no issue identity; the swap was delete-then-copy.
- Fix: image names start with the issue date (`<issue-date>_<slug>-p<page>-<n>.png`); a same-named image with different bytes is an error unless `--overwrite-notes`. `approve` stages into a dot-directory next to the target, moves the old target aside, swaps, and restores the old one if the swap fails.
- Recurrence rule: any file written into a shared folder must have a name that cannot collide across issues; any overwrite must be stage-then-swap with a restore path and a test that forces the swap to fail. Dot-directories (`.slug.old`, staging) are ignored by Astro and git.

## Wikilink guarantee in the wechat and zsxq scenes
- Problem: Obsidian `[[...]]` links and `![[...]]` embeds leaked into the files for plugins that do not resolve them; the first fix covered only some forms (aliased, sized, heading embeds, links in analysis text, front matter).
- Root cause: link flattening was applied to parts of the output, not to the whole file.
- Fix: `scripts.render.scene_from_note` converts image embeds to `![](attachments/x)`, flattens every other wikilink to plain text, and finally removes any remaining `[[` or `]]` from the whole output, front matter included. The scene file is produced from the reviewed note, so the channels cannot diverge.
- Recurrence rule: the guarantee is "no `[[` or `]]` anywhere in a scene file"; test it on the final output string with hostile inputs (aliases, sizes, stray brackets, front matter), never on one section.

## Degenerate analysis accepted by the schema
- Problem: the schema accepted empty `key_points`/`background`/`questions`, whitespace-only strings and a mind tree that was just a root, so a useless analysis passed validation and was cached and published.
- Root cause: the schema checked types and `minLength: 1` only; render also emitted a lone backslash for an empty line.
- Fix: `minItems: 1` on those arrays and on the root's `children`, `pattern: "\S"` on the shared text definition, and the render helper only escapes a non-empty line. Cached analyses that no longer validate are re-analyzed. Analyses also record `source_sha256`, so a changed article invalidates its cache.
- Recurrence rule: when adding a schema, write the "valid but useless" cases (empty, blank, minimal tree, wrong types, non-dict) as rejection tests alongside the happy path.
