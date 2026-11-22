"""Combine reviewed series notes of one issue into issues/<date>/headlines.md.

The reviewed notes live in the Obsidian vault (`<vault>/<date>/<slug>.md`). Every note whose
title matches a series in config/series.yaml is a candidate. The owner picks which ones go in
(interactive prompt or `--pick`); the chosen notes are joined, in series order, into ONE
Markdown file that the site shows as the Weekly headlines page. Images are copied to
issues/<date>/headlines_images/. Re-running overwrites both from the vault.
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
HEADLINES_FILE = "headlines.md"
HEADLINES_IMAGES = "headlines_images"  # kept by the Convert issue rebuild, see scripts/issue.py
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


def _order_key(note: Note, series: list[Series], issue_date: str) -> tuple[int, int, str]:
    titles = [_norm(t) for t in note.series.titles + note.series.issue_titles.get(issue_date, [])]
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
        slugs = match_series(title, series, issue_date)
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
    return sorted(notes, key=lambda n: _order_key(n, series, issue_date))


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
        body = _EMBED.sub(lambda m: f"![]({HEADLINES_IMAGES}/{m.group(1)})", n.body).strip()
        blocks.append(f"## {n.title}\n\n*{n.section}*\n\n{_demote(body)}")
    return f"---\n{front}---\n\n" + "\n\n".join(blocks) + "\n"


def parse_selection(text: str, count: int) -> list[int]:
    """'all' / '' -> every index; otherwise numbers and ranges like '1,3-4' (1-based, in order)."""
    t = text.strip().lower()
    if t in ("", "a", "all"):
        return list(range(count))
    picked: list[int] = []
    for part in re.split(r"[,\s]+", t):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            raise ValueError(f"cannot read {part!r}")
        lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
        if lo < 1 or hi > count or lo > hi:
            raise ValueError(f"{part!r} is outside 1-{count}")
        picked.extend(i - 1 for i in range(lo, hi + 1) if i - 1 not in picked)
    if not picked:
        raise ValueError("nothing selected")
    return sorted(picked)


def choose(notes: list[Note], issue_date: str, ask, out) -> list[Note]:
    """Ask which candidate notes go into the headlines (up to 3 tries). `ask(prompt) -> str`."""
    out(f"Reviewed notes for {issue_date} in the vault, grouped by series:")
    last = None
    for i, n in enumerate(notes, 1):
        if n.series is not last:
            out(f"\n  {n.series.name}")
            last = n.series
        out(f"    {i}. {n.title}")
    out("")
    for _ in range(3):
        answer = ask("Pick the articles for the weekly headlines (e.g. 1,2 or 1-3; Enter = all; q = quit): ")
        if answer.strip().lower() in ("q", "quit"):
            raise HeadlinesError("cancelled; nothing written")
        try:
            return [notes[i] for i in parse_selection(answer, len(notes))]
        except ValueError as e:
            out(f"  {e}; try again.")
    raise HeadlinesError("no valid selection; nothing written")


def write_headlines(vault: Path, repo: Path, issue_date: str, notes: list[Note]) -> Path:
    """Write issues/<date>/headlines.md and its images (replacing earlier ones) from chosen notes."""
    if not _DATE.fullmatch(issue_date):
        raise HeadlinesError(f"invalid issue date {issue_date!r}; expected YYYY-MM-DD")
    if not notes:
        raise HeadlinesError("no articles selected")
    folder = repo / "issues" / issue_date
    if not folder.is_dir():
        raise HeadlinesError(f"issue folder not found: {folder} (run Convert issue, then git pull)")
    text = compose(notes, issue_date)
    stage = Path(tempfile.mkdtemp(prefix=".headlines.", dir=folder))
    try:
        (stage / HEADLINES_IMAGES).mkdir()
        for name in sorted({i for n in notes for i in n.images}):
            shutil.copyfile(vault / "attachments" / name, stage / HEADLINES_IMAGES / name)
        (stage / HEADLINES_FILE).write_text(text, encoding="utf-8")
        images = folder / HEADLINES_IMAGES
        backup = folder / f".{HEADLINES_IMAGES}.old"
        shutil.rmtree(backup, ignore_errors=True)
        if images.exists():
            os.replace(images, backup)
        os.replace(stage / HEADLINES_IMAGES, images)
        os.replace(stage / HEADLINES_FILE, folder / HEADLINES_FILE)
        shutil.rmtree(backup, ignore_errors=True)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return folder / HEADLINES_FILE
