# Usage

## 1. Configure AI

Copy `config/ai.example.yaml` to `config/ai.yaml` and export the API key env var it names (see [ai-config.md](ai-config.md)).

## 2. Run the pipeline

```
python -m scripts.cli run input/issue.pdf --issue-date 2026-11-01
```

Options: `--vault PATH` (default `D:\PersonalNotes\ProjectsNotes\wechat_xinqiu_articles`), `--config PATH` (default `config/ai.yaml`), `--work-dir PATH` (default `work/`, git-ignored), `--force`.

The PDF is split into `work/<issue-date>/`, each article is analyzed, and notes are written to `<vault>/<issue-date>/<slug>.md` with `<slug>.analysis.json` beside them and images in `<vault>/attachments/`. A failed article is reported on stderr and skipped; the command exits 1 at the end.

Re-running is safe: cached analyses are reused (no model calls) and existing vault notes are kept, so your review edits survive. `--force` re-analyzes and overwrites; it is required to pick up new analysis on an already-rendered note.

Image files are named `<issue-date>_<slug>-p<page>-<n>.png` so issues never collide in the shared `attachments/` folder. If a same-named image with different bytes already exists in the vault, that article is reported as failed unless `--force` is given.

## 3. Review

Open the vault in Obsidian and edit the notes. Nothing is published yet.

## 4. Approve

```
python -m scripts.cli approve 2026-11-01/tea-and-sympathy
```

Copies the note (as `index.md`), `analysis.json` and referenced images into `content/<issue-date>/<slug>/`. It refuses to overwrite an existing target unless `--force` is given. Only approved articles appear in `content/`.
