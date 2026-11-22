from scripts.check_site import check, main


def _content(tmp_path):
    c = tmp_path / "content"
    (c / "2026-01-03" / "a").mkdir(parents=True)
    (c / "2026-01-03" / "a" / "index.md").write_text("x")
    (c / "2026-01-03" / ".a.old").mkdir()
    (c / "2026-01-03" / ".a.old" / "index.md").write_text("x")
    return c


def _page(dist, html):
    p = dist / "2026-01-03" / "a"
    p.mkdir(parents=True)
    (p / "index.html").write_text(html, encoding="utf-8")


def test_ok(tmp_path):
    c, d = _content(tmp_path), tmp_path / "dist"
    _page(d, '<h2 id="takeaways">Takeaways</h2>')
    assert check(c, d) == []
    assert main(["--dist", str(d), "--content", str(c), "--issues", str(tmp_path / "issues")]) == 0


def test_missing_page(tmp_path, capsys):
    c, d = _content(tmp_path), tmp_path / "dist"
    d.mkdir()
    assert main(["--dist", str(d), "--content", str(c), "--issues", str(tmp_path / "issues")]) == 1
    assert "missing page" in capsys.readouterr().err


def test_missing_heading(tmp_path):
    c, d = _content(tmp_path), tmp_path / "dist"
    _page(d, "<h2>Key Points</h2>")
    assert "Takeaways" in check(c, d)[0]


# --- issue pages, covers, editions, link integrity ---

def _site(tmp_path, with_full=False):
    """A minimal healthy dist plus matching content/ and issues/ folders."""
    c, d, i = _content(tmp_path), tmp_path / "dist", tmp_path / "issues"
    _page(d, "<title>Article A</title><h2>Takeaways</h2>")
    (i / "2026-01-03").mkdir(parents=True)
    (i / "2026-01-03" / "full.md").write_text("## A\n\ntext\n")
    (d / "issues" / "2026-01-03").mkdir(parents=True)
    (d / "issues" / "2026-01-03" / "cover.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    (d / "issues" / "2026-01-03" / "index.html").write_text(
        "<title>Issue</title><a href='/'>home</a>", encoding="utf-8")
    (d / "index.html").write_text(
        "<title>Home</title><a href='/issues/2026-01-03/'>x</a>"
        "<img src='/issues/2026-01-03/cover.jpg'>", encoding="utf-8")
    if with_full:
        f = d / "issues" / "2026-01-03" / "full"
        f.mkdir()
        (f / "index.html").write_text("<title>Full</title>", encoding="utf-8")
    return c, d, i


def _run(c, d, i, full=False):
    return check(c, d, issues=i, full_edition=full)


def test_healthy_site_ok(tmp_path):
    c, d, i = _site(tmp_path)
    assert _run(c, d, i) == []


def test_raw_issue_text_must_not_be_published(tmp_path):
    c, d, i = _site(tmp_path)
    for seg in ("articles", "series"):
        p = d / "issues" / "2026-01-03" / seg
        p.mkdir()
        (p / "x.html").write_text("raw")
    problems = _run(c, d, i)
    assert any("articles" in p for p in problems)
    assert any("series" in p for p in problems)


def test_missing_cover_flagged(tmp_path):
    c, d, i = _site(tmp_path)
    (d / "issues" / "2026-01-03" / "cover.jpg").unlink()
    assert any("cover" in p for p in _run(c, d, i))


def test_duplicate_title_flagged(tmp_path):
    c, d, i = _site(tmp_path)
    (d / "issues" / "2026-01-03" / "index.html").write_text(
        "<title>Home</title>", encoding="utf-8")
    assert any("duplicate <title>" in p for p in _run(c, d, i))


def test_broken_internal_link_flagged(tmp_path):
    c, d, i = _site(tmp_path)
    (d / "issues" / "2026-01-03" / "index.html").write_text(
        "<title>Issue</title><a href='/nowhere/'>x</a><a href='https://example.com/'>ok</a>",
        encoding="utf-8")
    problems = _run(c, d, i)
    assert any("broken link" in p and "/nowhere/" in p for p in problems)
    assert not any("example.com" in p for p in problems)


