"""Pipeline CLI: `run` (PDF -> reviewed-in-vault notes) and `approve` (vault -> content/)."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

from scripts.ai_config import AIConfig, ConfigError, load_ai_config
from scripts.analyze import (AnalysisAborted, AnalysisFailed, analysis_path, analyze_article,
                             make_client)
from scripts.headlines import (HeadlinesError, choose, find_notes, parse_selection,
                               write_headlines)
from scripts.issue import IssueError, build_issue, load_series, rebuild_series
from scripts.mindtree import mindtree_filename, render_mindtree
from scripts.pdf_to_md import Article, convert_pdf
from scripts.render import SCENES, render_note, scene_from_note
from scripts.series_edit import add_cover_titles, unmatched_titles
from scripts.review_text import apply_review, review
from scripts.source import SourceError, fetch_issue
from scripts.check_text import check_issue
from scripts.text_rules import RULES_FILE, RulesError, load_data, load_rules, save_data

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_VAULT = Path(r"D:\PersonalNotes\ProjectsNotes\wechat_xinqiu_articles")
DEFAULT_CONFIG = REPO_ROOT / "config" / "ai.yaml"
DEFAULT_MIN_CHARS = 800
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_EMBED = re.compile(r"!\[\[attachments/([^\]|#/\\:]+)\]\]")  # no ':' (Windows drive-relative)
_IMG = re.compile(r"!\[[^\]]*\]\(\s*<?(?:\./)?attachments/([^)>\s/\\:]+)>?\s*\)")
_FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
_REQUIRED_FRONT = ("title", "section", "issue_date", "id")  # what site/lib/content.mjs needs


class CliError(Exception):
    """Expected failure; the message is safe to print."""


def _write_text_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _front_matter(md: str) -> dict:
    m = _FRONT.match(md)
    data = yaml.safe_load(m.group(1)) if m else None
    return data if isinstance(data, dict) else {}


def _check_note_front_matter(text: str, note: Path, art_id: str) -> None:
    """The approved note must carry the front matter the site's content schema requires."""
    m = _FRONT.match(text)
    if not m:
        raise CliError(f"{note}: missing YAML front matter (a leading --- block)")
    try:
        data = yaml.safe_load(m.group(1))
    except yaml.YAMLError:
        raise CliError(f"{note}: front matter is not valid YAML") from None
    if not isinstance(data, dict):
        raise CliError(f"{note}: front matter must be a mapping")
    for key in _REQUIRED_FRONT:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            hint = " (quote dates, e.g. '2026-11-01')" if value is not None and key == "issue_date" else ""
            raise CliError(f"{note}: front matter field '{key}' must be a non-empty string{hint}")
    if data["id"] != art_id:
        raise CliError(f"{note}: front matter id {data['id']!r} does not match {art_id!r}")


def parse_article_id(art_id: str) -> tuple[str, str]:
    parts = art_id.split("/")
    if (".." in art_id or len(parts) != 2 or not _DATE.fullmatch(parts[0])
            or not _SLUG.fullmatch(parts[1])):
        raise CliError(f"invalid article id {art_id!r}; expected YYYY-MM-DD/slug")
    return parts[0], parts[1]


def _convert_and_report(pdf: Path, out_dir: Path, issue_date: str):
    """Run stage 1, report skipped pages and image failures, and refuse an empty result."""
    result = convert_pdf(pdf, out_dir, issue_date)
    pages = result.all_skipped_pages()
    for pno in pages:
        print(f"skipped page {pno} (no text layer)")
    for warning in result.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    if not result:
        hint = "; the PDF may be scanned (OCR it first)" if pages else ""
        raise CliError(f"no articles found in {pdf}{hint}")
    return result


def _mindtree_png(analysis: dict, art, slug: str, issue_date: str):
    """Render the mind tree to PNG bytes; a failure is a warning, never a failed article."""
    try:
        with tempfile.TemporaryDirectory(prefix="mindtree-") as tmp:
            out = render_mindtree(analysis["mind_tree"], art.title, Path(tmp) / "t.png")
            return mindtree_filename(issue_date, slug), out.read_bytes()
    except Exception as e:  # noqa: BLE001 - the note is still useful without the picture
        print(f"warning: {art.id}: mind tree PNG skipped ({type(e).__name__}: {e})", file=sys.stderr)
        return None, None


