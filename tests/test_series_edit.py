import shutil
from pathlib import Path

import pytest

from scripts.cli import main
from scripts.issue import load_series
from scripts.series_edit import add_cover_titles, unmatched_titles

REAL = Path(__file__).resolve().parent.parent / "config" / "series.yaml"


@pytest.fixture
def cfg(tmp_path):
    p = tmp_path / "series.yaml"
    shutil.copyfile(REAL, p)
    return p


def cover(path, date):
    return next(s for s in load_series(path) if s.slug == "cover-story").issue_titles.get(date)


def test_adds_a_new_issue_and_keeps_the_others_and_comments(cfg):
    before = cfg.read_text(encoding="utf-8")
    add_cover_titles(cfg, "2026-11-21", ["Why it's \"complicated\"", "Second title"])
    assert cover(cfg, "2026-11-21") == ['Why it\'s "complicated"', "Second title"]
    assert cover(cfg, "2026-11-14") and cover(cfg, "2026-11-07")
    assert "# The cover story of each issue" in cfg.read_text(encoding="utf-8")
    assert [s.slug for s in load_series(cfg)] == ["the-world-this-week", "cover-story"]
    assert before.splitlines()[0] == cfg.read_text(encoding="utf-8").splitlines()[0]


def test_replaces_an_existing_date_only(cfg):
    add_cover_titles(cfg, "2026-11-14", ["Only one now"])
    assert cover(cfg, "2026-11-14") == ["Only one now"]
    assert len(cover(cfg, "2026-11-07")) == 2


def test_creates_the_issues_key_when_missing(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("series:\n  - slug: cover-story\n    name: Cover story\n", encoding="utf-8")
    add_cover_titles(p, "2026-11-21", ["A title"])
    assert cover(p, "2026-11-21") == ["A title"]


def test_errors(tmp_path, cfg):
    from scripts.issue import IssueError
    with pytest.raises(IssueError):
        add_cover_titles(cfg, "2026-11-21", ["", "  "])
    p = tmp_path / "x.yaml"
    p.write_text("series:\n  - slug: other\n    name: Other\n", encoding="utf-8")
    with pytest.raises(IssueError):
        add_cover_titles(p, "2026-11-21", ["t"])


def test_unmatched_titles_uses_converted_articles(tmp_path):
    arts = tmp_path / "2026-11-21" / "articles"
    arts.mkdir(parents=True)
    (arts / "a.md").write_text("---\ntitle: Trump’s humiliation\nid: x\n---\n\nbody\n", encoding="utf-8")
    assert unmatched_titles(tmp_path / "2026-11-21", ["Trump's humiliation", "Other"]) == ["Other"]
    assert unmatched_titles(tmp_path / "nope", ["x"]) == []


def test_cli_asks_for_titles(cfg, tmp_path, monkeypatch, capsys):
    answers = iter(["First title", "Second title", ""])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert main(["cover", "2026-11-21", "--series", str(cfg), "--repo", str(tmp_path)]) == 0
    assert cover(cfg, "2026-11-21") == ["First title", "Second title"]
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    assert main(["cover", "2026-11-22", "--series", str(cfg), "--repo", str(tmp_path)]) == 1
    assert main(["cover", "2026-11-23", "--title", "Via flag", "--series", str(cfg), "--repo", str(tmp_path)]) == 0
    assert cover(cfg, "2026-11-23") == ["Via flag"]
