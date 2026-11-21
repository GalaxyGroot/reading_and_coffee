import yaml

from scripts.pdf_to_md import convert_pdf, slugify


def _split(path):
    text = path.read_text(encoding="utf-8")
    _, fm, body = text.split("---\n", 2)
    return yaml.safe_load(fm), body


def test_splits_two_articles(synthetic_pdf, tmp_path):
    out = tmp_path / "out"
    arts = convert_pdf(synthetic_pdf, out, "2026-11-01")
    assert [a.title for a in arts] == ["Tea and sympathy", "Dragons and data"]
    assert [a.section for a in arts] == ["BRITAIN", "CHINA"]
    assert (out / "tea-and-sympathy.md").exists()
    assert (out / "dragons-and-data.md").exists()


def test_front_matter_has_id_and_issue_date(synthetic_pdf, tmp_path):
    arts = convert_pdf(synthetic_pdf, tmp_path / "out", "2026-11-01")
    fm, _ = _split(arts[0].path)
    assert set(fm) >= {"title", "section", "issue_date", "id", "source"}
    assert str(fm["issue_date"]) == "2026-11-01"
    assert fm["id"] == arts[0].id and fm["id"]
    assert fm["source"] == "issue.pdf"


def test_footer_and_page_numbers_excluded(synthetic_pdf, tmp_path):
    arts = convert_pdf(synthetic_pdf, tmp_path / "out", "2026-11-01")
    for a in arts:
        _, body = _split(a.path)
        assert "NOVEMBER 1ST" not in body
        assert "ECONOMIST" not in body
        assert not any(line.strip().isdigit() for line in body.splitlines())


def test_two_column_reading_order(synthetic_pdf, tmp_path):
    arts = convert_pdf(synthetic_pdf, tmp_path / "out", "2026-11-01")
    _, body = _split(arts[0].path)
    order = [body.index(k) for k in ("LEFTONE", "RIGHTONE", "LEFTTWO", "RIGHTTWO")]
    assert order == sorted(order)


def test_image_only_page_reported_skipped(synthetic_pdf, tmp_path):
    arts = convert_pdf(synthetic_pdf, tmp_path / "out", "2026-11-01")
    assert arts[0].skipped_pages == []
    assert arts[1].skipped_pages == [4]
    assert len(arts[1].images) == 1 and arts[1].images[0].exists()
    assert arts[1].images[0].parent.name == "attachments"


def test_rerun_does_not_duplicate_articles(synthetic_pdf, tmp_path):
    out = tmp_path / "out"
    first = convert_pdf(synthetic_pdf, out, "2026-11-01")
    files1 = sorted(p.name for p in out.rglob("*") if p.is_file())
    second = convert_pdf(synthetic_pdf, out, "2026-11-01")
    files2 = sorted(p.name for p in out.rglob("*") if p.is_file())
    assert files1 == files2
    assert [a.path for a in first] == [a.path for a in second]


def test_slugify_and_collisions(tmp_path):
    assert slugify("Tea & Sympathy!") == "tea-sympathy"
    assert slugify("???") == "untitled"
