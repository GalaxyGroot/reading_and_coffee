import json
import random
import re
from datetime import date, timedelta

import pymupdf
import pytest

from scripts.cli import main
from scripts.wallpapers import MANIFEST, WallpaperError, load_manifest, refresh, shrink

TODAY = date(2026, 12, 5)


def _jpeg(width=2400, height=1350) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height))
    pix.clear_with(180)
    return pix.tobytes("jpeg")


class Archive:
    """A fake archive: every day has an image and a monthly entry, except the days in `missing`."""

    def __init__(self, missing=(), fail=False):
        self.missing, self.fail, self.urls = set(missing), fail, []
        self.image = _jpeg()

    def __call__(self, url, timeout=60):
        self.urls.append(url)
        if self.fail:
            raise WallpaperError("archive down")
        month = re.search(r"US-en\.(\d{4})\.(\d{2})\.json", url)
        if month:
            first = date(int(month[1]), int(month[2]), 1)
            days = [first + timedelta(days=n) for n in range(31) if (first + timedelta(days=n)).month == first.month]
            return json.dumps([{"date": d.isoformat(), "title": f"Title {d}", "copyright": "Someone ©"}
                               for d in days if d.isoformat() not in self.missing]).encode()
        return self.image


def _dates(out):
    return [i["date"] for i in load_manifest(out)]


def test_shrink_scales_to_width_and_stays_a_jpeg():
    small = shrink(_jpeg(2400, 1350), width=1920)
    pix = pymupdf.Pixmap(small)
    assert small[:3] == b"\xff\xd8\xff" and pix.width == 1920 and pix.height == 1080
    assert len(small) < len(_jpeg(2400, 1350)) + 1  # never larger than needed
    with pytest.raises(WallpaperError):
        shrink(b"not an image")


def test_refresh_downloads_one_whole_week_from_the_last_year(tmp_path):
    changes = refresh(tmp_path, TODAY, random.Random(1), Archive())
    days = [date.fromisoformat(d) for d in _dates(tmp_path)]
    assert len(days) == 7 and days == [days[0] + timedelta(days=n) for n in range(7)]  # 7 consecutive days
    assert days[-1] < TODAY and days[0] >= TODAY - timedelta(days=365)
    assert len(list(tmp_path.glob("*.jpg"))) == 7 and changes[0].startswith("week ")
    first = load_manifest(tmp_path)[0]
    assert first["title"].startswith("Title ") and first["copyright"] == "Someone ©"


def test_each_run_replaces_the_whole_pool_with_another_week(tmp_path):
    refresh(tmp_path, TODAY, random.Random(1), Archive())
    before = _dates(tmp_path)
    changes = refresh(tmp_path, TODAY, random.Random(2), Archive())
    after = _dates(tmp_path)
    assert len(after) == 7 and after != before
    assert sorted(p.stem for p in tmp_path.glob("*.jpg")) == after  # old images deleted
    assert any(c.startswith("removed ") for c in changes) or set(before) & set(after)


def test_a_week_with_a_missing_day_is_skipped(tmp_path):
    archive = Archive(missing={(TODAY - timedelta(days=n)).isoformat() for n in range(8, 200)})
    refresh(tmp_path, TODAY, random.Random(3), archive)
    days = [date.fromisoformat(d) for d in _dates(tmp_path)]
    assert all(d > TODAY - timedelta(days=8) or d <= TODAY - timedelta(days=200) for d in days)


def test_failure_leaves_the_pool_untouched(tmp_path):
    refresh(tmp_path, TODAY, random.Random(1), Archive())
    snapshot = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    with pytest.raises(WallpaperError):
        refresh(tmp_path, TODAY, random.Random(2), Archive(fail=True))
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == snapshot


def test_manifest_ignores_entries_without_a_file(tmp_path):
    (tmp_path / MANIFEST).write_text(json.dumps([{"file": "gone.jpg", "date": "2026-01-01"}, "junk"]), encoding="utf-8")
    assert load_manifest(tmp_path) == []
    assert load_manifest(tmp_path / "absent") == []


def test_cli_reports_failure_as_an_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("scripts.wallpapers.fetch", Archive(fail=True))
    monkeypatch.setattr("scripts.wallpapers.refresh.__defaults__", (tmp_path, None, None, Archive(fail=True)))
    assert main(["wallpapers", "--out-dir", str(tmp_path)]) == 1
    assert "error:" in capsys.readouterr().err
