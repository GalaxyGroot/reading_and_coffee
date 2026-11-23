"""Learned text rules: how to treat paragraph breaks the PDF converter cannot decide alone.

The file config/text_rules.json is written by the local AI review (`review-text`) after the owner
approves it, and read by the converter and by the GitHub text check. No AI runs in GitHub.

Lists in the file (all optional):
  keep_exact  [{"text"}]            a paragraph that legitimately ends without punctuation
  keep_next   [{"regex"}]           a paragraph matching this starts a NEW paragraph
  join_next   [{"regex"}]           a paragraph matching this CONTINUES the previous one
  join_pairs  [{"prev_tail","next_head"}]   one exact pair that must be joined
  keep_pairs  [{"prev_tail","next_head"}]   one exact pair that must stay apart
Every entry may carry "reason", "added" and "examples" for humans.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES_FILE = ROOT / "config" / "text_rules.json"
MAX_REGEX = 120
LISTS = ("keep_exact", "keep_next", "join_next", "join_pairs", "keep_pairs")


class RulesError(Exception):
    """The rules file is unusable; the message is safe to print."""


@dataclass
class Rules:
    keep_exact: set[str] = field(default_factory=set)
    keep_next: list[re.Pattern] = field(default_factory=list)
    join_next: list[re.Pattern] = field(default_factory=list)
    join_pairs: list[tuple[str, str]] = field(default_factory=list)
    keep_pairs: list[tuple[str, str]] = field(default_factory=list)

    def decide(self, prev: str, nxt: str) -> str | None:
        """'join', 'keep', or None when no learned rule applies."""
        for tail, head in self.join_pairs:
            if prev.endswith(tail) and nxt.startswith(head):
                return "join"
        for tail, head in self.keep_pairs:
            if prev.endswith(tail) and nxt.startswith(head):
                return "keep"
        if any(p.search(nxt) for p in self.keep_next):
            return "keep"
        if any(p.search(nxt) for p in self.join_next):
            return "join"
        return None


def compile_regex(pattern: str) -> re.Pattern:
    if not isinstance(pattern, str) or not pattern or len(pattern) > MAX_REGEX:
        raise RulesError(f"regex must be 1-{MAX_REGEX} characters: {pattern!r}")
    try:
        return re.compile(pattern)
    except re.error as e:
        raise RulesError(f"bad regex {pattern!r}: {e}") from None


def empty_data() -> dict:
    return {"version": 1, **{name: [] for name in LISTS}}


def parse_rules(data: dict) -> Rules:
    if not isinstance(data, dict):
        raise RulesError("rules file must be a JSON object")
    rules = Rules()
    for name in LISTS:
        entries = data.get(name, [])
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            raise RulesError(f"'{name}' must be a list of objects")
        for e in entries:
            if name == "keep_exact":
                if not isinstance(e.get("text"), str) or not e["text"]:
                    raise RulesError("keep_exact entries need a non-empty 'text'")
                rules.keep_exact.add(e["text"])
            elif name in ("keep_next", "join_next"):
                getattr(rules, name).append(compile_regex(e.get("regex")))
            else:
                tail, head = e.get("prev_tail"), e.get("next_head")
                if not (isinstance(tail, str) and tail and isinstance(head, str) and head):
                    raise RulesError(f"{name} entries need 'prev_tail' and 'next_head'")
                getattr(rules, name).append((tail, head))
    return rules


def load_data(path: Path = RULES_FILE) -> dict:
    path = Path(path)
    if not path.is_file():
        return empty_data()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise RulesError(f"cannot read {path}: {e}") from None
    parse_rules(data)  # validate
    return {**empty_data(), **data}


def load_rules(path: Path = RULES_FILE) -> Rules:
    return parse_rules(load_data(path))


def save_data(data: dict, path: Path = RULES_FILE) -> None:
    parse_rules(data)  # never write a file the converter cannot read
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + chr(10), encoding="utf-8")