def _body_chars(path: Path) -> int:
    return len(_FRONT.sub("", path.read_text(encoding="utf-8"), count=1).strip())


def _select(articles, args) -> tuple[list, list[str]]:
    """Pick the articles to analyze; returns (selected, skip reasons per skipped article)."""
    skipped: list[str] = []
    chosen = []
    for art in articles:
        n = _body_chars(art.path)
        if args.min_chars > 0 and n < args.min_chars:
            skipped.append(f"{art.id}: body {n} chars < --min-chars {args.min_chars} (contents stub?)")
        else:
            chosen.append(art)
    if args.only:
        wanted = {o.split("/")[-1] for o in args.only}
        known = {a.path.stem for a in articles}
        if wanted - known:
            raise CliError(f"--only: no such article: {', '.join(sorted(wanted - known))}; "
                           f"found: {', '.join(sorted(known))}")
        kept = [a for a in chosen if a.path.stem in wanted]
        skipped += [f"{a.id}: not selected by --only" for a in chosen if a not in kept]
        chosen = kept
    if args.limit is not None and len(chosen) > args.limit:
        skipped += [f"{a.id}: beyond --limit {args.limit}" for a in chosen[args.limit:]]
        chosen = chosen[:args.limit]
    return chosen, skipped


def _load_series_dir(src: Path, stage: Path, vault: Path, issue_date: str):
    """Read a series folder written by `issue` into `stage` (a scratch copy; src is never written).

    Returns (articles, errors). The analysis cache is seeded from the vault so reruns reuse it.
    """
    if not src.is_dir():
        raise CliError(f"series folder not found: {src}")
    paths = sorted(src.glob("*.md"))
    if not paths:
        raise CliError(f"no articles (*.md) in {src}")
    (stage / "attachments").mkdir(parents=True)
    articles, errors = [], []
    for md_path in paths:
        slug = md_path.stem
        text = md_path.read_text(encoding="utf-8")
        fm = _front_matter(text)
        art_id = f"{issue_date}/{slug}"
        if str(fm.get("issue_date")) != issue_date:
            errors.append(f"{art_id}: front matter issue_date {fm.get('issue_date')!r} "
                          f"does not match --issue-date {issue_date}")
            continue
        if not all(isinstance(fm.get(k), str) and fm[k].strip() for k in ("title", "section")):
            errors.append(f"{art_id}: front matter needs non-empty title and section")
            continue
        images, missing = [], None
        for name in dict.fromkeys(_IMG.findall(text)):
            for folder in (src / "attachments", src.parent.parent / "articles" / "attachments"):
                if (folder / name).is_file():
                    dest = stage / "attachments" / name
                    shutil.copyfile(folder / name, dest)
                    images.append(dest)
                    break
            else:
                missing = name
                break
        if missing:
            errors.append(f"{art_id}: embedded image {missing} not found in {src / 'attachments'} "
                          "or the issue's articles/attachments")
            continue
        staged = stage / md_path.name
        shutil.copyfile(md_path, staged)
        seeded = analysis_path(vault / issue_date / f"{slug}.md")
        if seeded.is_file():
            shutil.copyfile(seeded, analysis_path(staged))
        articles.append(Article(art_id, fm["title"], fm["section"], staged, images))
    return articles, errors


def cmd_run(args, client) -> int:
    if not _DATE.fullmatch(args.issue_date):
        raise CliError(f"invalid --issue-date {args.issue_date!r}; expected YYYY-MM-DD")
    if args.from_dir is None and not args.pdf.is_file():
        raise CliError(f"PDF not found: {args.pdf}")
    if args.from_dir is not None and not args.from_dir.is_dir():
        raise CliError(f"series folder not found: {args.from_dir}")
    if client is None:
        cfg = load_ai_config(args.config)
        client = make_client(cfg)
    else:
        cfg = AIConfig("openai_compatible", "", "", "")
    if args.from_dir is not None:
        with tempfile.TemporaryDirectory(prefix="series-import-") as stage:
            articles, errors = _load_series_dir(args.from_dir, Path(stage), args.vault,
                                                args.issue_date)
            return _analyze_and_write(articles, errors, args, cfg, client)
    work = (args.work_dir or REPO_ROOT / "work") / args.issue_date
    articles = _convert_and_report(args.pdf, work, args.issue_date)
    return _analyze_and_write(articles, [], args, cfg, client)


