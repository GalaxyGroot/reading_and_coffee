"""Stage 1: split a magazine PDF into one Markdown file per article (PyMuPDF only)."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
import yaml

from scripts.text_rules import Rules, load_rules

TERMINALS = ".!?:;\"”■"  # a paragraph ending like this is complete
TITLE_RATIO = 1.2  # a block this much larger than body text starts an article
FURNITURE_RATIO = 0.5  # blocks repeated on more than this share of pages are furniture


# e-reader navigation bars, bare URLs and dateline stamps that are not article text
NOISE = re.compile(
    r"^\|.*\|$"
    r"|^https?://\S+$"
    r"|^[a-z0-9]+(-[a-z0-9]+){2,}$"  # wrapped tail of a URL
    r"|^\[?[A-Z][a-z]+ \d{1,2}(st|nd|rd|th)? \d{4}\]?$"
    r"|^[A-Z][a-z]{2} \d{1,2}, \d{4} \d{1,2}:\d{2} [AP]M$"
)


# A wrapped sentence is rejoined only when the first half is long enough to be body text
# (not a subtitle or caption) and the next block is not a shouting drop-cap opening.
MIN_BROKEN = 50
_DROP_CAP = re.compile(r"^[A-Z]{2,}"+chr(92)+"s+[A-Z]+"+chr(92)+"b")  # "THE CLIMATE", "AS A QUAKER"; not "AI tools", "HBO Max", "EFF. But"
_NOTE = re.compile(r"^(Editor|Correction|Note)"+chr(92)+"b")


def continues(prev: str, nxt: str, rules: Rules | None = None) -> bool:
    """True when `nxt` is the second half of the sentence that `prev` leaves unfinished.

    Learned rules (config/text_rules.json) decide first; the built-in heuristic is the fallback.
    """
    if not prev or not nxt or prev[-1] in TERMINALS or prev[-1] in "’'»)":
        return False
    if rules is not None:
        if prev in rules.keep_exact:
            return False
        learned = rules.decide(prev, nxt)
        if learned:
            return learned == "join"
    if nxt[:1].islower():
        return True
    return len(prev) >= MIN_BROKEN and not _DROP_CAP.match(nxt) and not _NOTE.match(nxt)


def suspect_paragraphs(paras: list[str], rules: Rules | None = None) -> list[str]:
    """Paragraphs that still end mid-sentence: worth a human look after conversion."""
    known = rules.keep_exact if rules is not None else ()
    return [p for p in paras if len(p) >= MIN_BROKEN and p[-1] not in TERMINALS
            and p[-1] not in "’'»)" and p not in known]


@dataclass
class Article:
    id: str
    title: str
    section: str
    path: Path
    images: list[Path] = field(default_factory=list)
    skipped_pages: list[int] = field(default_factory=list)


class ConvertResult(list):
    """The converted articles (a plain list) plus issue-level findings.

    skipped_pages: image-only pages not attributed to any article (before the first article,
    or inside a dropped contents stub). warnings: per-image failures that were skipped.
    """

    def __init__(self, articles=()):
        super().__init__(articles)
        self.skipped_pages: list[int] = []
        self.warnings: list[str] = []

    def all_skipped_pages(self) -> list[int]:
        return sorted(set(self.skipped_pages).union(*(a.skipped_pages for a in self)))


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:80].strip("-") or "untitled"


@dataclass
class _Block:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    size: float
    chars: Counter


def _read_blocks(page) -> list[_Block]:
    """MuPDF may merge neighbouring columns into one block, so regroup lines by column."""
    mid = page.rect.width / 2
    blocks = []
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0:
            continue
        groups: dict[str, list] = {}
        for line in b["lines"]:
            if not "".join(s["text"] for s in line["spans"]).strip():
                continue
            x0, _, x1, _ = line["bbox"]
            key = "span" if (x0 < mid * 0.6 and x1 > mid * 1.4) else ("R" if x0 >= mid else "L")
            lsize = round(max(s["size"] for s in line["spans"]), 1)
            groups.setdefault((key, lsize), []).append(line)
        for lines_ in groups.values():
            texts, size, chars = [], 0.0, Counter()
            for line in lines_:
                texts.append("".join(s["text"] for s in line["spans"]).strip())
                for s in line["spans"]:
                    if s["text"].strip():
                        size = max(size, s["size"])
                        chars[round(s["size"], 1)] += len(s["text"].strip())
            bbox = (min(l["bbox"][0] for l in lines_), min(l["bbox"][1] for l in lines_),
                    max(l["bbox"][2] for l in lines_), max(l["bbox"][3] for l in lines_))
            blocks.append(_Block(*bbox, " ".join(texts).strip(), size, chars))
    return blocks


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", text.strip().lower()))


def _reading_order(blocks: list[_Block], width: float) -> list[_Block]:
    """Full-width blocks split the page into bands; inside a band: left column, then right."""
    mid = width / 2
    spanning = lambda b: b.x0 < mid * 0.6 and b.x1 > mid * 1.4  # noqa: E731
    ordered, band = [], []
    for b in sorted(blocks, key=lambda b: b.y0):
        if spanning(b):
            ordered += sorted(band, key=lambda c: (c.x0 >= mid, c.y0))
            band = []
            ordered.append(b)
        else:
            band.append(b)
    ordered += sorted(band, key=lambda c: (c.x0 >= mid, c.y0))
    return ordered


def _prune_index_stubs(raw: list[dict]) -> list[dict]:
    """Drop contents/section-cover pages that look like short 'articles'.

    A title with no body is a section cover: it becomes the section of what follows.
    A short item whose title contains another article's title is a contents listing.
    """
    titles = [a["title"] for a in raw]
    kept, section = [], None
    for i, a in enumerate(raw):
        chars = sum(len(p) for p in a["paras"])
        if not a["paras"] and len(a["title"]) < 40 and not a["images"]:
            section = a["title"]
            continue
        others = {w for j, t in enumerate(titles) if j != i and t != a["title"]
                  for w in t.lower().split()}
        listing = chars < 800 and (
            any(j != i and t != a["title"] and len(t) >= 8 and t in a["title"]
                for j, t in enumerate(titles))
            or set(a["title"].lower().split()) <= others)
        if not a["paras"] or listing:
            continue
        if section:
            a["section"] = section
        kept.append(a)
    return kept


def convert_pdf(pdf_path: Path, out_dir: Path, issue_date: str) -> ConvertResult:
    pdf_path, out_dir = Path(pdf_path), Path(out_dir)
    attach = out_dir / "attachments"
    doc = pymupdf.open(pdf_path)
    try:
        rules = load_rules()
        pages = [_read_blocks(p) for p in doc]

        # furniture: normalised text repeated across >50% of pages
        seen = Counter()
        for blocks in pages:
            for n in {_norm(b.text) for b in blocks}:
                seen[n] += 1
        limit = len(pages) * FURNITURE_RATIO
        pages = [[b for b in blocks
                  if seen[_norm(b.text)] <= limit and not NOISE.match(b.text.strip())]
                 for blocks in pages]

        body_chars = Counter()
        for blocks in pages:
            for b in blocks:
                body_chars.update(b.chars)
        body_size = body_chars.most_common(1)[0][0] if body_chars else 10.0
        threshold = body_size * TITLE_RATIO

        # (title, section, [paragraphs], images, skipped) accumulated per article
        raw: list[dict] = []
        orphan_pages: list[int] = []  # image-only pages before the first article
        cur = None
        for pno, (page, blocks) in enumerate(zip(doc, pages), start=1):
            titles = [b for b in blocks if b.size >= threshold]
            # kicker: short smaller block just above a title = section label
            kicker = {}
            for t in titles:
                for b in blocks:
                    if (b not in titles and b.y1 <= t.y0 + 1 and t.y0 - b.y1 < 40
                            and b.size < t.size and len(b.text) < 60):
                        kicker[id(t)] = b
            drop = {id(b) for b in kicker.values()}
            ordered = [b for b in _reading_order(blocks, page.rect.width) if id(b) not in drop]

            for b in ordered:
                if b.size >= threshold:
                    if (cur is not None and cur["last_title_page"] == pno and cur["paras"] == []
                            and 0 <= b.y0 - cur["last_title_y1"] < b.size):
                        cur["title"] += " " + b.text  # multi-block headline
                        cur["last_title_y1"] = b.y1
                        continue
                    k = kicker.get(id(b))
                    cur = {"title": b.text, "section": k.text if k else "Unknown",
                           "paras": [], "images": [], "skipped": [], "last_title_page": pno,
                           "last_title_y1": b.y1}
                    raw.append(cur)
                elif cur is not None:
                    paras = cur["paras"]
                    if paras and continues(paras[-1], b.text, rules):
                        paras[-1] += " " + b.text  # sentence continued across a column/page break
                    else:
                        paras.append(b.text)

            if not ordered:
                (cur["skipped"] if cur is not None else orphan_pages).append(pno)
            if cur is None:
                continue
            for n, img in enumerate(page.get_images(full=True), start=1):
                cur["images"].append((pno, n, img[0]))

        kept = _prune_index_stubs(raw)
        orphan_pages += [p for a in raw if all(a is not k for k in kept) for p in a["skipped"]]
        raw = kept

        out_dir.mkdir(parents=True, exist_ok=True)
        used: set[str] = set()
        articles = ConvertResult()
        articles.skipped_pages = sorted(set(orphan_pages))
        for a in raw:
            base = slugify(a["title"])
            slug, n_dup = base, 1
            while slug in used:  # also guards a natural title like "foo 2" vs generated "foo-2"
                n_dup += 1
                slug = f"{base}-{n_dup}"
            used.add(slug)
            images = []
            for pno, n, xref in a["images"]:
                ipath = attach / f"{issue_date}_{slug}-p{pno}-{n}.png"
                try:
                    attach.mkdir(parents=True, exist_ok=True)
                    pix = pymupdf.Pixmap(doc, xref)
                    if pix.colorspace and pix.colorspace.n > 3 or pix.alpha:
                        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                    pix.save(ipath)
                except Exception as e:  # noqa: BLE001 - one bad image must not abort the issue
                    ipath.unlink(missing_ok=True)
                    articles.warnings.append(
                        f"skipped image page {pno} #{n} of {slug}: {type(e).__name__}: {e}")
                    continue
                images.append(ipath)
            art_id = f"{issue_date}/{slug}"  # id only; file path stays <slug>.md
            fm = {"title": a["title"], "section": a["section"], "issue_date": issue_date,
                  "id": art_id, "source": pdf_path.name}
            md = ("---\n" + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False) + "---\n\n"
                  + "\n\n".join(a["paras"]) + "\n")
            if images:
                md += "\n" + "\n".join(f"![](attachments/{p.name})" for p in images) + "\n"
            odd = suspect_paragraphs(a["paras"], rules)
            if odd:
                articles.warnings.append(
                    f"{slug}: {len(odd)} paragraph(s) end mid-sentence, check them, e.g. ...{odd[0][-50:]!r}")
            path = out_dir / f"{slug}.md"
            path.write_text(md, encoding="utf-8")
            articles.append(Article(art_id, a["title"], a["section"], path, images, a["skipped"]))
        return articles
    finally:
        doc.close()
