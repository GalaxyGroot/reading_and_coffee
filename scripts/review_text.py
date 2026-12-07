"""Local AI review of an issue's full.md: find broken paragraph breaks and learn rules from them.

The AI only sees the suspect cases (a paragraph that ends without closing punctuation plus the
next one), never the whole issue. Its verdicts become exact pair rules; its general rules are kept
only if they pass the checks in `vet_rule`. Rules are saved to config/text_rules.json, which the
converter and the GitHub text check read. Nothing here runs in GitHub.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date as _date
from pathlib import Path

from scripts.analyze import extract_json
from scripts.analysis_schema import AnalysisInvalid
from scripts.check_text import _SKIP, _raw
from scripts.pdf_to_md import suspect_paragraphs
from scripts.text_rules import Rules, RulesError, compile_regex, empty_data

PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "review_text.md"
KNOWN_CASES = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "text_cases.json"
BATCH = 40
VERDICTS = ("join", "keep", "truncated")
KINDS = {"keep_exact": "keep", "keep_next": "keep", "join_next": "join"}
TAIL, HEAD = 40, 30


@dataclass
class Case:
    id: int
    prev: str
    next: str  # "" at the end of an article


def find_cases(full_text: str, rules: Rules) -> list[Case]:
    """Suspect paragraphs of full.md with their successor (empty at an article boundary)."""
    raw = _raw(full_text)
    body = [p for p in raw if not _SKIP.search(p)]
    odd = set(suspect_paragraphs(body, rules))
    cases = []
    for i, p in enumerate(raw):
        if p not in odd or _SKIP.search(p):
            continue
        nxt = raw[i + 1] if i + 1 < len(raw) else ""
        if _SKIP.search(nxt):
            nxt = ""
        cases.append(Case(len(cases) + 1, p, nxt))
    return cases


def build_prompt(cases: list[Case]) -> str:
    lines = []
    for c in cases:
        lines.append(f"[{c.id}]\nPREV: ...{c.prev[-300:]}\nNEXT: {c.next[:300] or '(end of article)'}\n")
    return PROMPT_PATH.read_text(encoding="utf-8").replace("{{CASES}}", "\n".join(lines))


def ask(cases: list[Case], client, retries: int = 1) -> tuple[dict[int, tuple[str, str]], list[dict]]:
    """One batch: returns ({id: (verdict, reason)}, proposed rules)."""
    prompt, last = build_prompt(cases), "no attempt"
    for _ in range(retries + 1):
        try:
            data = extract_json(client.complete(prompt))
            verdicts = {}
            for v in data.get("verdicts", []):
                if v.get("verdict") in VERDICTS and isinstance(v.get("id"), int):
                    verdicts[v["id"]] = (v["verdict"], str(v.get("reason", ""))[:200])
            rules = [r for r in data.get("rules", []) if isinstance(r, dict)]
            return verdicts, rules
        except (AnalysisInvalid, AttributeError, TypeError) as e:
            last = str(e) or type(e).__name__
            prompt += "\n\nYour previous reply was rejected (" + last + "). Reply with the JSON object only."
    raise RuntimeError(f"AI reply was not usable JSON: {last}")


def _known_cases() -> dict:
    try:
        return json.loads(KNOWN_CASES.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"join": [], "keep": []}


def vet_rule(rule: dict, by_id: dict[int, Case], verdicts: dict[int, tuple[str, str]],
             known: dict | None = None) -> tuple[dict | None, str]:
    """Accept a proposed general rule only if it is safe; returns (entry or None, why not)."""
    known = known if known is not None else _known_cases()
    kind, ids = rule.get("kind"), rule.get("ids")
    if kind not in KINDS:
        return None, f"unknown kind {kind!r}"
    if not isinstance(ids, list) or not ids or not all(i in by_id for i in ids):
        return None, "ids must list cases of this issue"
    want = KINDS[kind]
    if any(verdicts.get(i, ("",))[0] != want for i in ids):
        return None, f"every covered case must have the verdict {want!r}"
    reason = str(rule.get("reason", ""))[:200]
    if kind == "keep_exact":
        text = rule.get("text")
        if not isinstance(text, str) or len(text) < 3 or any(by_id[i].prev != text for i in ids):
            return None, "text must equal the whole paragraph of every covered case"
        return {"text": text, "reason": reason}, ""
    pattern = rule.get("regex")
    try:
        rx = compile_regex(pattern)
    except RulesError as e:
        return None, str(e)
    if not pattern.startswith("^"):
        return None, "regex must start with ^"
    if not all(rx.search(by_id[i].next) for i in ids):
        return None, "regex does not match every covered case"
    opposite = "keep" if want == "join" else "join"
    clash = [c for c in by_id.values() if verdicts.get(c.id, ("",))[0] == opposite and rx.search(c.next)]
    clash += [k for k in known.get(opposite, []) if rx.search(k.get("next", ""))]
    if clash:
        return None, "regex also matches a case that needs the opposite verdict"
    return {"regex": pattern, "reason": reason}, ""


def pair_rules(cases: list[Case], verdicts: dict[int, tuple[str, str]], covered: set[int]):
    """Exact rules for every judged case that no accepted general rule covers."""
    out = {"keep_exact": [], "join_pairs": [], "keep_pairs": []}
    for c in cases:
        verdict = verdicts.get(c.id, ("",))[0]
        if c.id in covered or verdict not in ("join", "keep"):
            continue
        reason = verdicts[c.id][1]
        if not c.next:
            if verdict == "keep":
                out["keep_exact"].append({"text": c.prev, "reason": reason})
            continue
        entry = {"prev_tail": c.prev[-TAIL:], "next_head": c.next[:HEAD], "reason": reason}
        out["join_pairs" if verdict == "join" else "keep_pairs"].append(entry)
    return out


def merge_rules(data: dict, general: dict[str, list[dict]], pairs: dict[str, list[dict]],
                issue_date: str) -> int:
    """Add new entries to the rules data (no duplicates); returns how many were added."""
    added = 0
    for source in (general, pairs):
        for name, entries in source.items():
            have = {json.dumps({k: v for k, v in e.items() if k in ("text", "regex", "prev_tail", "next_head")},
                               sort_keys=True) for e in data.setdefault(name, [])}
            for e in entries:
                key = json.dumps({k: v for k, v in e.items() if k in ("text", "regex", "prev_tail", "next_head")},
                                 sort_keys=True)
                if key not in have:
                    data[name].append({**e, "added": issue_date})
                    have.add(key)
                    added += 1
    return added


@dataclass
class Review:
    cases: list[Case]
    verdicts: dict[int, tuple[str, str]]
    general: dict[str, list[dict]]
    rejected: list[tuple[dict, str]]
    pairs: dict[str, list[dict]]
    proposals: list[tuple[str, dict, list[int]]] = field(default_factory=list)  # accepted rules + case ids

    def count(self, verdict: str) -> int:
        return sum(1 for v, _ in self.verdicts.values() if v == verdict)


def review(full_text: str, rules: Rules, client, known: dict | None = None) -> Review:
    cases = find_cases(full_text, rules)
    verdicts, proposed = {}, []
    for start in range(0, len(cases), BATCH):
        chunk = cases[start:start + BATCH]
        # ids stay global: the prompt shows the real ids
        v, r = ask(chunk, client)
        verdicts.update(v)
        proposed += r
    by_id = {c.id: c for c in cases}
    general = {"keep_exact": [], "keep_next": [], "join_next": []}
    rejected, covered, proposals = [], set(), []
    for rule in proposed:
        entry, why = vet_rule(rule, by_id, verdicts, known)
        if entry is None:
            rejected.append((rule, why))
            continue
        general[rule["kind"]].append(entry)
        proposals.append((rule["kind"], entry, list(rule["ids"])))
        covered.update(rule["ids"])
    return Review(cases, verdicts, general, rejected, pair_rules(cases, verdicts, covered), proposals)


def select_rules(rv: Review, chosen: list[int]) -> None:
    """Keep only the proposed rules at these positions; cases of the others fall back to pair rules."""
    general = {"keep_exact": [], "keep_next": [], "join_next": []}
    covered: set[int] = set()
    for i in chosen:
        kind, entry, ids = rv.proposals[i]
        general[kind].append(entry)
        covered.update(ids)
    rv.general = general
    rv.pairs = pair_rules(rv.cases, rv.verdicts, covered)


def join_paragraphs(full_text: str, rv: Review) -> tuple[str, int]:
    """Fix full.md in place: merge every pair the AI judged 'join' (no PDF needed). Returns (text, joins)."""
    nl, done = chr(10) * 2, 0
    for c in rv.cases:
        if rv.verdicts.get(c.id, ("",))[0] != "join" or not c.next:
            continue
        old = c.prev + nl + c.next
        if old in full_text:
            full_text = full_text.replace(old, c.prev + " " + c.next, 1)
            done += 1
    return full_text, done


def apply_review(rv: Review, data: dict | None = None, issue_date: str | None = None) -> tuple[dict, int]:
    data = data if data is not None else empty_data()
    added = merge_rules(data, rv.general, rv.pairs, issue_date or _date.today().isoformat())
    return data, added