def test_full_edition_env_needs_both_keys():
    from scripts.check_site import full_edition_from_env as f
    assert not f({})
    assert not f({"SITE_FULL_EDITION": "true"})
    assert not f({"SITE_FULL_EDITION_ACCESS": "confirmed"})
    assert not f({"SITE_FULL_EDITION": "true", "SITE_FULL_EDITION_ACCESS": "yes"})
    assert not f({"SITE_FULL_EDITION": "1", "SITE_FULL_EDITION_ACCESS": "confirmed"})
    assert f({"SITE_FULL_EDITION": "true", "SITE_FULL_EDITION_ACCESS": "confirmed"})


def test_full_edition_absent_by_default(tmp_path):
    c, d, i = _site(tmp_path, with_full=True)
    full = d / "issues" / "2026-01-03" / "full"
    assert _run(c, d, i) == [f"Full Text Edition published without --full-edition: {full}"]


def test_full_edition_present_when_flag_given(tmp_path):
    c, d, i = _site(tmp_path, with_full=True)
    assert _run(c, d, i, full=True) == []
    # flag on but an issue with full.md lacks its page
    c, d, i = _site(tmp_path / "b")
    assert any("full" in p for p in _run(c, d, i, full=True))


def test_download_files_flagged(tmp_path):
    c, d, i = _site(tmp_path)
    (d / "issue.pdf").write_bytes(b"%PDF")
    (d / "full.md").write_text("x")
    problems = _run(c, d, i)
    assert any("issue.pdf" in p for p in problems)
    assert any("full.md" in p for p in problems)


def test_undefined_in_prose_not_flagged(tmp_path):
    c, d, i = _site(tmp_path)
    (d / "issues" / "2026-01-03" / "index.html").write_text(
        "<title>Issue</title><p>the border remains undefined</p>", encoding="utf-8")
    assert _run(c, d, i) == []


def test_undefined_artefacts_flagged(tmp_path):
    c, d, i = _site(tmp_path)
    page = d / "issues" / "2026-01-03" / "index.html"
    for html in ("<h1>undefined</h1>", '<a href="/undefined/">x</a>', '<a href="/a/undefined">x</a>',
                 '<div data-x="undefined"></div>'):
        page.write_text(f"<title>Issue</title>{html}", encoding="utf-8")
        assert any("undefined" in p for p in _run(c, d, i)), html


def test_front_matter_and_undefined_flagged(tmp_path):
    c, d, i = _site(tmp_path)
    (d / "issues" / "2026-01-03" / "index.html").write_text(
        "<title>Issue</title><p>---\ntitle: x</p><p>undefined</p><h2>undefined</h2>", encoding="utf-8")
    problems = _run(c, d, i)
    assert any("front matter" in p for p in problems)
    assert any("undefined" in p for p in problems)


def test_sitemap_entry_without_page_flagged(tmp_path):
    c, d, i = _site(tmp_path)
    (d / "sitemap.xml").write_text(
        "<urlset><url><loc>https://x.test/</loc></url>"
        "<url><loc>https://x.test/issues/2026-01-03/full/</loc></url></urlset>", encoding="utf-8")
    problems = _run(c, d, i)
    assert len(problems) == 1 and "broken sitemap entry" in problems[0] and "/full/" in problems[0]
    (d / "sitemap.xml").write_text(
        "<urlset><url><loc>https://x.test/issues/2026-01-03/</loc></url></urlset>", encoding="utf-8")
    assert _run(c, d, i) == []


# --- Weekly headlines ---

def _headlines_site(tmp_path, html):
    c, d = _content(tmp_path), tmp_path / "dist"
    _page(d, "<title>Article A</title><h2>Takeaways</h2>")
    (tmp_path / "issues" / "2026-01-03").mkdir(parents=True)
    (tmp_path / "issues" / "2026-01-03" / "headlines.md").write_text("## A\n")
    if html is not None:
        p = d / "issues" / "2026-01-03" / "headlines"
        p.mkdir(parents=True)
        (p / "index.html").write_text(html, encoding="utf-8")
    return c, d


def test_headlines_page_ok(tmp_path):
    c, d = _headlines_site(tmp_path, "<title>H</title><h3>Takeaways</h3>")
    assert check(c, d, tmp_path / "issues") == []


def test_headlines_page_missing(tmp_path):
    c, d = _headlines_site(tmp_path, None)
    assert any("missing Weekly headlines page" in p for p in check(c, d, tmp_path / "issues"))


def test_headlines_page_without_takeaways(tmp_path):
    c, d = _headlines_site(tmp_path, "<title>H</title><h3>Key Points</h3>")
    assert any("no Takeaways heading" in p for p in check(c, d, tmp_path / "issues"))
