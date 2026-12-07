import json

import pytest

from scripts.cli import main
from scripts.pdf_to_md import continues, suspect_paragraphs
from scripts.review_text import apply_review, find_cases, review, vet_rule
from scripts.text_rules import Rules, RulesError, load_data, load_rules, parse_rules, save_data

DATE = "2026-11-14"
GOOD = "\n\n".join(f"Paragraph number {i} is a complete sentence about something real." for i in range(120))
SPLIT = "The party would rather unite the so-called black parties with MK and the"
LABEL = "Read the rest of our cover package for the whole argument on this"
CUT = "Each peak is relatively AI-proof. Owned by Google, YouTube offers"
FULL = (f"## A\n\n{GOOD}\n\n{SPLIT}\n\nEFF. But that would lead to a worse outcome.\n\n"
        f"{LABEL}\n\nSomething else starts here.\n\n## B\n\n{CUT}\n")

REPLY = {
    "verdicts": [{"id": 1, "verdict": "join", "reason": "acronym starts the next half"},
                 {"id": 2, "verdict": "keep", "reason": "label"},
                 {"id": 3, "verdict": "truncated", "reason": "article ends"}],
    "rules": [{"kind": "join_next", "regex": "^[A-Z]{2,}\\.", "reason": "acronym", "ids": [1]},
              {"kind": "keep_exact", "text": LABEL, "reason": "label", "ids": [2]}],
}


class Fake:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def complete(self, prompt):
        self.prompts.append(prompt)
        return self.reply if isinstance(self.reply, str) else json.dumps(self.reply)


def test_finds_only_suspect_paragraphs_with_their_next():
    cases = find_cases(FULL, Rules())
    assert [c.id for c in cases] == [1, 2, 3]
    assert cases[0].next.startswith("EFF.") and cases[2].next == ""  # article end


def test_review_vets_rules_and_builds_pairs():
    fake = Fake(REPLY)
    rv = review(FULL, Rules(), fake, known={"join": [], "keep": []})
    assert "EFF" not in fake.prompts[0].split("CASES:")[0]
    assert [e["regex"] for e in rv.general["join_next"]] == ["^[A-Z]{2,}\\."]
    assert [e["text"] for e in rv.general["keep_exact"]] == [LABEL]
    assert rv.count("truncated") == 1 and not rv.rejected
    assert not rv.pairs["join_pairs"] and not rv.pairs["keep_pairs"]  # covered by general rules


def test_unusable_rule_falls_back_to_a_pair_rule():
    bad = {**REPLY, "rules": [{"kind": "join_next", "regex": "^NOPE", "ids": [1]}]}
    rv = review(FULL, Rules(), Fake(bad), known={"join": [], "keep": []})
    assert rv.rejected and "does not match" in rv.rejected[0][1]
    assert rv.pairs["join_pairs"][0]["next_head"].startswith("EFF.")


def test_over_broad_rule_is_rejected_by_known_cases():
    cases = find_cases(FULL, Rules())
    by_id = {c.id: c for c in cases}
    verdicts = {1: ("join", ""), 2: ("keep", ""), 3: ("truncated", "")}
    rule = {"kind": "join_next", "regex": "^[A-Z]", "ids": [1]}
    known = {"join": [], "keep": [{"prev": "x", "next": "Editor's note: resigned."}]}
    entry, why = vet_rule(rule, by_id, verdicts, known)
    assert entry is None and "opposite" in why
    assert vet_rule({"kind": "join_next", "regex": "EFF", "ids": [1]}, by_id, verdicts, known)[0] is None  # no ^
    assert vet_rule({"kind": "join_next", "regex": "^EFF", "ids": [2]}, by_id, verdicts, known)[0] is None  # wrong verdict
    assert vet_rule({"kind": "bogus", "ids": [1]}, by_id, verdicts, known)[0] is None


def test_garbled_reply_is_retried_then_fails():
    class Bad(Fake):
        pass
    with pytest.raises(RuntimeError):
        review(FULL, Rules(), Bad("not json"))


