# Publishing to 公众号 and 知识星球

Publishing is manual. The pipeline only prepares files; you review them and press the button yourself. Nothing is ever published automatically.

## 1. Render the scene file

After a note has been reviewed in the vault, render it for the target channel:

```
python -m scripts.cli render <YYYY-MM-DD>/<slug> --scene wechat [--vault PATH]
python -m scripts.cli render <YYYY-MM-DD>/<slug> --scene zsxq   [--vault PATH]
```

This writes `<vault>/<issue-date>/<slug>.wechat.md` or `<slug>.zsxq.md` next to the vault note. The reviewed note and analysis JSON are not modified. Both scenes keep the same six sections (Takeaways, Key Points, Background, Original Text, Mind Tree, Questions) and contain no `[[` wikilinks or `![[` embeds.

- Only the Original Text is read from the reviewed vault note (including your edits there). Takeaways, Key Points, Background, Mind Tree and Questions come from the analysis JSON, so edits to those sections in the vault note are not carried over.
- The Original Text is copied unchanged except for these conversions, which apply only to the wechat and zsxq files (the vault note is never touched): image embeds `![[attachments/<file>]]` (also with a `|size`, `|alias` or `#heading` suffix) become `![](attachments/<file>)` with vault-relative paths; `[[target|label]]` becomes `label`; `[[target]]` becomes `target`; a non-image embed `![[note]]` becomes `note`.
- The same wikilink flattening applies to analysis text in these two scenes.

## 2. 公众号: Weixin MP Publisher (Obsidian plugin)

1. In Obsidian, open `<slug>.wechat.md`.
2. Run the Weixin MP Publisher plugin on that note. It is expected to resolve the `attachments/` image paths inside the vault (not yet confirmed).
3. Review the result (layout, images, mind tree) before publishing. Fix problems in the Markdown or the plugin preview, then publish manually from the plugin or the 公众号 backend.

## 3. 知识星球: Obsidian to Publish (Obsidian plugin)

1. In Obsidian, open `<slug>.zsxq.md`.
2. Run Obsidian to Publish on that note. The layout is deliberately simple (headings and bullets), intended to leave the layout to the plugin.
3. Review the post in 知识星球 before sending.

## Status

How each plugin actually renders these files has not been verified yet. Record layout problems and fixes in `docs/experience_library/` after the first real publish.