def _analyze_and_write(articles, errors, args, cfg, client) -> int:
    """Select, analyze and write vault notes; `errors` are articles that could not be loaded."""
    vault = args.vault
    out_dir = vault / args.issue_date
    for msg in errors:
        print(f"error: {msg}", file=sys.stderr)
    selected, skipped = _select(articles, args)
    for reason in skipped:
        print(f"skipped {reason}")
    print(f"{len(articles)} articles found, {len(selected)} to analyze "
          f"(~{len(selected)} model calls), {len(skipped)} skipped"
          + (f" ({_skip_summary(skipped, args)})" if skipped else ""))
    if not selected:
        raise CliError("nothing to analyze (see --min-chars, --only, --limit)")
    failed = len(errors)
    for art in selected:
        slug = art.path.stem
        try:
            analysis = analyze_article(art.path, cfg, client, force=args.reanalyze)
        except AnalysisAborted as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        except AnalysisFailed as e:
            failed += 1
            print(f"error: {art.id}: {e}", file=sys.stderr)
            continue
        png_name, png_bytes = _mindtree_png(analysis, art, slug, args.issue_date)
        png_dest = vault / "attachments" / png_name if png_name else None
        note_kept = (vault / args.issue_date / f"{slug}.md").exists() and not args.overwrite_notes
        keep_png = (png_dest is not None and note_kept and png_dest.is_file()
                    and png_dest.read_bytes() != png_bytes)
        if keep_png:
            print(f"warning: {art.id}: mind tree PNG differs from the one in the vault (kept); "
                  "use --overwrite-notes to replace", file=sys.stderr)
        collision = next((img for img in art.images
                          if (vault / "attachments" / img.name).is_file()
                          and (vault / "attachments" / img.name).read_bytes() != img.read_bytes()),
                         None)
        if collision is not None and not args.overwrite_notes:
            failed += 1
            print(f"error: {art.id}: attachment {collision.name} already exists in the vault "
                  "with different content (use --overwrite-notes to overwrite)", file=sys.stderr)
            continue
        out_dir.mkdir(parents=True, exist_ok=True)
        (vault / "attachments").mkdir(parents=True, exist_ok=True)
        for img in art.images:
            dest = vault / "attachments" / img.name
            if not dest.exists() or (args.overwrite_notes and dest.read_bytes() != img.read_bytes()):
                shutil.copyfile(img, dest)
        if (png_dest is not None and not keep_png
                and (not png_dest.is_file() or png_dest.read_bytes() != png_bytes)):
            png_dest.write_bytes(png_bytes)
        note = out_dir / f"{slug}.md"
        if not analysis_path(note).exists() or (args.overwrite_notes or not note.exists()):
            shutil.copyfile(analysis_path(art.path), analysis_path(note))
        if note.exists() and not args.overwrite_notes:
            print(f"kept existing note (use --overwrite-notes to overwrite): {note}")
            if png_name and png_name not in note.read_text(encoding="utf-8"):
                print(f"mind tree PNG written to {png_dest}; --overwrite-notes is needed "
                      "for the note to embed it")
            continue
        md = art.path.read_text(encoding="utf-8")
        _write_text_atomic(note, render_note(md, _front_matter(md), analysis, mindtree_image=png_name))
        print(f"wrote {note}")
    if failed:
        print(f"error: {failed} of {len(selected) + len(errors)} articles failed", file=sys.stderr)
        return 1
    return 0


def _skip_summary(skipped: list[str], args) -> str:
    short = sum("--min-chars" in s for s in skipped)
    other = len(skipped) - short
    parts = ([f"{short} under {args.min_chars} chars"] if short else []) + (
        [f"{other} not selected by --only/--limit"] if other else [])
    return ", ".join(parts)


def cmd_convert(args) -> int:
    """Stage 1 only: PDF -> Markdown + attachments. Needs no AI config or secret."""
    if not _DATE.fullmatch(args.issue_date):
        raise CliError(f"invalid --issue-date {args.issue_date!r}; expected YYYY-MM-DD")
    if not args.pdf.is_file():
        raise CliError(f"PDF not found: {args.pdf}")
    articles = _convert_and_report(args.pdf, args.out_dir, args.issue_date)
    for art in articles:
        print(f"wrote {art.path}")
    print(f"converted {len(articles)} articles into {args.out_dir}")
    return 0


