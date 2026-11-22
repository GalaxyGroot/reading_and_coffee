import hashlib
import json

import pytest
import yaml

import scripts.issue as issue_mod
from scripts.cli import main
from scripts.issue import IssueError, Series, build_issue, load_series, match_series

DATE = "2026-11-01"
JPEG = b"\xff\xd8\xff\xe0" + b"fakejpegdata"


@pytest.fixture
def cover(tmp_path):
    p = tmp_path / "cover.jpg"
    p.write_bytes(JPEG)
    return p


def write_series(tmp_path, entries):
    p = tmp_path / "series.yaml"
    p.write_text(yaml.safe_dump({"series": entries}), encoding="utf-8")
    return p


@pytest.fixture
def series_cfg(tmp_path):
    return write_series(tmp_path, [
        {"slug": "tea", "name": "Tea", "titles": ["TEA AND sympathy"], "title_prefixes": [],
         "exclude_titles": []},
        {"slug": "d", "name": "D", "titles": [], "title_prefixes": ["dragons"],
         "exclude_titles": []},
        {"slug": "none", "name": "None", "titles": ["Nothing here"], "title_prefixes": [],
         "exclude_titles": []},
    ])


def test_load_series_rejects_bad_slug(tmp_path):
    p = write_series(tmp_path, [{"slug": "../x", "name": "X"}])
    with pytest.raises(IssueError):
        load_series(p)


def test_match_series_exact_prefix_and_exclude():
    s = [Series("w", "W", ["Politics"], ["The world this week"], ["KAL's cartoon"]),
         Series("p", "P", [], ["Pol"], [])]
    assert match_series("politics", s) == ["w", "p"]
    assert match_series("The World This Week: extra", s) == ["w"]
    assert match_series("Politics today", s) == ["p"]
    assert match_series("KAL’s cartoon", s) == []
    assert match_series("Unrelated", s) == []
    s2 = [Series("w", "W", [], ["KAL"], ["KAL's cartoon"])]
    assert match_series("KAL’s cartoon", s2) == []
    assert match_series("KAL on x", s2) == ["w"]


def test_load_series_repo_config():
    from scripts.cli import REPO_ROOT
    first = load_series(REPO_ROOT / "config" / "series.yaml")[0]
    assert first.slug == "the-world-this-week"
    assert first.titles == ["Politics", "Business"]
    assert "KAL’s cartoon" in first.exclude_titles


def test_build_issue_writes_expected_layout(synthetic_pdf, cover, series_cfg, tmp_path):
    out = tmp_path / "issues"
    res = build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    d = out / DATE
    assert res.article_count == 2
    assert res.series_counts == {"tea": 1, "d": 1, "none": 0}
    assert (d / "cover.jpg").read_bytes() == JPEG
    assert (d / "articles" / "tea-and-sympathy.md").is_file()
    assert (d / "articles" / "dragons-and-data.md").is_file()
    assert (d / "series" / "tea" / "tea-and-sympathy.md").is_file()
    assert not (d / "series" / "none").exists()
    assert sorted(p.name for p in out.iterdir()) == [DATE]
    full = (d / "full.md").read_text(encoding="utf-8")
    assert full.index("## Tea and sympathy") < full.index("## Dragons and data")
    assert "LEFTONE" in full and "---" not in full and "issue_date" not in full


def test_full_md_image_links_resolve_from_issue_dir(synthetic_pdf, cover, series_cfg, tmp_path):
    out = tmp_path / "issues"
    build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    d = out / DATE
    imgs = list((d / "articles" / "attachments").glob("*.png"))
    assert imgs
    for img in imgs:
        assert f"![](articles/attachments/{img.name})" in (d / "full.md").read_text(encoding="utf-8")
        assert f"![](attachments/{img.name})" not in (d / "full.md").read_text(encoding="utf-8")


