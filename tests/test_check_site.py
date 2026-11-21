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
    assert main(["--dist", str(d), "--content", str(c)]) == 0


def test_missing_page(tmp_path, capsys):
    c, d = _content(tmp_path), tmp_path / "dist"
    d.mkdir()
    assert main(["--dist", str(d), "--content", str(c)]) == 1
    assert "missing page" in capsys.readouterr().err


def test_missing_heading(tmp_path):
    c, d = _content(tmp_path), tmp_path / "dist"
    _page(d, "<h2>Key Points</h2>")
    assert "Takeaways" in check(c, d)[0]