def test_saved_rules_change_the_converter_decision(tmp_path):
    rv = review(FULL, Rules(), Fake(REPLY), known={"join": [], "keep": []})
    data, added = apply_review(rv, None, DATE)
    assert added == 2
    path = tmp_path / "rules.json"
    save_data(data, path)
    rules = load_rules(path)
    assert continues(SPLIT, "EFF. But that would lead to a worse outcome.", rules)
    assert not continues(LABEL, "Something else starts here.", rules)
    assert LABEL not in suspect_paragraphs([LABEL], rules)
    assert apply_review(rv, load_data(path), DATE)[1] == 0  # saving twice adds nothing


def test_rules_file_is_validated(tmp_path):
    with pytest.raises(RulesError):
        parse_rules({"join_next": [{"regex": "("}]})
    with pytest.raises(RulesError):
        parse_rules({"keep_exact": [{"text": ""}]})
    with pytest.raises(RulesError):
        parse_rules({"join_pairs": [{"prev_tail": "x"}]})
    assert load_rules(tmp_path / "absent.json").decide("a", "b") is None


def test_cli_review_saves_after_confirmation(tmp_path, monkeypatch, capsys):
    repo = tmp_path / "repo"
    (repo / "issues" / DATE).mkdir(parents=True)
    (repo / "issues" / DATE / "full.md").write_text(FULL, encoding="utf-8")
    rules = tmp_path / "rules.json"
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    code = main(["review-text", DATE, "--repo", str(repo), "--rules", str(rules)], client=Fake(REPLY))
    out = capsys.readouterr().out
    assert code == 0 and "3 suspect" in out and "rebuild the issue from its PDF" in out
    assert load_rules(rules).decide(SPLIT, "EFF. But") == "join"


def test_cli_decline_saves_nothing(tmp_path, monkeypatch, capsys):
    repo = tmp_path / "repo"
    (repo / "issues" / DATE).mkdir(parents=True)
    (repo / "issues" / DATE / "full.md").write_text(FULL, encoding="utf-8")
    rules = tmp_path / "rules.json"
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    assert main(["review-text", DATE, "--repo", str(repo), "--rules", str(rules)], client=Fake(REPLY)) == 1
    assert not rules.exists()


def test_cli_clean_issue_and_missing_issue(tmp_path, capsys):
    repo = tmp_path / "repo"
    (repo / "issues" / DATE).mkdir(parents=True)
    (repo / "issues" / DATE / "full.md").write_text(GOOD, encoding="utf-8")
    fake = Fake(REPLY)
    assert main(["review-text", DATE, "--repo", str(repo), "--rules", str(tmp_path / "r.json")], client=fake) == 0
    assert not fake.prompts and "Nothing to review" in capsys.readouterr().out
    assert main(["review-text", "2026-12-01", "--repo", str(repo)], client=fake) == 1


def test_unticked_rules_fall_back_to_pair_rules():
    from scripts.review_text import select_rules
    rv = review(FULL, Rules(), Fake(REPLY), known={"join": [], "keep": []})
    assert len(rv.proposals) == 2 and rv.proposals[0][0] == "join_next" and rv.proposals[0][2] == [1]
    select_rules(rv, [1])  # keep only the keep_exact rule
    assert not rv.general["join_next"] and rv.general["keep_exact"]
    assert [p["next_head"] for p in rv.pairs["join_pairs"]][0].startswith("EFF.")
    select_rules(rv, [0, 1])
    assert rv.general["join_next"] and not rv.pairs["join_pairs"]


def test_join_paragraphs_fixes_full_text_without_the_pdf():
    from scripts.review_text import join_paragraphs
    rv = review(FULL, Rules(), Fake(REPLY), known={"join": [], "keep": []})
    fixed, n = join_paragraphs(FULL, rv)
    assert n == 1 and f"{SPLIT} EFF. But that would lead to a worse outcome." in fixed
    assert f"{LABEL}\n\nSomething else starts here." in fixed  # 'keep' and 'truncated' stay untouched
    assert join_paragraphs(fixed, rv)[1] == 0  # running it twice changes nothing
