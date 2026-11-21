"""Pipeline CLI: `run` (PDF -> reviewed-in-vault notes) and `approve` (vault -> content/)."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

from scripts.ai_config import AIConfig, ConfigError, load_ai_config
from scripts.analyze import AnalysisFailed, analysis_path, analyze_article, make_client
from scripts.pdf_to_md import convert_pdf
from scripts.render import SCENES, render_note

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_VAULT = Path(r"D:\PersonalNotes\ProjectsNotes\wechat_xinqiu_articles")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_EMBED = re.compile(r"!\[\[attachments/([^\]|#/\\]+)\]\]")
_FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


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


def parse_article_id(art_id: str) -> tuple[str, str]:
    parts = art_id.split("/")
    if (".." in art_id or len(parts) != 2 or not _DATE.fullmatch(parts[0])
            or not _SLUG.fullmatch(parts[1])):
        raise CliError(f"invalid article id {art_id!r}; expected YYYY-MM-DD/slug")
    return parts[0], parts[1]


def cmd_run(args, client) -> int:
    if not _DATE.fullmatch(args.issue_date):
        raise CliError(f"invalid --issue-date {args.issue_date!r}; expected YYYY-MM-DD")
    if not args.pdf.is_file():
        raise CliError(f"PDF not found: {args.pdf}")
    if client is None:
        cfg = load_ai_config(args.config)
        client = make_client(cfg)
    else:
        cfg = AIConfig("openai_compatible", "", "", "")
    work = (args.work_dir or REPO_ROOT / "work") / args.issue_date
    vault = args.vault
    out_dir = vault / args.issue_date
    articles = convert_pdf(args.pdf, work, args.issue_date)
    failed = 0
    for art in articles:
        slug = art.path.stem
        try:
            analysis = analyze_article(art.path, cfg, client, force=args.force)
        except AnalysisFailed as e:
            failed += 1
            print(f"error: {art.id}: {e}", file=sys.stderr)
            continue
        collision = next((img for img in art.images
                          if (vault / "attachments" / img.name).is_file()
                          and (vault / "attachments" / img.name).read_bytes() != img.read_bytes()),
                         None)
        if collision is not None and not args.force:
            failed += 1
            print(f"error: {art.id}: attachment {collision.name} already exists in the vault "
                  "with different content (use --force to overwrite)", file=sys.stderr)
            continue
        out_dir.mkdir(parents=True, exist_ok=True)
        (vault / "attachments").mkdir(parents=True, exist_ok=True)
        for img in art.images:
            dest = vault / "attachments" / img.name
            if not dest.exists() or (args.force and dest.read_bytes() != img.read_bytes()):
                shutil.copyfile(img, dest)
        note = out_dir / f"{slug}.md"
        if not analysis_path(note).exists() or (args.force or not note.exists()):
            shutil.copyfile(analysis_path(art.path), analysis_path(note))
        if note.exists() and not args.force:
            print(f"kept existing note (use --force to overwrite): {note}")
            continue
        md = art.path.read_text(encoding="utf-8")
        _write_text_atomic(note, render_note(md, _front_matter(md), analysis))
        print(f"wrote {note}")
    if failed:
        print(f"error: {failed} of {len(articles)} articles failed", file=sys.stderr)
        return 1
    return 0


def cmd_convert(args) -> int:
    """Stage 1 only: PDF -> Markdown + attachments. Needs no AI config or secret."""
    if not _DATE.fullmatch(args.issue_date):
        raise CliError(f"invalid --issue-date {args.issue_date!r}; expected YYYY-MM-DD")
    if not args.pdf.is_file():
        raise CliError(f"PDF not found: {args.pdf}")
    articles = convert_pdf(args.pdf, args.out_dir, args.issue_date)
    for art in articles:
        print(f"wrote {art.path}")
    print(f"converted {len(articles)} articles into {args.out_dir}")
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


_ORIGINAL = re.compile(r"\n## Original Text\n\n(.*?)\n\n## Mind Tree\n", re.DOTALL)


def cmd_render(args) -> int:
    """Render a reviewed vault note into the wechat/zsxq scene file next to it."""
    issue, slug = parse_article_id(args.article_id)
    note = args.vault / issue / f"{slug}.md"
    analysis = args.vault / issue / f"{slug}.analysis.json"
    if not note.is_file():
        raise CliError(f"reviewed note not found: {note}")
    if not analysis.is_file():
        raise CliError(f"analysis JSON not found: {analysis}")
    text = note.read_text(encoding="utf-8")
    m = _ORIGINAL.search(text)
    if not m:
        raise CliError(f"{note} has no '## Original Text' section followed by '## Mind Tree'")
    try:
        data = json.loads(analysis.read_text(encoding="utf-8"))
        out = render_note(m.group(1), _front_matter(text), data, scene=args.scene)
    except (ValueError, KeyError, TypeError) as e:
        raise CliError(f"cannot render {args.article_id}: {e}") from e
    dest = note.with_name(f"{slug}.{args.scene}.md")
    _write_text_atomic(dest, out)
    print(f"wrote {dest}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m scripts.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="convert a PDF, analyze articles, write notes into the vault")
    r.add_argument("pdf", type=Path)
    r.add_argument("--issue-date", required=True, metavar="YYYY-MM-DD")
    r.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    r.add_argument("--config", type=Path, default=Path("config/ai.yaml"))
    r.add_argument("--work-dir", type=Path, default=None, help="default: <repo>/work")
    r.add_argument("--force", action="store_true",
                   help="re-run analysis and overwrite existing vault notes")
    c = sub.add_parser("convert", help="stage 1 only: convert a PDF to Markdown (no AI)")
    c.add_argument("pdf", type=Path)
    c.add_argument("--issue-date", required=True, metavar="YYYY-MM-DD")
    c.add_argument("--out-dir", type=Path, required=True)
    a = sub.add_parser("approve", help="copy a reviewed note into content/")
    a.add_argument("article_id", metavar="YYYY-MM-DD/slug")
    a.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    a.add_argument("--repo", type=Path, default=REPO_ROOT)
    a.add_argument("--force", action="store_true", help="overwrite an existing approved article")
    rn = sub.add_parser("render", help="render a reviewed note for 公众号 (wechat) or 知识星球 (zsxq)")
    rn.add_argument("article_id", metavar="YYYY-MM-DD/slug")
    rn.add_argument("--scene", required=True, choices=sorted(set(SCENES) - {"vault"}))
    rn.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    return ap


def main(argv=None, client=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "run":
            return cmd_run(args, client)
        if args.cmd == "render":
            return cmd_render(args)
        return cmd_convert(args) if args.cmd == "convert" else cmd_approve(args)
    except (CliError, ConfigError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
