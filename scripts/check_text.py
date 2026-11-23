"""Check the converted text of an issue before it is committed or released.

Errors (exit 1): full.md missing or tiny, replacement characters, a sentence still split across two
paragraphs, or too many paragraphs ending mid-sentence. Everything else is listed as a warning.

Usage: python -m scripts.check_text issues/2026-11-14 [--max-ratio 0.15] [--record]

--record saves the paragraphs still ending mid-sentence (with the start of the next one) to
config/text_review.json. Read them; real breaks go into tests/fixtures/text_cases.json as "join"
cases (and the rule is fixed), legitimate ones as "keep" cases.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from scripts.pdf_to_md import suspect_paragraphs
from scripts.text_rules import Rules, load_rules

MIN_CHARS = 5000
ROOT = Path(__file__).resolve().parent.parent
REVIEW_FILE = ROOT / "config" / "text_review.json"
MAX_RATIO = 0.15  # share of text paragraphs that may end mid-sentence (subtitles, URLs, bylines)
_SKIP = re.compile(r"^(#|!\[|https?://|//|---)|\d{4} \d{1,2}:\d{2} [AP]M")


def _paragraphs(text: str) -> list[str]:
    return [p for p in _raw(text) if not _SKIP.search(p)]


def _raw(text: str) -> list[str]:
    return [p.strip() for p in text.split(chr(10) * 2) if p.strip()]


def _pairs(text: str) -> list[tuple[str, str]]:
    """Neighbouring body paragraphs; a heading, image or URL line is a barrier between articles."""
    raw = _raw(text)
    return [(a, b) for a, b in zip(raw, raw[1:]) if not _SKIP.search(a) and not _SKIP.search(b)]


def check_issue(issue_dir: Path, max_ratio: float = MAX_RATIO,
                rules: Rules | None = None) -> tuple[list[str], list[str]]:
    full = Path(issue_dir) / "full.md"
    if not full.is_file():
        return [f"{full}: missing"], []
    rules = load_rules() if rules is None else rules
    text = full.read_text(encoding="utf-8")
    errors, warnings = [], []
    if len(text) < MIN_CHARS:
        errors.append(f"{full}: only {len(text)} characters; the conversion looks empty")
    if chr(0xFFFD) in text:
        errors.append(f"{full}: contains replacement characters (broken encoding)")
    paras = _paragraphs(text)
    odd = suspect_paragraphs(paras, rules)
    odd_set = set(odd)
    for prev, nxt in _pairs(text):
        if prev in odd_set and (nxt[:1].islower() or rules.decide(prev, nxt) == "join"):
            errors.append(f"sentence split across paragraphs: ...{prev[-40:]!r} / {nxt[:40]!r}")
    ratio = len(odd) / len(paras) if paras else 0.0
    if ratio > max_ratio:
        errors.append(f"{len(odd)} of {len(paras)} paragraphs ({ratio:.0%}) end mid-sentence; limit {max_ratio:.0%}")
    warnings += [f"ends mid-sentence: ...{p[-60:]!r}" for p in odd]
    return errors, warnings


def record_review(issue_dir: Path, path: Path = REVIEW_FILE) -> int:
    """Save the still-suspect paragraphs of an issue for later review; returns how many."""
    text = (Path(issue_dir) / "full.md").read_text(encoding="utf-8")
    odd = set(suspect_paragraphs(_paragraphs(text), load_rules()))
    items = [{"ends": a[-80:], "next": b[:60]} for a, b in _pairs(text) if a in odd]
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    data[Path(issue_dir).name] = items
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + chr(10), encoding="utf-8")
    return len(items)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("issue_dir", type=Path)
    ap.add_argument("--max-ratio", type=float, default=MAX_RATIO)
    ap.add_argument("--record", action="store_true", help="save the flagged paragraphs to config/text_review.json")
    args = ap.parse_args(argv)
    if args.record and (args.issue_dir / "full.md").is_file():
        print(f"recorded {record_review(args.issue_dir)} paragraph(s) in {REVIEW_FILE}")
    errors, warnings = check_issue(args.issue_dir, args.max_ratio)
    lines = [f"text check {args.issue_dir}: {len(errors)} error(s), {len(warnings)} warning(s)"]
    lines += [f"ERROR {e}" for e in errors] + [f"warning {w}" for w in warnings[:40]]
    if len(warnings) > 40:
        lines.append(f"... and {len(warnings) - 40} more warnings")
    if hasattr(sys.stdout, "reconfigure"):  # a legacy console codec must not crash the report
        sys.stdout.reconfigure(errors="replace")
    print(chr(10).join(lines))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### Text check\n\n```\n" + "\n".join(lines) + "\n```\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
