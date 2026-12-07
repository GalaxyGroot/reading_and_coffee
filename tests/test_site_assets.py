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


def test_the_banner_picture_shows_first_and_the_wallpaper_fades_in_over_it():
    css = (ASSETS / "styles.css").read_text(encoding="utf-8")
    html = (DIST / "index.html").read_text(encoding="utf-8")
    assert (ASSETS / "rac-banner.png").is_file() and not (ASSETS / "editorial-hero.png").exists()
    assert (DIST / "assets" / "rac-banner.png").is_file() and "editorial-hero" not in css + html
    base = re.search(r"\.rac-image\s*\{[^}]*\}", css).group(0)
    assert 'url("/assets/rac-banner.png")' in base  # painted at once, before any wallpaper
    assert 'rel="preload" href="/assets/rac-banner.png"' in html
    assert "rac-fallback" not in css + html


def test_the_wallpaper_waits_for_the_page_to_load_so_the_banner_shows_first():
    js = (ASSETS / "site.js").read_text(encoding="utf-8")
    assert 'addEventListener("load"' in js and "/assets/wallpapers/" in js and "saveData" in js


def test_the_home_title_is_the_week_by_the_coffee_mug_and_fits_in_three_lines():
    html = (DIST / "index.html").read_text(encoding="utf-8")
    css = (ASSETS / "styles.css").read_text(encoding="utf-8")
    assert "<h1>The week,<br>by the coffee mug.</h1>" in html and "read closely" not in html
    h1 = re.search(r"\.rac h1\s*\{[^}]*\}", css).group(0)
    assert "text-wrap: balance" in h1  # no lonely last word
    size = float(re.search(r"font-size: clamp\([\d.]+rem, [\d.]+vw, ([\d.]+)rem\)", h1).group(1))
    assert size <= 6.8  # three lines of the longer title must fit one screen next to the deck and the link


def test_the_quote_sits_top_right_below_the_header_and_drops_to_the_bottom_on_narrow_screens():
    css = _strip_comments((ASSETS / "styles.css").read_text(encoding="utf-8"))
    base = re.search(r"\.rac-quote\s*\{[^}]*\}", css).group(0)
    assert "position: absolute" in base and "right:" in base and "text-align: right" in base
    assert "calc(76px" in base  # clears the 76px site header
    narrow = re.search(r"@media \(max-width: 1100px\)\s*\{(?:[^{}]*\{[^}]*\})*?[^{}]*\.rac-quote\s*\{[^}]*\}", css)
    assert narrow and "position: relative" in narrow.group(0)
    assert re.search(r"\.rac-shade\s*\{[^}]*180deg", css)  # a soft shade across the top keeps the quote readable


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


def _media(css: str, query: str) -> str:
    """The text inside every `@media (<query>) { ... }` block (brace matched), joined; empty when absent."""
    out, pos = [], 0
    while (start := css.find(f"@media ({query})", pos)) >= 0:
        depth, i = 0, css.index("{", start)
        for j in range(i, len(css)):
            depth += {"{": 1, "}": -1}.get(css[j], 0)
            if depth == 0:
                out.append(css[i + 1:j])
                break
        pos = start + 1
    return "\n".join(out)


def test_on_phones_the_wallpaper_caption_and_issue_line_are_stacked_not_pinned_over_each_other():
    css = _strip_comments((ASSETS / "styles.css").read_text(encoding="utf-8"))
    phone = _media(css, "max-width: 620px")
    rule = re.search(r"\.rac-credit,\s*\.rac-index\s*\{[^}]*\}", phone)
    assert rule and "position: relative" in rule.group(0) and "bottom: auto" in rule.group(0)
    assert not re.search(r"\.rac-index\s*\{[^}]*left: 1\.4rem", phone)  # the old pinned-left rule is gone
    assert re.search(r"\.rac-quote\s*\{[^}]*margin-bottom: 1\.2rem", phone)  # no 3.4rem gap reserved for a pinned caption


def test_the_banner_height_has_a_vh_fallback_for_browsers_without_svh():
    css = _strip_comments((ASSETS / "styles.css").read_text(encoding="utf-8"))
    assert re.search(r"\.rac\s*\{[^}]*min-height: 100vh;\s*min-height: 100svh", css)
    assert re.search(r"min-height: 92vh;\s*min-height: 92svh", _media(css, "max-width: 620px"))


def test_phones_get_a_contents_button_that_opens_the_contents_list():
    html = _article_html()
    assert 'data-toc-toggle' in html and 'aria-controls="toc-panel"' in html and 'id="toc-panel"' in html
    js = (ASSETS / "site.js").read_text(encoding="utf-8")
    for needle in ("data-toc-toggle", "toc-open", "Escape", "aria-expanded"):
        assert needle in js, needle
    css = _strip_comments((ASSETS / "styles.css").read_text(encoding="utf-8"))
    assert re.search(r"(?m)^\.toc-toggle\s*\{[^}]*display: none", css)  # hidden on desktop
    phone = _media(css, "max-width: 900px")
    assert re.search(r"\.toc-toggle\s*\{[^}]*display: inline-flex[^}]*min-height: 44px", phone)  # a proper tap target
    panel = re.search(r"html\.toc-open \.reader-aside\s*\{[^}]*\}", phone)
    assert panel and "position: fixed" in panel.group(0)
    # a list collapsed to dots on desktop must still read as a normal list inside the phone panel
    assert re.search(r"html\.toc-open \.reader-aside nav a::before\s*\{[^}]*display: none", phone)
    assert re.search(r"html\.toc-open \.reader-aside nav a\s*\{[^}]*font-size: \.95rem", phone)


def test_the_tab_icon_spells_rac_not_the_old_e():
    svg = (DIST / "favicon.svg").read_text(encoding="utf-8")
    assert ">RaC</text>" in svg and "M18 14h28" not in svg
