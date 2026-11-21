"""Check the built site: every article under content/ has a dist page with a Takeaways heading.

Usage: python scripts/check_site.py [--dist site/dist]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_TAKEAWAYS = re.compile(r"<h[1-6][^>]*>\s*Takeaways\s*</h[1-6]>", re.IGNORECASE)


def article_ids(content: Path) -> list[str]:
    """`<issue>/<slug>` for each content/<issue>/<slug>/index.md, ignoring dot-directories."""
    ids = []
    for index in sorted(content.glob("*/*/index.md")):
        rel = index.relative_to(content).parts
        if any(p.startswith(".") for p in rel):
            continue
        ids.append(f"{rel[0]}/{rel[1]}")
    return ids


def check(content: Path, dist: Path) -> list[str]:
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
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dist", type=Path, default=ROOT / "site" / "dist")
    ap.add_argument("--content", type=Path, default=ROOT / "content")
    args = ap.parse_args(argv)
    problems = check(args.content, args.dist)
    for p in problems:
        print(f"FAIL: {p}", file=sys.stderr)
    if problems:
        return 1
    print(f"OK: {len(article_ids(args.content))} article page(s) verified in {args.dist}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
