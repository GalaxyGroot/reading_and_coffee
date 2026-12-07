import json

import pytest

from scripts.cli import main
from scripts.quote import FEED_URL, QuoteError, load_quote, parse_feed, refresh

FEED = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Today's Quote</title>
<item><title>Edgar Allan Poe</title>
<description>"Beauty of whatever kind, in its supreme development, invariably excites the sensitive soul to tears."</description>
<pubDate>Sun, 06 Dec 2026 05:00:00 GMT</pubDate></item>
<item><title>Alfred Lord Tennyson</title><description>"Ring out the false, ring in the true."</description></item>
</channel></rss>"""
POE = "Beauty of whatever kind, in its supreme development, invariably excites the sensitive soul to tears."


def feed(xml=FEED):
    seen = []

    def get(url, timeout=30):
        seen.append(url)
        return xml.encode("utf-8")

    get.seen = seen
    return get


def test_parse_feed_takes_the_first_item():
    assert parse_feed(FEED.encode("utf-8")) == {"text": POE, "author": "Edgar Allan Poe", "date": "2026-12-06"}


def test_curly_quotes_and_line_breaks_are_cleaned():
    xml = FEED.replace('"Beauty of whatever kind,', "“Beauty of whatever\n   kind,").replace('tears."', "tears.”")
    assert parse_feed(xml.encode("utf-8"))["text"] == POE


def test_a_missing_date_is_an_empty_string():
    xml = FEED.replace("<pubDate>Sun, 06 Dec 2026 05:00:00 GMT</pubDate>", "")
    assert parse_feed(xml.encode("utf-8"))["date"] == ""


@pytest.mark.parametrize("xml", [
    "not xml at all",
    "<rss><channel></channel></rss>",
    "<rss><channel><item><title>Someone</title></item></channel></rss>",
    '<rss><channel><item><description>"No author here."</description></item></channel></rss>',
])
def test_a_feed_without_a_usable_first_item_is_an_error(xml):
    with pytest.raises(QuoteError):
        parse_feed(xml.encode("utf-8"))


def test_refresh_writes_the_quote_json_with_the_credit(tmp_path):
    out, get = tmp_path / "quote.json", feed()
    changes = refresh(out, get)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert get.seen == [FEED_URL] == ["https://www.brainyquote.com/link/quotebr.rss"]
    assert data == {"text": POE, "author": "Edgar Allan Poe", "date": "2026-12-06",
                    "source": "BrainyQuote", "link": "https://www.brainyquote.com/quote_of_the_day"}
    assert changes and changes[0].startswith("quote:") and load_quote(out) == data


def test_refresh_reports_unchanged_and_does_not_rewrite(tmp_path):
    out = tmp_path / "quote.json"
    refresh(out, feed())
    before = out.read_bytes()
    assert refresh(out, feed()) == ["quote: unchanged"] and out.read_bytes() == before


def test_a_failed_fetch_keeps_the_old_quote(tmp_path):
    out = tmp_path / "quote.json"
    refresh(out, feed())
    before = out.read_bytes()

    def down(url, timeout=30):
        raise QuoteError("feed is down")

    with pytest.raises(QuoteError, match="feed is down"):
        refresh(out, down)
    with pytest.raises(QuoteError):
        refresh(out, feed("<rss><channel></channel></rss>"))
    assert out.read_bytes() == before


def test_load_quote_ignores_a_missing_or_broken_file(tmp_path):
    assert load_quote(tmp_path / "absent.json") is None
    (tmp_path / "bad.json").write_text("{oops", encoding="utf-8")
    assert load_quote(tmp_path / "bad.json") is None


def test_cli_quote_command_reports_failure_as_an_error(tmp_path, monkeypatch, capsys):
    def down(url, timeout=30):
        raise QuoteError("feed is down")

    monkeypatch.setattr("scripts.quote.fetch", down)
    monkeypatch.setattr("scripts.quote.refresh.__defaults__", (tmp_path / "q.json", down))
    assert main(["quote", "--out", str(tmp_path / "q.json")]) == 1
    assert "error: feed is down" in capsys.readouterr().err
