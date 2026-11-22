"""Combine the reviewed series notes of one issue into content/<date>/headlines.md.

The reviewed notes live in the Obsidian vault (`<vault>/<date>/<slug>.md`). Every note whose
title matches a series in config/series.yaml is joined, in series order, into ONE Markdown file
that the site shows as the Weekly headlines page. Images are copied next to it. Re-running
overwrites the file from the vault, so review in Obsidian stays the single gate.
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from scripts.issue import Series, _norm, match_series

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
_EMBED = re.compile(r"!\[\[attachments/([^\]|#/\\:]+)\]\]")
_HEADING = re.compile(r"^(#{1,5})(\s)", re.MULTILINE)
_FENCE = re.compile(r"^```", re.MULTILINE)


class HeadlinesError(Exception):
    """Expected failure; the message is safe to print."""


@dataclass
class Note:
    slug: str
    title: str
    section: str
    series: Series
    body: str
    images: list[str]


def _split(text: str, path: Path) -> tuple[dict, str]:
    m = _FRONT.match(text)
    if not m:
        raise HeadlinesError(f"{path}: missing YAML front matter (a leading --- block)")
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        raise HeadlinesError(f"{path}: front matter is not valid YAML") from None
    if not isinstance(data, dict):
        raise HeadlinesError(f"{path}: front matter must be a mapping")
    return data, text[m.end():]


def _order_key(note: Note, series: list[Series]) -> tuple[int, int, str]:
    titles = [_norm(t) for t in note.series.titles]
    t = _norm(note.title)
    return (series.index(note.series), titles.index(t) if t in titles else len(titles), note.slug)


def find_notes(vault: Path, issue_date: str, series: list[Series]) -> list[Note]:
    folder = vault / issue_date
    if not folder.is_dir():
        raise HeadlinesError(f"no vault folder for {issue_date}: {folder}")
    notes: list[Note] = []
    for path in sorted(folder.glob("*.md")):
        if not _SLUG.fullmatch(path.stem):  # skips <slug>.wechat.md / <slug>.zsxq.md
            continue
        text = path.read_text(encoding="utf-8")
        data, body = _split(text, path)
        title = data.get("title")
        if not isinstance(title, str) or not title.strip():
            raise HeadlinesError(f"{path}: front matter field 'title' must be a non-empty string")
        slugs = match_series(title, series)
        if not slugs:
            continue
        if data.get("id") != f"{issue_date}/{path.stem}":
            raise HeadlinesError(f"{path}: front matter id {data.get('id')!r} does not match "
                                 f"{issue_date}/{path.stem!r}")
        if not (folder / f"{path.stem}.analysis.json").is_file():
            raise HeadlinesError(f"analysis JSON not found: {folder / (path.stem + '.analysis.json')}")
        matched = next(s for s in series if s.slug == slugs[0])
        images = sorted(set(_EMBED.findall(body)))
        for name in images:
            if not (vault / "attachments" / name).is_file():
                raise HeadlinesError(f"referenced image not found: {vault / 'attachments' / name}")
        notes.append(Note(path.stem, title.strip(), str(data.get("section") or matched.name),
                          matched, body, images))
    if not notes:
        raise HeadlinesError(f"no reviewed series notes for {issue_date} in {folder}")
    return sorted(notes, key=lambda n: _order_key(n, series))


def _demote(body: str) -> str:
    """Move every heading one level down; headings inside code fences are left alone."""
    parts = _FENCE.split(body)
    # Even-indexed parts are outside fences, odd-indexed are inside.
    out = [(_HEADING.sub(lambda m: f"{m.group(1)}#{m.group(2)}", p) if i % 2 == 0 else p)
           for i, p in enumerate(parts)]
    return "```".join(out)


def compose(notes: list[Note], issue_date: str) -> str:
    front = yaml.safe_dump(
        {"title": "Weekly headlines", "issue_date": issue_date,
         "articles": [f"{issue_date}/{n.slug}" for n in notes]},
        sort_keys=False, allow_unicode=True)
    blocks = []
    for n in notes:
        body = _EMBED.sub(lambda m: f"![](attachments/{m.group(1)})", n.body).strip()
        blocks.append(f"## {n.title}\n\n*{n.section}*\n\n{_demote(body)}")
    return f"---\n{front}---\n\n" + "\n\n".join(blocks) + "\n"


def write_headlines(vault: Path, repo: Path, issue_date: str, series: list[Series]) -> Path:
    if not _DATE.fullmatch(issue_date):
        raise HeadlinesError(f"invalid issue date {issue_date!r}; expected YYYY-MM-DD")
    notes = find_notes(vault, issue_date, series)
    text = compose(notes, issue_date)
    folder = repo / "content" / issue_date
    folder.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".headlines.", dir=folder))
    try:
        (stage / "attachments").mkdir()
        for name in sorted({i for n in notes for i in n.images}):
            shutil.copyfile(vault / "attachments" / name, stage / "attachments" / name)
        (stage / "headlines.md").write_text(text, encoding="utf-8")
        target_dir = folder / "attachments"
        backup = folder / ".headlines.attachments.old"
        shutil.rmtree(backup, ignore_errors=True)
        if target_dir.exists():
            os.replace(target_dir, backup)
        os.replace(stage / "attachments", target_dir)
        os.replace(stage / "headlines.md", folder / "headlines.md")
        shutil.rmtree(backup, ignore_errors=True)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return folder / "headlines.md"
