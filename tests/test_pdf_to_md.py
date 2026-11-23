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
    assert fm["id"] == arts[0].id == "2026-11-01/tea-and-sympathy"
    assert arts[0].path.name == "tea-and-sympathy.md"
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
    assert arts[1].images[0].name == "2026-11-01_dragons-and-data-p4-1.png"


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


# digits are normalised away by furniture detection, so make page text differ by letters
_LETTERS = str.maketrans('0123456789', 'abcdefghij')


def _dup_pdf(path, titles):
    import pymupdf
    from tests.conftest import _page
    doc = pymupdf.open()
    n = 0  # bodies must exceed the 800-char stub threshold of _prune_index_stubs
    for i, t in enumerate(titles, start=1):
        n += 1
        _page(doc, "BRITAIN", t, f"LEFT{i} alpha beta.", f"RIGHT{i} gamma delta.", n)
        for j in range(2):  # body pages keep the repeated title below the furniture threshold
            n += 1
            _page(doc, "", "", f"LEFT{i}{j}".translate(_LETTERS) + " " + "one two. " * 40, f"RIGHT{i}{j}".translate(_LETTERS) + " " + "three four. " * 40, n, with_head=False)
    doc.save(path)
    doc.close()
    return path


def test_slug_collisions_get_deterministic_suffixes(tmp_path):
    pdf = _dup_pdf(tmp_path / "d.pdf", ["Same title"] * 3)
    out = tmp_path / "out"
    arts = convert_pdf(pdf, out, "2026-11-01")
    slugs = ["same-title", "same-title-2", "same-title-3"]
    assert [a.path.name for a in arts] == [s + ".md" for s in slugs]
    assert [a.id for a in arts] == ["2026-11-01/" + s for s in slugs]
    assert all(a.path.exists() for a in arts)
    again = convert_pdf(pdf, out, "2026-11-01")
    assert [a.path for a in again] == [a.path for a in arts]


def test_natural_title_does_not_collide_with_generated_suffix(tmp_path):
    pdf = _dup_pdf(tmp_path / "d.pdf", ["Foo", "Foo", "Foo 2"])
    arts = convert_pdf(pdf, tmp_path / "out", "2026-11-01")
    slugs = [a.path.stem for a in arts]
    assert slugs == ["foo", "foo-2", "foo-2-2"]
    assert len(set(a.id for a in arts)) == 3


def test_result_is_a_list_with_issue_level_skipped_pages(synthetic_pdf, tmp_path):
    result = convert_pdf(synthetic_pdf, tmp_path / "out", "2026-11-01")
    assert isinstance(result, list) and len(result) == 2
    assert result.skipped_pages == [] and result.all_skipped_pages() == [4]


def test_wrapped_sentence_rejoined_even_when_next_half_is_capitalised():
    from scripts.pdf_to_md import continues, suspect_paragraphs
    first = "Counting continued in Alaska's close Senate race, where the"
    assert continues(first, "Democrat holds a narrow lead over the Republican.")
    assert continues("short and", "lower case goes on")
    assert not continues(first + " end.", "Democrat holds a lead.")        # finished sentence
    assert not continues("But not necessarily a financial cataclysm", "COULD THE news be dramatic?")
    assert not continues("Short subtitle", "Next paragraph starts here.")   # too short: a subtitle
    assert not continues(first, "Editor's note: Jensen Huang resigned.")
    assert suspect_paragraphs([first, "A finished sentence that is long enough to count here."]) == [first]