def cmd_issue(args) -> int:
    """Build issues/<date>/ (cover, articles, full text, series copies); no AI needed."""
    if not _DATE.fullmatch(args.issue_date):
        raise CliError(f"invalid --issue-date {args.issue_date!r}; expected YYYY-MM-DD")
    try:
        result = build_issue(args.pdf, args.cover, args.issue_date, args.out_root, args.series)
    except IssueError as e:
        raise CliError(str(e)) from None
    print(f"built {args.out_root / args.issue_date}: {result.article_count} articles")
    for slug, count in result.series_counts.items():
        print(f"series {slug}: {count}" if count else f"series {slug}: 0 articles matched")
    if result.warnings:
        if hasattr(sys.stdout, "reconfigure"):  # a legacy console codec must not crash the report
            sys.stdout.reconfigure(errors="replace")
        print(f"REVIEW: {len(result.warnings)} item(s) to check in the converted text:")
        for w in result.warnings:
            print(f"  - {w}")
    return 0


def cmd_fetch(args) -> int:
    """Download the issue PDF and cover from the configured source."""
    if not _DATE.fullmatch(args.issue_date):
        raise CliError(f"invalid --issue-date {args.issue_date!r}; expected YYYY-MM-DD")
    try:
        cfg = yaml.safe_load(args.source.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise CliError(f"cannot read source config {args.source}: {e}") from None
    base = cfg.get("source_base_url") if isinstance(cfg, dict) else None
    if not isinstance(base, str) or not base:
        raise CliError(f"{args.source}: missing string 'source_base_url'")
    try:
        pdf, cover = fetch_issue(args.issue_date, args.out_dir, base)
    except SourceError as e:
        raise CliError(str(e)) from None
    print(f"fetched {pdf} and {cover}")
    return 0


def cmd_approve(args) -> int:
    issue, slug = parse_article_id(args.article_id)
    note = args.vault / issue / f"{slug}.md"
    analysis = args.vault / issue / f"{slug}.analysis.json"
    if not note.is_file():
        raise CliError(f"reviewed note not found: {note}")
    if not analysis.is_file():
        raise CliError(f"analysis JSON not found: {analysis}")
    text = note.read_text(encoding="utf-8")
    _check_note_front_matter(text, note, args.article_id)
    images = sorted(set(_EMBED.findall(text)))
    for name in images:
        if not (args.vault / "attachments" / name).is_file():
            raise CliError(f"referenced image not found: {args.vault / 'attachments' / name}")
    target = args.repo / "content" / issue / slug
    if target.exists() and not args.force:
        raise CliError(f"{target} already exists; use --force to overwrite")
    target.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f".{slug}.", dir=target.parent))
    try:
        shutil.copyfile(note, stage / "index.md")
        shutil.copyfile(analysis, stage / "analysis.json")
        if images:
            (stage / "attachments").mkdir()
            for name in images:
                shutil.copyfile(args.vault / "attachments" / name, stage / "attachments" / name)
        backup = None
        if target.exists():
            backup = target.with_name(f".{slug}.old")
            shutil.rmtree(backup, ignore_errors=True)
            os.replace(target, backup)
        try:
            os.replace(stage, target)
        except OSError:
            if backup is not None:
                os.replace(backup, target)
            raise
        if backup is not None:
            shutil.rmtree(backup, ignore_errors=True)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    print(f"approved {args.article_id} -> {target}")
    return 0


