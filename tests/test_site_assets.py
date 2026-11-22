"""Asserts reader assets against the already-built site/dist (this test builds nothing)."""
import re
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent.parent / "site"
DIST = SITE / "dist"
PUBLIC = SITE / "public"

pytestmark = pytest.mark.skipif(
    not DIST.is_dir(), reason="site/dist missing: run `cd site && npm ci && npm run build` first"
)

CJK = re.compile(r"[\u4e00-\u9fff]")


def _article_html() -> str:
    pages = sorted(
        p for p in DIST.glob("*/*/index.html") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.parent.parent.name)
    )
    assert pages, "no article pages in dist"
    return pages[0].read_text(encoding="utf-8")


def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)^\s*//.*$|(?<=\s)//\s.*$", "", text)


def test_hooks_present():
    html = _article_html()
    for hook in ("data-reader", "data-toc", "data-theme-toggle", 'data-font="up"', 'data-font="down"',
                 "data-progress", "data-back-to-top"):
        assert hook in html, hook


def test_assets_referenced_and_present():
    html = _article_html()
    assert 'href="/site.css"' in html
    assert 'src="/site.js"' in html
    assert (DIST / "site.css").is_file()
    assert (DIST / "site.js").is_file()


def test_theme_set_before_paint():
    html = _article_html()
    assert html.index("reader-theme") < html.index('href="/site.css"')


@pytest.mark.parametrize("name", ["site.css", "site.js"])
def test_no_chinese_and_no_urls(name):
    text = (PUBLIC / name).read_text(encoding="utf-8")
    assert not CJK.search(text)
    assert not re.search(r"https?://", _strip_comments(text))


@pytest.mark.parametrize("name", ["site.css", "site.js"])
def test_header_credits_source(name):
    assert "economist-zh-archive" in (PUBLIC / name).read_text(encoding="utf-8")[:800]


def test_no_reference_images():
    bad = [p for p in SITE.rglob("*") if "node_modules" not in p.parts
           and ("editorial-hero" in p.name or "og-cover" in p.name)]
    assert bad == []
