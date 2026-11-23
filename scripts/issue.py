"""Build an issue folder (cover, articles, full text, series copies) from a PDF and a cover."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from scripts.pdf_to_md import convert_pdf

_FRONT = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL)
_IMG = re.compile(r"!\[\]\(attachments/([^)\s]+)\)")


_FRONT_BLOCK = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


class IssueError(Exception):
    """Expected failure; the message is safe to print."""


@dataclass
class Series:
    slug: str
    name: str
    titles: list[str] = field(default_factory=list)
    title_prefixes: list[str] = field(default_factory=list)
    exclude_titles: list[str] = field(default_factory=list)
    # Per-issue picks, e.g. the cover story: {"2026-11-14": ["Title one", "Title two"]}
    issue_titles: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class IssueResult:
    article_count: int
    series_counts: dict[str, int]
    warnings: list[str] = field(default_factory=list)


def load_series(path: Path) -> list[Series]:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise IssueError(f"cannot read series config {path}: {e}") from None
    entries = data.get("series") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        raise IssueError(f"{path}: expected a list of series (under a 'series' key)")
    out = []
    for e in entries:
        if not isinstance(e, dict) or not e.get("slug") or not e.get("name"):
            raise IssueError(f"{path}: each series needs a slug and a name")
        if not re.fullmatch(r"[a-z0-9-]+", str(e["slug"])):
            raise IssueError(f"{path}: series slug {str(e['slug'])!r} must match [a-z0-9-]+")
        out.append(Series(str(e["slug"]), str(e["name"]),
                          [str(t) for t in e.get("titles") or []],
                          [str(t) for t in e.get("title_prefixes") or []],
                          [str(t) for t in e.get("exclude_titles") or []],
                          _issue_titles(e.get("issues"), path)))
    return out


def _issue_titles(raw, path) -> dict[str, list[str]]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise IssueError(f"{path}: 'issues' must map an issue date to a list of titles")
    out = {}
    for key, titles in raw.items():
        date = str(key)  # YAML may read an unquoted 2026-11-14 as a date
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or not isinstance(titles, list):
            raise IssueError(f"{path}: 'issues' entries must be YYYY-MM-DD: [titles]")
        out[date] = [str(t) for t in titles]
    return out


def _norm(text: str) -> str:
    return " ".join(text.replace("’", "'").replace("‘", "'").casefold().split())


def match_series(title: str, series: list[Series], issue_date: str | None = None) -> list[str]:
    t = _norm(title)
    slugs = []
    for s in series:
        if t in {_norm(x) for x in s.exclude_titles}:
            continue
        if t in {_norm(x) for x in s.titles} or t in {
                _norm(x) for x in s.issue_titles.get(issue_date or "", [])} or any(
                t.startswith(_norm(p)) for p in s.title_prefixes if _norm(p)):
            slugs.append(s.slug)
    return slugs


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _check_cover(cover: Path) -> None:
    try:
        with open(cover, "rb") as f:
            head = f.read(3)
    except OSError as e:
        raise IssueError(f"cannot read cover {cover}: {e.strerror or e}") from None
    if head != b"\xff\xd8\xff":
        raise IssueError(f"cover {cover} is not a JPEG (bad or missing image)")


def _build(pdf_path: Path, cover_path: Path, issue_date: str, series: list[Series],
           dest: Path) -> IssueResult:
    articles = convert_pdf(pdf_path, dest / "articles", issue_date)
    if not articles:
        raise IssueError(f"no articles found in {pdf_path}")
    shutil.copyfile(cover_path, dest / "cover.jpg")
    parts, members = [], {s.slug: [] for s in series}
    for art in articles:
        text = art.path.read_text(encoding="utf-8")
        body = _FRONT.sub("", text, count=1).strip()
        body = _IMG.sub(lambda m: f"![](articles/attachments/{m.group(1)})", body)
        parts.append(f"## {art.title}\n\n{body}\n")
        for slug in match_series(art.title, series, issue_date):
            members[slug].append(art)
            sdir = dest / "series" / slug
            sdir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(art.path, sdir / art.path.name)
            for img in art.images:
                (sdir / "attachments").mkdir(exist_ok=True)
                shutil.copyfile(img, sdir / "attachments" / img.name)
    (dest / "full.md").write_text("\n".join(parts), encoding="utf-8")
    meta = {
        "issue_date": issue_date,
        "article_count": len(articles),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {"pdf_sha256": _sha256(pdf_path), "cover_sha256": _sha256(cover_path)},
        "series": {slug: [a.path.stem for a in arts] for slug, arts in members.items()},
    }
    (dest / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return IssueResult(len(articles), {slug: len(arts) for slug, arts in members.items()},
                       list(articles.warnings))


def _carry_over_headlines(old: Path, new: Path) -> None:
    """The owner's reviewed headlines.md (and its images) must survive a rebuild of the issue."""
    from scripts.headlines import HEADLINES_FILE, HEADLINES_IMAGES
    if (old / HEADLINES_FILE).is_file():
        shutil.copyfile(old / HEADLINES_FILE, new / HEADLINES_FILE)
    if (old / HEADLINES_IMAGES).is_dir():
        shutil.copytree(old / HEADLINES_IMAGES, new / HEADLINES_IMAGES)