def _ask(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        raise CliError("no input available; pass --pick (e.g. --pick all) and --yes") from None


def cmd_series(args) -> int:
    """Rebuild issues/<date>/series from the issue's articles (after editing config/series.yaml)."""
    if not _DATE.fullmatch(args.issue_date):
        raise CliError(f"invalid issue date {args.issue_date!r}; expected YYYY-MM-DD")
    result = rebuild_series(args.repo / "issues" / args.issue_date, load_series(args.series))
    for slug, count in sorted(result.series_counts.items()):
        print(f"series {slug}: {count} article(s)" + ("  <- none matched; check config/series.yaml" if count == 0 else ""))
    print(f"Next: git add issues/{args.issue_date}, commit and push.")
    return 0


def cmd_review_text(args, client) -> int:
    """AI review of issues/<date>/full.md: find broken paragraph breaks, learn rules, rebuild."""
    if not _DATE.fullmatch(args.issue_date):
        raise CliError(f"invalid issue date {args.issue_date!r}; expected YYYY-MM-DD")
    issue_dir = args.repo / "issues" / args.issue_date
    full = issue_dir / "full.md"
    if not full.is_file():
        raise CliError(f"{full} not found; build the issue first")
    rules = load_rules(args.rules)
    if client is None:
        client = make_client(load_ai_config(args.config))
    rv = review(full.read_text(encoding="utf-8"), rules, client)
    if not rv.cases:
        print("No paragraphs end mid-sentence. Nothing to review.")
        return 0
    print(f"{len(rv.cases)} suspect paragraph(s): {rv.count('join')} split sentence(s), "
          f"{rv.count('keep')} fine as written, {rv.count('truncated')} cut off (text missing).")
    for c in rv.cases:
        verdict, reason = rv.verdicts.get(c.id, ("unjudged", ""))
        if verdict in ("join", "truncated", "unjudged"):
            print(f"  [{verdict}] ...{c.prev[-50:]!r} | {c.next[:40]!r} {reason}")
    for name, entries in rv.general.items():
        for e in entries:
            print(f"  rule {name}: {e.get('regex') or e.get('text')!r}  ({e['reason']})")
    for rule, why in rv.rejected:
        print(f"  rule rejected ({why}): {rule.get('regex') or rule.get('text')!r}")
    data, added = apply_review(rv, load_data(args.rules), args.issue_date)
    if not added:
        print("No new rules to save.")
    else:
        if not args.yes and _ask(f"Save {added} new rule(s) to {args.rules}? [y/N] ").strip().lower() not in ("y", "yes"):
            raise CliError("cancelled; nothing saved")
        save_data(data, args.rules)
        print(f"saved {added} rule(s) to {args.rules}")
    pdf = args.pdf or args.repo / "input" / f"TE_{args.issue_date}.pdf"
    cover = issue_dir / "cover.jpg"
    command = f"python -m scripts.cli issue {pdf} --cover {cover} --issue-date {args.issue_date} --out-root issues"
    if not (pdf.is_file() and cover.is_file()):
        print(f"To apply the rules, rebuild the issue from its PDF:" + chr(10) + f"  {command}")
        return 0
    if not (args.yes or _ask("Rebuild the issue now so full.md uses the rules? [y/N] ").strip().lower() in ("y", "yes")):
        print(f"Not rebuilt. To apply the rules later:" + chr(10) + f"  {command}")
        return 0
    result = build_issue(pdf, cover, args.issue_date, args.repo / "issues", args.series)
    errors, warnings = check_issue(issue_dir, rules=load_rules(args.rules))
    print(f"rebuilt {issue_dir}: {result.article_count} articles; text check: "
          f"{len(errors)} error(s), {len(warnings)} warning(s)")
    for e in errors:
        print(f"  ERROR {e}")
    print("Next: review the result, then git add issues/%s config/text_rules.json, commit and push." % args.issue_date)
    return 1 if errors else 0


def cmd_cover(args) -> int:
    """Ask for the cover-story article titles of an issue and save them in config/series.yaml."""
    if not _DATE.fullmatch(args.issue_date):
        raise CliError(f"invalid issue date {args.issue_date!r}; expected YYYY-MM-DD")
    titles = [t.strip() for t in args.title or [] if t.strip()]
    if not args.title:
        print(f"Cover story article titles for {args.issue_date}, one per line (empty line to finish).")
        while True:
            line = _ask(f"  title {len(titles) + 1}: ").strip()
            if not line:
                break
            titles.append(line)
    if not titles:
        raise CliError("no titles given; nothing changed")
    missing = unmatched_titles(args.repo / "issues" / args.issue_date, titles)
    for t in missing:
        print(f"warning: no converted article is titled {t!r} (check spelling after the issue is converted)")
    try:
        add_cover_titles(args.series, args.issue_date, titles)
    except IssueError as e:
        raise CliError(str(e)) from None
    print(f"saved {len(titles)} cover-story title(s) for {args.issue_date} in {args.series}")
    return 0


def cmd_headlines(args) -> int:
    """Ask which reviewed series notes to include, then write issues/<date>/headlines.md."""
    series = load_series(args.series)
    notes = find_notes(args.vault, args.issue_date, series)
    if args.only_series:
        notes = [n for n in notes if n.series.slug == args.only_series]
        if not notes:
            raise CliError(f"no reviewed notes for series {args.only_series!r}")
    if args.pick is None:
        chosen = choose(notes, args.issue_date, _ask, print)
    else:
        try:
            chosen = [notes[i] for i in parse_selection(args.pick, len(notes))]
        except ValueError as e:
            raise CliError(f"--pick: {e}") from None
    dest = args.repo / "issues" / args.issue_date / "headlines.md"
    print(f"\nWeekly headlines for {args.issue_date}: " + ", ".join(n.title for n in chosen))
    if not args.yes:
        note = " It already exists and will be replaced." if dest.exists() else ""
        if _ask(f"Write {dest}?{note} [y/N] ").strip().lower() not in ("y", "yes"):
            raise CliError("cancelled; nothing written")
    print(f"wrote {write_headlines(args.vault, args.repo, args.issue_date, chosen)}")
    print("Next: review the file, then git add issues/%s, commit and push." % args.issue_date)
    return 0


def cmd_wallpapers(args) -> int:
    """Replace the RaC home banner pool with the 7 images of one random week."""
    from scripts.wallpapers import WallpaperError, refresh
    try:
        changes = refresh(args.out_dir)
    except WallpaperError as e:
        raise CliError(str(e)) from None
    print("\n".join(changes))
    return 0


def cmd_quote(args) -> int:
    """Fetch today's quote of the day for the RaC home banner."""
    from scripts.quote import QuoteError, refresh
    try:
        changes = refresh(args.out)
    except QuoteError as e:
        raise CliError(str(e)) from None
    print("\n".join(changes))
    return 0


def cmd_render(args) -> int:
    """Turn the reviewed vault note itself into the wechat/zsxq file next to it."""
    issue, slug = parse_article_id(args.article_id)
    note = args.vault / issue / f"{slug}.md"
    if not note.is_file():
        raise CliError(f"reviewed note not found: {note}")
    out = scene_from_note(note.read_text(encoding="utf-8"), args.scene)
    dest = note.with_name(f"{slug}.{args.scene}.md")
    _write_text_atomic(dest, out)
    print(f"wrote {dest}")
    return 0


def _non_negative(text: str) -> int:
    value = int(text)
    if value < 0:
        raise argparse.ArgumentTypeError("must be >= 0")
    return value


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m scripts.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="convert a PDF, analyze articles, write notes into the vault")
    r.add_argument("pdf", type=Path, nargs="?", help="issue PDF (or use --from-dir)")
    r.add_argument("--from-dir", type=Path, metavar="DIR",
                   help="import issues/<date>/series/<slug> instead of converting a PDF")
    r.add_argument("--issue-date", required=True, metavar="YYYY-MM-DD")
    r.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    r.add_argument("--config", type=Path, default=DEFAULT_CONFIG,
                   help="default: <repo>/config/ai.yaml")
    r.add_argument("--work-dir", type=Path, default=None, help="default: <repo>/work")
    r.add_argument("--only", action="append", metavar="SLUG",
                   help="analyze only this article (repeatable)")
    r.add_argument("--limit", type=_positive, metavar="N", help="analyze at most N articles")
    r.add_argument("--min-chars", type=_non_negative, default=DEFAULT_MIN_CHARS, metavar="N",
                   help=f"skip articles with a shorter body (contents stubs); default "
                        f"{DEFAULT_MIN_CHARS}, 0 disables")
    r.add_argument("--reanalyze", action="store_true",
                   help="re-run the model for the selected articles even if cached")
    r.add_argument("--overwrite-notes", action="store_true",
                   help="overwrite existing vault notes and attachments of the selected articles")
    c = sub.add_parser("convert", help="stage 1 only: convert a PDF to Markdown (no AI)")
    c.add_argument("pdf", type=Path)
    c.add_argument("--issue-date", required=True, metavar="YYYY-MM-DD")
    c.add_argument("--out-dir", type=Path, required=True)
    i = sub.add_parser("issue", help="build an issue folder (cover, articles, full text, series)")
    i.add_argument("pdf", type=Path)
    i.add_argument("--cover", type=Path, required=True, help="cover JPEG")
    i.add_argument("--issue-date", required=True, metavar="YYYY-MM-DD")
    i.add_argument("--out-root", type=Path, default=Path("issues"))
    i.add_argument("--series", type=Path, default=REPO_ROOT / "config" / "series.yaml")
    f = sub.add_parser("fetch", help="download the issue PDF and cover from the source")
    f.add_argument("--issue-date", required=True, metavar="YYYY-MM-DD")
    f.add_argument("--out-dir", type=Path, required=True)
    f.add_argument("--source", type=Path, default=REPO_ROOT / "config" / "source.yaml")
    w = sub.add_parser("wallpapers", help="replace the home-page wallpapers with a random week from the Bing archive")
    w.add_argument("--out-dir", type=Path, default=REPO_ROOT / "site" / "assets" / "wallpapers")
    q = sub.add_parser("quote", help="fetch today's quote of the day (BrainyQuote) for the home page")
    q.add_argument("--out", type=Path, default=REPO_ROOT / "site" / "assets" / "quote.json")
    a = sub.add_parser("approve", help="copy a reviewed note into content/")
    a.add_argument("article_id", metavar="YYYY-MM-DD/slug")
    a.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    a.add_argument("--repo", type=Path, default=REPO_ROOT)
    a.add_argument("--force", action="store_true", help="overwrite an existing approved article")
    se = sub.add_parser("series", help="rebuild issues/<date>/series from the issue's articles (no PDF)")
    se.add_argument("issue_date", metavar="YYYY-MM-DD")
    se.add_argument("--repo", type=Path, default=REPO_ROOT)
    se.add_argument("--series", type=Path, default=REPO_ROOT / "config" / "series.yaml")
    hl = sub.add_parser("headlines", help="pick reviewed series notes and write issues/<date>/headlines.md")
    hl.add_argument("issue_date", metavar="YYYY-MM-DD")
    hl.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    hl.add_argument("--repo", type=Path, default=REPO_ROOT)
    hl.add_argument("--series", type=Path, default=REPO_ROOT / "config" / "series.yaml")
    hl.add_argument("--only-series", metavar="SLUG", help="list only this series")
    hl.add_argument("--pick", metavar="LIST",
                    help="skip the question: 'all' or numbers like 1,2 (numbering as listed)")
    hl.add_argument("--yes", action="store_true", help="skip the final confirmation")
    cv = sub.add_parser("cover", help="save the cover-story article titles of an issue in config/series.yaml")
    cv.add_argument("issue_date", metavar="YYYY-MM-DD")
    cv.add_argument("--title", action="append", metavar="TITLE", help="repeat per title; omit to be asked")
    cv.add_argument("--repo", type=Path, default=REPO_ROOT)
    cv.add_argument("--series", type=Path, default=REPO_ROOT / "config" / "series.yaml")
    rt = sub.add_parser("review-text", help="AI review of full.md: find broken sentences, save rules, rebuild")
    rt.add_argument("issue_date", metavar="YYYY-MM-DD")
    rt.add_argument("--repo", type=Path, default=REPO_ROOT)
    rt.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="default: <repo>/config/ai.yaml")
    rt.add_argument("--rules", type=Path, default=RULES_FILE, help="default: <repo>/config/text_rules.json")
    rt.add_argument("--series", type=Path, default=REPO_ROOT / "config" / "series.yaml")
    rt.add_argument("--pdf", type=Path, default=None, help="default: <repo>/input/TE_<date>.pdf")
    rt.add_argument("--yes", action="store_true", help="save the rules and rebuild without asking")
    rn = sub.add_parser("render", help="render a reviewed note for 公众号 (wechat) or 知识星球 (zsxq)")
    rn.add_argument("article_id", metavar="YYYY-MM-DD/slug")
    rn.add_argument("--scene", required=True, choices=sorted(set(SCENES) - {"vault"}))
    rn.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    return ap


def main(argv=None, client=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "run" and (args.pdf is None) == (args.from_dir is None):
        parser.error("run needs exactly one of: pdf, --from-dir")
    try:
        if args.cmd == "run":
            return cmd_run(args, client)
        if args.cmd == "fetch":
            return cmd_fetch(args)
        if args.cmd == "issue":
            return cmd_issue(args)
        if args.cmd == "render":
            return cmd_render(args)
        if args.cmd == "series":
            return cmd_series(args)
        if args.cmd == "headlines":
            return cmd_headlines(args)
        if args.cmd == "cover":
            return cmd_cover(args)
        if args.cmd == "review-text":
            return cmd_review_text(args, client)
        if args.cmd == "wallpapers":
            return cmd_wallpapers(args)
        if args.cmd == "quote":
            return cmd_quote(args)
        return cmd_convert(args) if args.cmd == "convert" else cmd_approve(args)
    except (CliError, ConfigError, HeadlinesError, IssueError, RulesError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 - last resort: a clean line instead of a traceback
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
