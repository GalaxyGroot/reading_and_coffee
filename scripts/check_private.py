"""Block private files and secrets from being committed or pushed.

Usage:
  python scripts/check_private.py --staged          # used by the pre-commit hook
  python scripts/check_private.py --range A..B      # used by the pre-push hook

Exit 0 if clean, 1 if something private was found. Matches are reported as
file names and line numbers only; secret values are never printed.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

# Paths that must never be tracked (regex on the repo-relative path).
FORBIDDEN_PATHS = [
    r"(^|/)config/ai\.yaml$",
    r"(^|/)\.env(\..*)?$",
    r"\.pdf$",
    r"(^|/)input/",
    r"(^|/)work/",
    r"(^|/)\.superpowers/",
    r"\.(pem|key|p12|pfx)$",
    r"(^|/)(credentials|secrets?)(\.[a-z]+)?$",
]

# Secret-looking text in added lines. Lines containing FAKE are test fixtures.
SECRET_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{32,}"),
    re.compile(r"(?i)api[_-]?key\s*[:=]\s*['\"][A-Za-z0-9_-]{24,}['\"]"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{30,}"),
]


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True
    ).stdout


def forbidden_paths(paths: list[str]) -> list[str]:
    return [p for p in paths if any(re.search(rx, p) for rx in FORBIDDEN_PATHS)]


def secret_lines(diff_text: str) -> list[tuple[str, int]]:
    """Return (file, line) for added lines that look like secrets. Never returns the text."""
    hits: list[tuple[str, int]] = []
    current, lineno = "?", 0
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            lineno = int(m.group(1)) - 1 if m else 0
        elif line.startswith("+") and not line.startswith("+++"):
            lineno += 1
            if "FAKE" in line:
                continue
            if any(p.search(line) for p in SECRET_PATTERNS):
                hits.append((current, lineno))
        elif not line.startswith("-"):
            lineno += 1
    return hits


def check(paths: list[str], diff_text: str) -> list[str]:
    problems = [f"private path: {p}" for p in forbidden_paths(paths)]
    problems += [f"secret-looking text: {f}:{n}" for f, n in secret_lines(diff_text)]
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--staged", action="store_true")
    g.add_argument("--range", dest="rng")
    args = ap.parse_args(argv)

    if args.staged:
        paths = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines()
        diff = _git("diff", "--cached", "-U0", "--no-color")
    else:
        paths = _git("diff", "--name-only", "--diff-filter=ACMR", args.rng).splitlines()
        diff = _git("diff", "-U0", "--no-color", args.rng)

    problems = check(paths, diff)
    if problems:
        print("BLOCKED: private files or secrets detected:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        print("Remove them from the commit (git rm --cached <file>) and add them to .gitignore.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
