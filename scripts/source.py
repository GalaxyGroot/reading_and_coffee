"""Download an issue's PDF and cover from the configured https source."""
from __future__ import annotations

import re
import urllib.error
import urllib.request
from pathlib import Path

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_CHUNK = 1 << 20
_MIN_COVER = 10_000


class SourceError(Exception):
    """Expected download failure; the message is safe to print."""


class _HttpsOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise urllib.error.URLError(f"refusing non-https redirect to {newurl!r}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _safe_open(req, timeout=None):
    return urllib.request.build_opener(_HttpsOnlyRedirect).open(req, timeout=timeout)


def source_urls(issue_date: str, base_url: str) -> tuple[str, str]:
    if not _DATE.fullmatch(issue_date):
        raise SourceError(f"invalid issue date {issue_date!r}; expected YYYY-MM-DD")
    if not base_url.lower().startswith("https://"):
        raise SourceError("source_base_url must start with https://")
    folder = f"{base_url.rstrip('/')}/TE/{issue_date[:4]}/{issue_date}"
    return f"{folder}/TE_{issue_date}.pdf", f"{folder}/cover.jpg"


def _download(url: str, dest: Path, opener, max_bytes: int, timeout: int, issue_date: str) -> None:
    try:
        with opener(urllib.request.Request(url), timeout=timeout) as resp:
            final = resp.geturl() if hasattr(resp, "geturl") else url
            if not str(final).lower().startswith("https://"):
                raise SourceError(f"refusing non-https download location for {issue_date}")
            total = 0
            with dest.open("wb") as out:
                while chunk := resp.read(_CHUNK):
                    total += len(chunk)
                    if total > max_bytes:
                        raise SourceError(f"{dest.name} for {issue_date} is too large "
                                          f"(over {max_bytes} bytes)")
                    out.write(chunk)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise SourceError(f"no source files for issue {issue_date} (HTTP 404: {dest.name})") from None
        raise SourceError(f"download of {dest.name} for {issue_date} failed: HTTP {e.code}") from None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise SourceError(f"download of {dest.name} for {issue_date} failed: {e}") from None


def fetch_issue(issue_date: str, dest_dir: Path, base_url: str, opener=None,
                max_bytes: int = 300_000_000, timeout: int = 600) -> tuple[Path, Path]:
    opener = opener or _safe_open
    pdf_url, cover_url = source_urls(issue_date, base_url)
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    pdf = dest_dir / f"TE_{issue_date}.pdf"
    cover = dest_dir / "cover.jpg"
    try:
        _download(pdf_url, pdf, opener, max_bytes, timeout, issue_date)
        with pdf.open("rb") as f:
            if f.read(5) != b"%PDF-":
                raise SourceError(f"downloaded file for {issue_date} is not a PDF")
        _download(cover_url, cover, opener, max_bytes, timeout, issue_date)
        data = cover.read_bytes()
        if len(data) < _MIN_COVER or data[:3] != b"\xff\xd8\xff" or data[-2:] != b"\xff\xd9":
            raise SourceError(f"downloaded cover for {issue_date} is not a complete JPEG")
    except BaseException:
        pdf.unlink(missing_ok=True)
        cover.unlink(missing_ok=True)
        raise
    return pdf, cover
