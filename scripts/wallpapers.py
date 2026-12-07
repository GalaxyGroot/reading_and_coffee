"""Pool of wallpapers for the RaC home banner of the site.

Source: the Bing Wallpaper Archive (https://bing.npanuhin.me). Each run picks one random week of
the last 12 months, downloads its 7 images, shrinks them (the originals are ~3.7 MB) and replaces
the whole pool. The page picks one of the 7 at random on every visit. Runs daily in
.github/workflows/wallpapers.yml; nothing here needs a secret.

Files written to site/assets/wallpapers/: <date>.jpg and wallpapers.json (title and copyright of
each image, shown under the banner). If anything fails the pool is left exactly as it was.
"""
from __future__ import annotations

import json
import random
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pymupdf

from scripts.source import _safe_open

BASE = "https://bing.npanuhin.me"
WEEK, SPAN_DAYS, WIDTH, QUALITY, ATTEMPTS = 7, 365, 1920, 80, 6
MAX_BYTES = 20_000_000
OUT_DIR = Path(__file__).resolve().parent.parent / "site" / "assets" / "wallpapers"
MANIFEST = "wallpapers.json"


class WallpaperError(Exception):
    """Expected failure; the message is safe to print."""


def fetch(url: str, timeout: int = 60) -> bytes:
    """Download a small file over https (redirects must stay on https)."""
    try:
        with _safe_open(urllib.request.Request(url), timeout=timeout) as resp:
            data = resp.read(MAX_BYTES + 1)
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise WallpaperError(f"download of {url} failed: {e}") from None
    if len(data) > MAX_BYTES:
        raise WallpaperError(f"{url} is larger than {MAX_BYTES} bytes")
    return data


def shrink(data: bytes, width: int = WIDTH, quality: int = QUALITY) -> bytes:
    """Scale an image down to `width` pixels wide and re-encode it as a JPEG."""
    try:
        pix = pymupdf.Pixmap(data)
        if pix.width > width:
            pix = pymupdf.Pixmap(pix, width, round(pix.height * width / pix.width))
        if pix.colorspace is None or pix.colorspace.n != 3 or pix.alpha:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        return pix.tobytes("jpeg", jpg_quality=quality)
    except Exception as e:  # noqa: BLE001  (MuPDF raises several error types)
        raise WallpaperError(f"not a usable image: {e}") from None


def load_manifest(out_dir: Path) -> list[dict]:
    """The pool, oldest first; entries whose image file is missing are dropped."""
    try:
        items = json.loads((Path(out_dir) / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(items, list):
        return []
    return [i for i in items if isinstance(i, dict) and isinstance(i.get("file"), str)
            and (Path(out_dir) / i["file"]).is_file()]


def _info(day: date, get) -> dict:
    """Title and copyright of one day, from the archive's small monthly file."""
    try:
        listing = json.loads(get(f"{BASE}/US-en.{day.year}.{day.month:02d}.json"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise WallpaperError(f"unreadable monthly file for {day:%Y-%m}") from None
    entry = next((e for e in listing if isinstance(e, dict) and e.get("date") == day.isoformat()), None)
    if not entry or not entry.get("title"):
        raise WallpaperError(f"no entry for {day.isoformat()}")
    return {"title": str(entry["title"]).strip(), "copyright": str(entry.get("copyright") or "").strip()}


def refresh(out_dir: Path = OUT_DIR, today: date | None = None, rng: random.Random | None = None,
            get=fetch) -> list[str]:
    """Replace the pool with the 7 images of one random week of the last 12 months; returns what changed."""
    out_dir, today, rng = Path(out_dir), today or date.today(), rng or random.Random()
    current = {i.get("date") for i in load_manifest(out_dir)}
    fresh: list[tuple[date, dict, bytes]] = []
    for _ in range(ATTEMPTS):
        # the whole week lies between SPAN_DAYS days ago and yesterday
        start = today - timedelta(days=rng.randint(WEEK, SPAN_DAYS))
        days = [start + timedelta(days=n) for n in range(WEEK)]
        if {d.isoformat() for d in days} == current:
            continue  # the same week again
        try:
            fresh = [(d, _info(d, get), shrink(get(f"{BASE}/US/en/{d.isoformat()}.jpg"), WIDTH, QUALITY))
                     for d in days]
            break
        except WallpaperError:
            fresh = []  # a day without an image: try another week
    if not fresh:
        raise WallpaperError("could not fetch a full week of wallpapers; the pool is unchanged")
    out_dir.mkdir(parents=True, exist_ok=True)
    items, changes = [], []
    for day, info, jpg in fresh:
        name = f"{day.isoformat()}.jpg"
        (out_dir / name).write_bytes(jpg)
        items.append({"file": name, "date": day.isoformat(), **info})
    keep = {i["file"] for i in items}
    for old in sorted(out_dir.glob("*.jpg")):
        if old.name not in keep:
            old.unlink()
            changes.append(f"removed {old.name}")
    (out_dir / MANIFEST).write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return [f"week {items[0]['date']} .. {items[-1]['date']}: {len(items)} images", *changes]