def rebuild_series(issue_dir: Path, series: list[Series]) -> IssueResult:
    """Re-derive issues/<date>/series/ and meta.json's series list from the issue's own articles/.

    Use it after editing config/series.yaml (for example a new cover story) without the PDF.
    Nothing else in the issue folder (cover, full.md, headlines.md) is touched.
    """
    issue_dir = Path(issue_dir)
    issue_date = issue_dir.name
    arts_dir = issue_dir / "articles"
    meta_path = issue_dir / "meta.json"
    if not arts_dir.is_dir() or not meta_path.is_file():
        raise IssueError(f"{issue_dir} is not a converted issue folder (articles/ or meta.json missing)")
    stage = Path(tempfile.mkdtemp(prefix=".series.new-", dir=issue_dir))
    members: dict[str, list[str]] = {s.slug: [] for s in series}
    try:
        for md in sorted(arts_dir.glob("*.md")):
            text = md.read_text(encoding="utf-8")
            m = _FRONT_BLOCK.match(text)
            title = (yaml.safe_load(m.group(1)) or {}).get("title") if m else None
            if not isinstance(title, str):
                continue
            for slug in match_series(title, series, issue_date):
                members[slug].append(md.stem)
                sdir = stage / slug
                sdir.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(md, sdir / md.name)
                for name in dict.fromkeys(_IMG.findall(text)):
                    src = arts_dir / "attachments" / name
                    if src.is_file():
                        (sdir / "attachments").mkdir(exist_ok=True)
                        shutil.copyfile(src, sdir / "attachments" / name)
        final, backup = issue_dir / "series", issue_dir / ".series.old"
        shutil.rmtree(backup, ignore_errors=True)
        if final.exists():
            os.replace(final, backup)
        os.replace(stage, final)
        shutil.rmtree(backup, ignore_errors=True)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["series"] = members
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return IssueResult(meta.get("article_count", 0), {k: len(v) for k, v in members.items()})


def build_issue(pdf_path: Path, cover_path: Path, issue_date: str, out_root: Path,
                series_path: Path) -> IssueResult:
    pdf_path, cover_path, out_root = Path(pdf_path), Path(cover_path), Path(out_root)
    if not pdf_path.is_file():
        raise IssueError(f"PDF not found: {pdf_path}")
    _check_cover(cover_path)
    series = load_series(series_path)
    out_root.mkdir(parents=True, exist_ok=True)
    final = out_root / issue_date
    stage = Path(tempfile.mkdtemp(prefix=f".{issue_date}.new-", dir=out_root))
    backup = out_root / f".{issue_date}.old"
    try:
        result = _build(pdf_path, cover_path, issue_date, series, stage)
        _carry_over_headlines(final, stage)
        shutil.rmtree(backup, ignore_errors=True)
        moved = False
        if final.exists():
            os.replace(final, backup)
            moved = True
        try:
            os.replace(stage, final)
        except OSError:
            if moved:
                os.replace(backup, final)
            raise
        shutil.rmtree(backup, ignore_errors=True)
        return result
    finally:
        shutil.rmtree(stage, ignore_errors=True)
