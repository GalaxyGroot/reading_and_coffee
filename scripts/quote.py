"""Daily quote for the RaC home banner of the site.

Source: BrainyQuote's "Quote of the day" RSS feed (its web page blocks scripts); the first item is
taken. The result goes to site/assets/quote.json, which the site build embeds in the home page with
a credit link to BrainyQuote. Runs daily next to the wallpapers in .github/workflows/wallpapers.yml;
nothing here needs a secret. If anything fails the old quote file is left exactly as it was.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

from scripts.source import _safe_open

FEED_URL = "https://www.brainyquote.com/link/quotebr.rss"
CREDIT = {"source": "BrainyQuote", "link": "https://www.brainyquote.com/quote_of_the_day"}
MAX_BYTES = 1_000_000
OUT_FILE = Path(__file__).resolve().parent.parent / "site" / "assets" / "quote.json"


class QuoteError(Exception):
    """Expected failure; the message is safe to print."""


def fetch(url: str, timeout: int = 30) -> bytes:
    """Download the feed over https (redirects must stay on https)."""
    request = urllib.request.Request(url, headers={"User-Agent": "reading-and-coffee/0.1"})
    try:
        with _safe_open(request, timeout=timeout) as resp:
            data = resp.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise QuoteError(f"BrainyQuote answered HTTP {e.code}") from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise QuoteError(f"download of the quote feed failed: {e}") from None
    if len(data) > MAX_BYTES:
        raise QuoteError("the quote feed is unexpectedly large")
    return data


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def parse_feed(data: bytes) -> dict:
    """The first item of the feed as {"text", "author", "date"} (date is YYYY-MM-DD or "")."""
    try:
        item = ET.fromstring(data).find("./channel/item")
    except ET.ParseError:
        raise QuoteError("the quote feed is not valid XML") from None
    if item is None:
        raise QuoteError("the quote feed has no items")
    author = _clean(item.findtext("title"))
    text = _clean(item.findtext("description")).strip("\"“” ")
    if not author or not text:
        raise QuoteError("the first quote item has no quote and author")
    try:
        day = parsedate_to_datetime(item.findtext("pubDate", "")).date().isoformat()
    except (TypeError, ValueError):
        day = ""
    return {"text": text, "author": author, "date": day}


def load_quote(path: Path = OUT_FILE) -> dict | None:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def refresh(out: Path = OUT_FILE, get=fetch) -> list[str]:
    """Fetch today's quote and write it to `out`; returns what changed."""
    out = Path(out)
    quote = {**parse_feed(get(FEED_URL)), **CREDIT}
    if load_quote(out) == quote:
        return ["quote: unchanged"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(quote, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return [f'quote: "{quote["text"]}" - {quote["author"]}']
