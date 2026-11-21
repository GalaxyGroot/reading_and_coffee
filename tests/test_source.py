import io
import urllib.error
import urllib.request

import pytest

from scripts.cli import main
from scripts.source import SourceError, fetch_issue, source_urls, _HttpsOnlyRedirect

BASE = "https://raw.githubusercontent.com/Monkfishare/The_Economist/main"
DATE = "2026-11-14"
PDF = b"%PDF-1.7\n" + b"x" * 100
COVER = b"\xff\xd8\xff\xe0" + b"j" * 12_000 + b"\xff\xd9"


class FakeResp(io.BytesIO):
    def __init__(self, data, url="https://example.com/x"):
        super().__init__(data)
        self._url = url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def opener_for(files, url_override=None):
    def opener(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        for suffix, data in files.items():
            if url.endswith(suffix):
                if isinstance(data, Exception):
                    raise data
                return FakeResp(data, url_override or url)
        raise AssertionError(url)
    return opener


GOOD = {".pdf": PDF, "cover.jpg": COVER}


def test_source_urls_exact_values():
    assert source_urls(DATE, BASE) == (
        "https://raw.githubusercontent.com/Monkfishare/The_Economist/main/TE/2026/2026-11-14/TE_2026-11-14.pdf",
        "https://raw.githubusercontent.com/Monkfishare/The_Economist/main/TE/2026/2026-11-14/cover.jpg")


@pytest.mark.parametrize("bad", ["2026-1-14", "../2026-11-14", "20261114", "2026-11-14/x"])
def test_bad_date_rejected(bad):
    with pytest.raises(SourceError):
        source_urls(bad, BASE)


def test_non_https_base_rejected():
    with pytest.raises(SourceError):
        source_urls(DATE, "http://example.com/x")


def test_fetch_ok(tmp_path):
    pdf, cover = fetch_issue(DATE, tmp_path / "dl", BASE, opener=opener_for(GOOD))
    assert pdf.name == f"TE_{DATE}.pdf" and pdf.read_bytes() == PDF
    assert cover.name == "cover.jpg" and cover.read_bytes() == COVER


def test_404_names_the_date(tmp_path):
    err = urllib.error.HTTPError("u", 404, "nf", {}, None)
    with pytest.raises(SourceError, match=DATE):
        fetch_issue(DATE, tmp_path, BASE, opener=opener_for({".pdf": err}))
    assert list(tmp_path.iterdir()) == []


def test_pdf_magic_checked(tmp_path):
    with pytest.raises(SourceError, match="PDF"):
        fetch_issue(DATE, tmp_path, BASE, opener=opener_for({".pdf": b"<html>", "cover.jpg": COVER}))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("bad", [b"<html>" + b"x" * 20000, COVER[:-2], b"\xff\xd8\xff" + b"\xff\xd9", COVER[:5000]])
def test_cover_checked(tmp_path, bad):
    with pytest.raises(SourceError, match="cover"):
        fetch_issue(DATE, tmp_path, BASE, opener=opener_for({".pdf": PDF, "cover.jpg": bad}))
    assert list(tmp_path.iterdir()) == []


def test_size_cap_enforced(tmp_path):
    with pytest.raises(SourceError, match="too large"):
        fetch_issue(DATE, tmp_path, BASE, opener=opener_for(GOOD), max_bytes=50)
    assert list(tmp_path.iterdir()) == []


def test_redirect_to_http_rejected(tmp_path):
    op = opener_for(GOOD, url_override="http://evil.example/x")
    with pytest.raises(SourceError, match="https"):
        fetch_issue(DATE, tmp_path, BASE, opener=op)
    assert list(tmp_path.iterdir()) == []


def test_redirect_handler_refuses_http():
    h = _HttpsOnlyRedirect()
    req = urllib.request.Request("https://a.example/x")
    with pytest.raises(urllib.error.URLError):
        h.redirect_request(req, None, 302, "Found", {}, "http://b.example/x")


def test_cli_fetch_error(tmp_path, capsys, monkeypatch):
    cfg = tmp_path / "s.yaml"
    cfg.write_text("source_base_url: http://x.example\n", encoding="utf-8")
    rc = main(["fetch", "--issue-date", DATE, "--out-dir", str(tmp_path / "o"), "--source", str(cfg)])
    assert rc == 1 and "https" in capsys.readouterr().err


def test_cli_fetch_ok(tmp_path, capsys, monkeypatch):
    import scripts.source as src
    cfg = tmp_path / "s.yaml"
    cfg.write_text(f"source_base_url: {BASE}\n", encoding="utf-8")
    real = src.fetch_issue
    monkeypatch.setattr("scripts.cli.fetch_issue",
                        lambda d, dest, base: real(d, dest, base, opener=opener_for(GOOD)))
    rc = main(["fetch", "--issue-date", DATE, "--out-dir", str(tmp_path / "o"), "--source", str(cfg)])
    assert rc == 0 and (tmp_path / "o" / "cover.jpg").is_file()
