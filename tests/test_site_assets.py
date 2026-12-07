"""Asserts reader assets against the already-built site/dist (this test builds nothing)."""
import re
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent.parent / "site"
DIST = SITE / "dist"
ASSETS = SITE / "assets"

pytestmark = pytest.mark.skipif(
    not DIST.is_dir(), reason="site/dist missing: run `cd site && npm ci && npm run build` first"
)

CJK = re.compile(r"[\u4e00-\u9fff]")


def _article_html() -> str:
    pages = sorted(
        p for p in DIST.glob("*/*/index.html") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.parent.parent.name)
    ) + sorted(DIST.glob("issues/*/headlines/index.html")) + sorted(DIST.glob("issues/*/full/index.html"))
    assert pages, "no reader pages (article, headlines or full text) in dist"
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
    assert 'href="/assets/styles.css"' in html
    assert 'src="/assets/site.js"' in html
    assert (DIST / "assets" / "styles.css").is_file()
    assert (DIST / "assets" / "site.js").is_file()


def test_theme_set_before_paint():
    html = _article_html()
    assert html.index("reader-theme") < html.index('href="/assets/styles.css"')


@pytest.mark.parametrize("name", ["styles.css", "site.js", "lightbox.js"])
def test_no_chinese_and_no_urls(name):
    text = (ASSETS / name).read_text(encoding="utf-8")
    assert not CJK.search(text)
    assert not re.search(r"https?://", _strip_comments(text))


@pytest.mark.parametrize("name", ["styles.css", "site.js"])
def test_header_credits_source(name):
    assert "economist-zh-archive" in (ASSETS / name).read_text(encoding="utf-8")[:800]


def test_reading_font_is_georgia():
    css = (ASSETS / "styles.css").read_text(encoding="utf-8")
    assert re.search(r"--serif:\s*Georgia,", css)


def test_image_viewer_is_wired_in():
    html = _article_html()
    assert 'src="/assets/lightbox.js"' in html
    assert (DIST / "assets" / "lightbox.js").is_file()
    js = (ASSETS / "lightbox.js").read_text(encoding="utf-8")
    for needle in ("dblclick", "wheel", "pointerdown", "Escape", ".reader-markdown img"):
        assert needle in js, needle
    css = (ASSETS / "styles.css").read_text(encoding="utf-8")
    assert ".lightbox-stage" in css and ".lightbox-img" in css


def test_contents_list_can_collapse_to_dots():
    html = _article_html()
    assert "data-aside-handle" in html and 'data-title="' in html
    assert "aside-collapsed" in html  # restored before first paint
    js = (ASSETS / "site.js").read_text(encoding="utf-8")
    for needle in ("dblclick", "reader-aside", "aside-tip"):
        assert needle in js, needle
    css = (ASSETS / "styles.css").read_text(encoding="utf-8")
    assert ".aside-collapsed .reader-shell" in css and ".aside-tip" in css


def test_default_banner_image_is_rac_banner_png_and_is_used_by_css_and_preload():
    assert (ASSETS / "rac-banner.png").is_file() and not (ASSETS / "editorial-hero.png").exists()
    css = (ASSETS / "styles.css").read_text(encoding="utf-8")
    html = (DIST / "index.html").read_text(encoding="utf-8")
    assert 'url("/assets/rac-banner.png")' in css
    assert 'rel="preload" href="/assets/rac-banner.png"' in html
    assert (DIST / "assets" / "rac-banner.png").is_file()
    assert "editorial-hero" not in css + html


def test_home_rac_has_a_quote_layer_over_the_wallpaper_and_shade():
    html = (DIST / "index.html").read_text(encoding="utf-8")
    quote = (ASSETS / "quote.json")
    if not quote.exists():
        pytest.skip("no site/assets/quote.json yet (python -m scripts.cli quote)")
    assert 'class="rac-quote" data-rac-quote' in html and "has-quote" in html
    assert html.index("rac-shade") < html.index("data-rac-quote") < html.index("data-rac-credit")  # on top of both
    assert 'href="https://www.brainyquote.com/quote_of_the_day"' in html
    css = _strip_comments((ASSETS / "styles.css").read_text(encoding="utf-8"))
    rule = re.search(r"\.rac-quote\s*\{[^}]*\}", css)
    assert rule and "z-index: 2" in rule.group(0) and "text-shadow" in css[css.index(".rac-quote"):]
    assert "http" not in rule.group(0)  # hosts live in the HTML, never in css or js


def test_home_rac_has_wallpaper_hooks_and_no_url_in_js():
    html = (DIST / "index.html").read_text(encoding="utf-8")
    assert "data-wallpapers=" in html and "data-rac-credit" in html
    js = (ASSETS / "site.js").read_text(encoding="utf-8")
    assert "data-wallpapers" in js and "saveData" in js and "/assets/wallpapers/" in js