def test_meta_json_fields_and_hashes(synthetic_pdf, cover, series_cfg, tmp_path):
    out = tmp_path / "issues"
    build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    meta = json.loads((out / DATE / "meta.json").read_text(encoding="utf-8"))
    assert meta["issue_date"] == DATE and meta["article_count"] == 2
    assert meta["generated_at"].endswith(("Z", "+00:00"))
    assert meta["source"] == {
        "pdf_sha256": hashlib.sha256(synthetic_pdf.read_bytes()).hexdigest(),
        "cover_sha256": hashlib.sha256(JPEG).hexdigest()}
    assert meta["series"] == {"tea": ["tea-and-sympathy"], "d": ["dragons-and-data"], "none": []}


def test_cover_must_be_jpeg(synthetic_pdf, series_cfg, tmp_path):
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"<html>404</html>")
    out = tmp_path / "issues"
    with pytest.raises(IssueError, match="JPEG"):
        build_issue(synthetic_pdf, bad, DATE, out, series_cfg)
    assert not out.exists() or list(out.iterdir()) == []
    with pytest.raises(IssueError):
        build_issue(synthetic_pdf, tmp_path / "missing.jpg", DATE, out, series_cfg)


def test_failure_leaves_no_partial_issue_dir(synthetic_pdf, cover, series_cfg, tmp_path, monkeypatch):
    out = tmp_path / "issues"
    build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    before = (out / DATE / "meta.json").read_text(encoding="utf-8")

    def boom(*a, **k):
        raise RuntimeError("conversion exploded")
    monkeypatch.setattr(issue_mod, "convert_pdf", boom)
    with pytest.raises(RuntimeError):
        build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    assert sorted(p.name for p in out.iterdir()) == [DATE]
    assert (out / DATE / "meta.json").read_text(encoding="utf-8") == before
    fresh = tmp_path / "fresh"
    with pytest.raises(RuntimeError):
        build_issue(synthetic_pdf, cover, DATE, fresh, series_cfg)
    assert list(fresh.iterdir()) == []


def test_rerun_replaces_without_stale_files(synthetic_pdf, cover, series_cfg, tmp_path):
    out = tmp_path / "issues"
    build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    stale = out / DATE / "articles" / "stale.md"
    stale.write_text("x", encoding="utf-8")
    (out / DATE / "series" / "tea" / "old.md").write_text("x", encoding="utf-8")
    build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    assert not stale.exists() and not (out / DATE / "series" / "tea" / "old.md").exists()
    assert sorted(p.name for p in out.iterdir()) == [DATE]
    assert len(list((out / DATE / "articles").glob("*.md"))) == 2


def test_empty_series_reported_with_zero_count(synthetic_pdf, cover, series_cfg, tmp_path, capsys):
    out = tmp_path / "issues"
    rc = main(["issue", str(synthetic_pdf), "--cover", str(cover), "--issue-date", DATE,
               "--out-root", str(out), "--series", str(series_cfg)])
    text = capsys.readouterr().out
    assert rc == 0
    assert "series none: 0 articles matched" in text
    assert "tea: 1" in text and "d: 1" in text
    assert not (out / DATE / "series" / "none").exists()


def test_cli_issue_error_exit_1(synthetic_pdf, series_cfg, tmp_path, capsys):
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"<html>")
    rc = main(["issue", str(synthetic_pdf), "--cover", str(bad), "--issue-date", DATE,
               "--out-root", str(tmp_path / "o"), "--series", str(series_cfg)])
    assert rc == 1 and "JPEG" in capsys.readouterr().err


def test_series_copies_match_articles(synthetic_pdf, cover, series_cfg, tmp_path):
    out = tmp_path / "issues"
    build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    d = out / DATE
    for slug, art in (("tea", "tea-and-sympathy"), ("d", "dragons-and-data")):
        assert ((d / "series" / slug / f"{art}.md").read_bytes()
                == (d / "articles" / f"{art}.md").read_bytes())


def test_rerun_keeps_reviewed_headlines(synthetic_pdf, cover, series_cfg, tmp_path):
    out = tmp_path / "issues"
    build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    (out / DATE / "headlines.md").write_text("reviewed", encoding="utf-8")
    (out / DATE / "headlines_images").mkdir()
    (out / DATE / "headlines_images" / "m.png").write_bytes(b"png")
    build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    assert (out / DATE / "headlines.md").read_text(encoding="utf-8") == "reviewed"
    assert (out / DATE / "headlines_images" / "m.png").read_bytes() == b"png"


