"""Check the built site.

Every article under content/ has a dist page with a Takeaways heading, and every issues/<date>/headlines.md has a Weekly headlines page with one; covers of listed issues
exist; raw issue text and downloads are not published; the Full Text Edition exists only with
--full-edition; titles are unique; internal links resolve; no unrendered front matter.

Usage: python scripts/check_site.py [--dist site/dist] [--full-edition]
"""
from __future__ import annotations

import argparse
import os
import re
from html import unescape
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
_TAKEAWAYS = re.compile(r"<h[1-6][^>]*>\s*Takeaways\s*</h[1-6]>", re.IGNORECASE)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_LINK = re.compile(r"""\b(?:href|src)\s*=\s*["']([^"']*)["']""", re.IGNORECASE)
_SCRIPT = re.compile(r"<(script|style)\b.*?</\1>", re.IGNORECASE | re.DOTALL)
_FRONT = re.compile(r"(?:^|>)\s*---\s*\n\s*[A-Za-z_]+:")
# Rendered artefacts only: `>undefined<`, `="undefined"`, and URL paths with an `undefined` segment.
_UNDEFINED = re.compile(r"""(?:>\s*undefined\s*<|=\s*["']undefined["']|/undefined(?:["'/?#\s>]|$))""")
_COVER = re.compile(r"/issues/(\d{4}-\d{2}-\d{2})/cover\.jpg")
_LOC = re.compile(r"<loc>\s*([^<]*?)\s*</loc>")
_RAW_SEGMENTS = {"articles", "series"}


def article_ids(content: Path) -> list[str]:
    """`<issue>/<slug>` for each content/<issue>/<slug>/index.md, ignoring dot-directories."""
    ids = []
    for index in sorted(content.glob("*/*/index.md")):
        rel = index.relative_to(content).parts
        if any(p.startswith(".") for p in rel):
            continue
        ids.append(f"{rel[0]}/{rel[1]}")
    return ids


def _resolves(dist: Path, page: Path, link: str) -> bool:
    url = urlsplit(link)
    path = unquote(url.path)
    if not path:
        return True
    if path.startswith("/"):
        target = dist / path.lstrip("/")
    else:
        target = page.parent / path
    target = Path(os.path.normpath(target))
    if path.endswith("/") or target.is_dir():
        return (target / "index.html").is_file()
    return target.is_file()


def _check_pages(dist: Path) -> list[str]:
    problems = []
    titles: dict[str, Path] = {}
    for page in sorted(dist.rglob("*.html")):
        html = page.read_text(encoding="utf-8")
        rel = page.relative_to(dist).as_posix()
        m = _TITLE.search(html)
        if m:
            title = " ".join(m.group(1).split())
            if title in titles:
                problems.append(
                    f"duplicate <title> {title!r}: {titles[title].relative_to(dist).as_posix()} and {rel}")
            else:
                titles[title] = page
        body = _SCRIPT.sub("", html)
        if _FRONT.search(body):
            problems.append(f"literal front matter in {rel}")
        if _UNDEFINED.search(body):
            problems.append(f"literal 'undefined' in {rel}")
        for link in _LINK.findall(html):
            if not link or link.startswith(("#", "//")) or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", link):
                continue
            if not _resolves(dist, page, link):
                problems.append(f"broken link {link!r} in {rel}")
    return problems


def _check_issues(dist: Path, issues: Path | None, full_edition: bool) -> list[str]:
    problems = []
    home = dist / "index.html"
    if home.is_file():
        for date in sorted(set(_COVER.findall(home.read_text(encoding="utf-8")))):
            if not (dist / "issues" / date / "cover.jpg").is_file():
                problems.append(f"missing cover for listed issue {date}: dist/issues/{date}/cover.jpg")
    issues_dist = dist / "issues"
    if issues_dist.is_dir():
        for path in sorted(issues_dist.rglob("*")):
            rel = path.relative_to(issues_dist).parts
            if any(seg in _RAW_SEGMENTS for seg in rel):
                problems.append(f"raw issue text published: dist/issues/{'/'.join(rel)}")
        for full in sorted(issues_dist.glob("*/full")):
            if not full_edition:
                problems.append(f"Full Text Edition published without --full-edition: {full}")
    if full_edition and issues is not None and issues.is_dir():
        for md in sorted(issues.glob("*/full.md")):
            page = issues_dist / md.parent.name / "full" / "index.html"
            if not page.is_file():
                problems.append(f"missing Full Text Edition page for {md.parent.name}: {page}")
    sitemap = dist / "sitemap.xml"
    if sitemap.is_file():
        for loc in _LOC.findall(sitemap.read_text(encoding="utf-8")):
            path = urlsplit(unescape(loc)).path or "/"
            if not _resolves(dist, dist / "index.html", path):
                problems.append(f"broken sitemap entry {loc!r}")
    for path in sorted(dist.rglob("*")):
        if path.is_file() and path.suffix.lower() in {".pdf", ".md"}:
            problems.append(f"download file in dist: {path.relative_to(dist).as_posix()}")
    return problems


def check(content: Path, dist: Path, issues: Path | None = None,
          full_edition: bool = False) -> list[str]:
    ids = article_ids(content)
    if not ids:
        return [f"no articles found under {content}"]
    problems = []
    for aid in ids:
        page = dist / aid / "index.html"
        if not page.is_file():
            problems.append(f"missing page: {page}")
        elif not _TAKEAWAYS.search(page.read_text(encoding="utf-8")):
            problems.append(f"no Takeaways heading in {page}")
    if issues is not None and issues.is_dir():
        for hl in sorted(issues.glob("*/headlines.md")):
            page = dist / "issues" / hl.parent.name / "headlines" / "index.html"
            if not page.is_file():
                problems.append(f"missing Weekly headlines page: {page}")
            elif not _TAKEAWAYS.search(page.read_text(encoding="utf-8")):
                problems.append(f"no Takeaways heading in {page}")
    problems += _check_issues(dist, issues, full_edition)
    problems += _check_pages(dist)
    return problems


def full_edition_from_env(env) -> bool:
    """Two-key guard, same as site/lib/paths.mjs: both values must be exact."""
    return env.get("SITE_FULL_EDITION") == "true" and env.get("SITE_FULL_EDITION_ACCESS") == "confirmed"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dist", type=Path, default=ROOT / "site" / "dist")
    ap.add_argument("--content", type=Path, default=ROOT / "content")
    ap.add_argument("--issues", type=Path, default=ROOT / "issues")
    ap.add_argument("--full-edition", action="store_true",
                    default=full_edition_from_env(os.environ),
                    help="expect the Full Text Edition pages (mirrors SITE_FULL_EDITION=true "
                         "plus SITE_FULL_EDITION_ACCESS=confirmed)")
    args = ap.parse_args(argv)
    problems = check(args.content, args.dist, args.issues, args.full_edition)
    for p in problems:
        print(f"FAIL: {p}", file=sys.stderr)
    if problems:
        return 1
    print(f"OK: {len(article_ids(args.content))} article page(s) verified in {args.dist}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
