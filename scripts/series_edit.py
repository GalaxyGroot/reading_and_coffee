"""Add an issue's cover-story titles to config/series.yaml (text edit, comments stay intact)."""
from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

import yaml

from scripts.issue import IssueError, _norm, load_series

SLUG_LINE = re.compile(r"^  - slug: cover-story\s*$")
ISSUES_LINE = re.compile(r"^    issues:\s*$")
DATE_LINE = re.compile(r'^      "?(\d{4}-\d{2}-\d{2})"?:\s*$')


def _quote(title: str) -> str:
    return json.dumps(title, ensure_ascii=False)  # a valid YAML double-quoted string


def add_cover_titles(path: Path, issue_date: str, titles: list[str]) -> None:
    """Set the cover-story titles of `issue_date` (replacing any earlier entry for that date)."""
    titles = [t.strip() for t in titles if t.strip()]
    if not titles:
        raise IssueError("no titles given")
    path = Path(path)
    lines = path.read_text(encoding="utf-8").split("\n")
    start = next((i for i, l in enumerate(lines) if SLUG_LINE.match(l)), None)
    if start is None:
        raise IssueError(f"{path}: no 'cover-story' series found")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("  - ")), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1  # keep trailing blank lines outside the block
    block = [f'      "{issue_date}":'] + [f"        - {_quote(t)}" for t in titles]
    issues_at = next((i for i in range(start + 1, end) if ISSUES_LINE.match(lines[i])), None)
    if issues_at is None:
        lines[end:end] = ["    issues:"] + block
    else:
        # drop an existing entry for this date, then insert the new one first (newest on top)
        i = issues_at + 1
        while i < end:
            m = DATE_LINE.match(lines[i])
            if m and m.group(1) == issue_date:
                j = i + 1
                while j < end and lines[j].startswith("        "):
                    j += 1
                del lines[i:j]
                end -= j - i
                break
            i += 1
        lines[issues_at + 1:issues_at + 1] = block
    new_text = "\n".join(lines)
    with tempfile.TemporaryDirectory() as tmp:  # never write a file load_series cannot read
        probe = Path(tmp) / "series.yaml"
        probe.write_text(new_text, encoding="utf-8")
        series = load_series(probe)
        got = next((s.issue_titles.get(issue_date) for s in series if s.slug == "cover-story"), None)
        if got != titles:
            raise IssueError("could not write the titles safely; edit config/series.yaml by hand")
    path.write_text(new_text, encoding="utf-8")


def unmatched_titles(issue_dir: Path, titles: list[str]) -> list[str]:
    """Titles that match no converted article of the issue (empty list when it is not converted yet)."""
    arts = Path(issue_dir) / "articles"
    if not arts.is_dir():
        return []
    have = set()
    for md in arts.glob("*.md"):
        text = md.read_text(encoding="utf-8")
        m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", text, re.DOTALL)
        title = (yaml.safe_load(m.group(1)) or {}).get("title") if m else None
        if isinstance(title, str):
            have.add(_norm(title))
    return [t for t in titles if _norm(t) not in have]