def test_per_issue_titles_match_only_for_that_issue(tmp_path):
    cfg = tmp_path / "s.yaml"
    cfg.write_text(
        "series:\n  - slug: cover-story\n    name: Cover story\n    issues:\n"
        "      2026-11-14:\n        - Why you should expect an AI crash\n", encoding="utf-8")
    s = load_series(cfg)  # the unquoted YAML date key must still work
    assert s[0].issue_titles == {"2026-11-14": ["Why you should expect an AI crash"]}
    assert match_series("why you should expect an AI crash", s, "2026-11-14") == ["cover-story"]
    assert match_series("why you should expect an AI crash", s, "2026-11-21") == []
    assert match_series("why you should expect an AI crash", s) == []


def test_bad_issues_mapping_rejected(tmp_path):
    cfg = tmp_path / "s.yaml"
    cfg.write_text("series:\n  - slug: c\n    name: C\n    issues:\n      soon: [A]\n", encoding="utf-8")
    with pytest.raises(IssueError):
        load_series(cfg)
    cfg.write_text("series:\n  - slug: c\n    name: C\n    issues: [A]\n", encoding="utf-8")
    with pytest.raises(IssueError):
        load_series(cfg)


def test_repo_config_has_cover_story_for_2026_11_14():
    from scripts.issue import load_series as ls
    from pathlib import Path
    s = ls(Path(__file__).resolve().parent.parent / "config" / "series.yaml")
    assert match_series("Why you should expect an AI crash", s, "2026-11-14") == ["cover-story"]


def test_rebuild_series_from_existing_articles(synthetic_pdf, cover, series_cfg, tmp_path):
    from scripts.issue import rebuild_series
    out = tmp_path / "issues"
    build_issue(synthetic_pdf, cover, DATE, out, series_cfg)
    issue_dir = out / DATE
    (issue_dir / "headlines.md").write_text("keep", encoding="utf-8")
    (issue_dir / "series" / "tea" / "old.md").write_text("stale", encoding="utf-8")
    title = next(p for p in (issue_dir / "series" / "tea").glob("*.md") if p.name != "old.md").stem
    # a new series that picks that article for this issue only
    cfg = write_series(tmp_path, [{"slug": "pick", "name": "Pick", "issues": {DATE: [_title_of(issue_dir, title)]}}])
    result = rebuild_series(issue_dir, load_series(cfg))
    assert result.series_counts == {"pick": 1}
    assert (issue_dir / "series" / "pick" / f"{title}.md").is_file()
    assert not (issue_dir / "series" / "tea").exists()  # old series folders are replaced
    assert (issue_dir / "headlines.md").read_text(encoding="utf-8") == "keep"
    meta = json.loads((issue_dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["series"] == {"pick": [title]}
    assert sorted(p.name for p in issue_dir.iterdir() if p.name.startswith(".")) == []


def _title_of(issue_dir, stem):
    import re
    text = (issue_dir / "articles" / f"{stem}.md").read_text(encoding="utf-8")
    return re.search(r"^title: (.*)$", text, re.M).group(1).strip("'\"")


def test_rebuild_series_rejects_non_issue_folder(tmp_path, series_cfg):
    from scripts.issue import rebuild_series
    with pytest.raises(IssueError):
        rebuild_series(tmp_path, load_series(series_cfg))


def test_cli_series_command(synthetic_pdf, cover, series_cfg, tmp_path, capsys):
    build_issue(synthetic_pdf, cover, DATE, tmp_path / "issues", series_cfg)
    assert main(["series", DATE, "--repo", str(tmp_path), "--series", str(series_cfg)]) == 0
    assert "series tea:" in capsys.readouterr().out
    assert main(["series", "2026-01-01", "--repo", str(tmp_path), "--series", str(series_cfg)]) == 1
