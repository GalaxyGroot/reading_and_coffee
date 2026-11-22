import json
import os
import re

import pytest

from scripts.cli import main

GOOD = {
    "takeaways": ["a", "b", "c"],
    "key_points": ["k"],
    "background": ["bg"],
    "questions": ["q"],
    "mind_tree": {"label": "root", "children": [{"label": "c1", "children": []}]},
}
DATE = "2026-11-01"


class FakeClient:
    def __init__(self, bad_marker=None):
        self.calls = 0
        self.bad_marker = bad_marker

    def complete(self, prompt):
        self.calls += 1
        if self.bad_marker and self.bad_marker in prompt:
            return "not json"
        return json.dumps(GOOD)


@pytest.fixture
def env(tmp_path, synthetic_pdf):
    return {"pdf": synthetic_pdf, "vault": tmp_path / "vault", "repo": tmp_path / "repo",
            "work": tmp_path / "work"}


def run(env, client, *extra):
    return main(["run", str(env["pdf"]), "--issue-date", DATE, "--vault", str(env["vault"]),
                 "--work-dir", str(env["work"]), "--min-chars", "0", *extra], client=client)


def approve(env, art_id, *extra):
    return main(["approve", art_id, "--vault", str(env["vault"]), "--repo", str(env["repo"]),
                 *extra])


def notes(env):
    return sorted((env["vault"] / DATE).glob("*.md"))


def test_run_writes_note_and_attachments(env):
    assert run(env, FakeClient()) == 0
    names = [p.name for p in notes(env)]
    assert names == ["dragons-and-data.md", "tea-and-sympathy.md"]
    note = (env["vault"] / DATE / "tea-and-sympathy.md").read_text(encoding="utf-8")
    assert "## Takeaways" in note and "## Original Text" not in note
    assert "LEFTONE" not in note and "RIGHTONE" not in note  # analysis only, no article text
    assert (env["vault"] / DATE / "tea-and-sympathy.analysis.json").is_file()
    atts = list((env["vault"] / "attachments").glob("*.png"))
    assert atts  # converted page images are still copied; notes embed only the mind tree
    embedded = re.findall(r"!\[\[attachments/([^\]]+)\]\]", note)
    assert embedded == [f"{DATE}_tea-and-sympathy-mindtree.png"]


def test_run_twice_is_idempotent(env):
    client = FakeClient()
    assert run(env, client) == 0
    first = {p: p.read_bytes() for p in env["vault"].rglob("*") if p.is_file()}
    calls = client.calls
    assert run(env, client) == 0
    assert client.calls == calls
    assert {p: p.read_bytes() for p in env["vault"].rglob("*") if p.is_file()} == first


def test_run_keeps_reviewed_edits(env):
    run(env, FakeClient())
    note = env["vault"] / DATE / "tea-and-sympathy.md"
    note.write_text(note.read_text(encoding="utf-8") + "\nMY EDIT\n", encoding="utf-8")
    run(env, FakeClient())
    assert "MY EDIT" in note.read_text(encoding="utf-8")


def test_failed_article_skipped_and_exit_nonzero(env, capsys):
    assert run(env, FakeClient(bad_marker="LEFTTHREE")) != 0
    assert [p.name for p in notes(env)] == ["tea-and-sympathy.md"]
    assert not (env["vault"] / DATE / "dragons-and-data.analysis.json").exists()
    assert "dragons-and-data" in capsys.readouterr().err


def test_approve_copies_into_content(env):
    run(env, FakeClient())
    vnote = env["vault"] / DATE / "tea-and-sympathy.md"
    assert approve(env, f"{DATE}/tea-and-sympathy") == 0
    target = env["repo"] / "content" / DATE / "tea-and-sympathy"
    assert (target / "index.md").read_bytes() == vnote.read_bytes()
    saved = json.loads((target / "analysis.json").read_text(encoding="utf-8"))
    assert len(saved.pop("source_sha256")) == 64 and saved == GOOD
    assert [p.name for p in (target / "attachments").iterdir()] == [  # only the mind tree
        f"{DATE}_tea-and-sympathy-mindtree.png"]


def test_approve_copies_referenced_images(env):
    run(env, FakeClient())
    slug = "dragons-and-data"
    note = env["vault"] / DATE / f"{slug}.md"
    text = note.read_text(encoding="utf-8")
    assert "![[attachments/" in text
    assert approve(env, f"{DATE}/{slug}") == 0
    target = env["repo"] / "content" / DATE / slug
    imgs = list((target / "attachments").glob("*.png"))
    embedded = set(re.findall(r"!\[\[attachments/([^\]]+)\]\]", text))
    assert embedded and {i.name for i in imgs} == embedded
    for i in imgs:
        assert i.read_bytes() == (env["vault"] / "attachments" / i.name).read_bytes()


def test_approve_refuses_overwrite_without_force(env, capsys):
    run(env, FakeClient())
    art = f"{DATE}/tea-and-sympathy"
    assert approve(env, art) == 0
    target = env["repo"] / "content" / DATE / "tea-and-sympathy" / "index.md"
    target.write_text("SENTINEL", encoding="utf-8")
    assert approve(env, art) != 0
    assert "--force" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == "SENTINEL"
    assert approve(env, art, "--force") == 0
    assert target.read_text(encoding="utf-8") != "SENTINEL"


def test_unapproved_article_never_in_content(env):
    run(env, FakeClient())
    assert approve(env, f"{DATE}/tea-and-sympathy") == 0
    content = env["repo"] / "content"
    assert not (content / DATE / "dragons-and-data").exists()
    assert [p.name for p in (content / DATE).iterdir()] == ["tea-and-sympathy"]


@pytest.mark.parametrize("bad", ["../x/y", "2026-11-01/../../etc", "2026-11-01", "nodate/slug",
                                 "2026-11-01/a/b", "2026-11-01/Bad Slug", "2026-11-01\\slug"])
def test_approve_rejects_bad_ids(env, bad, capsys):
    assert approve(env, bad) != 0
    assert "invalid article id" in capsys.readouterr().err
    assert not (env["repo"] / "content").exists()


def test_approve_missing_note_fails(env, capsys):
    assert approve(env, f"{DATE}/nope") != 0
    assert "not found" in capsys.readouterr().err
    assert not (env["repo"] / "content").exists()


def test_run_bad_issue_date_and_missing_pdf(env, capsys):
    assert main(["run", str(env["pdf"]), "--issue-date", "11-01-2026",
                 "--vault", str(env["vault"])], client=FakeClient()) != 0
    assert main(["run", "nope.pdf", "--issue-date", DATE, "--vault", str(env["vault"])],
                client=FakeClient()) != 0
    assert capsys.readouterr().err.count("error:") == 2


def _other_issue(env, tmp_path, date, color):
    import pymupdf
    from tests.conftest import FOOTER, _page
    doc = pymupdf.open()
    _page(doc, "BRITAIN", "Tea and sympathy", "LEFTONE a b.", "RIGHTONE c d.", 1)
    _page(doc, "CHINA", "Dragons and data", "LEFTTHREE one.", "RIGHTTHREE two.", 2)
    page = doc.new_page(width=612, height=792)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
    pix.set_rect(pix.irect, color)
    page.insert_image(pymupdf.Rect(100, 100, 500, 500), pixmap=pix)
    page.insert_textbox(pymupdf.Rect(50, 760, 450, 775), FOOTER, fontsize=8, fontname="helv")
    page.insert_textbox(pymupdf.Rect(520, 760, 560, 775), "3", fontsize=8, fontname="helv")
    pdf = tmp_path / f"{date}.pdf"
    doc.save(pdf)
    doc.close()
    return pdf


def test_cross_issue_same_slug_images_do_not_collide(env, tmp_path):
    assert run(env, FakeClient()) == 0
    pdf2 = _other_issue(env, tmp_path, "2026-11-08", (10, 20, 230))
    assert main(["run", str(pdf2), "--issue-date", "2026-11-08", "--vault", str(env["vault"]),
                 "--work-dir", str(env["work"]), "--min-chars", "0"], client=FakeClient()) == 0
    pages = []  # the page images each run copied into the vault (notes no longer embed them)
    for d in (DATE, "2026-11-08"):
        pages.append(sorted(p.name for p in (env["vault"] / "attachments").glob(f"{d}_*dragons*.png")
                            if not p.name.endswith("-mindtree.png")))
    assert pages[0] and pages[1] and not set(pages[0]) & set(pages[1])
    a, b = (env["vault"] / "attachments" / pages[0][0], env["vault"] / "attachments" / pages[1][0])
    assert a.read_bytes() != b.read_bytes()
    # each file still holds its own issue's bytes
    assert a.read_bytes() == (env["work"] / DATE / "attachments" / pages[0][0]).read_bytes()
    assert b.read_bytes() == (env["work"] / "2026-11-08" / "attachments" / pages[1][0]).read_bytes()


def test_image_name_collision_with_different_bytes_errors(env, capsys):
    assert run(env, FakeClient()) == 0
    img = next(p for p in (env["vault"] / "attachments").glob("*.png")
               if not p.name.endswith("-mindtree.png"))
    img.write_bytes(b"different")
    for n in notes(env):
        n.unlink()
    assert run(env, FakeClient()) != 0
    assert img.read_bytes() == b"different"
    assert "differ" in capsys.readouterr().err
    assert run(env, FakeClient(), "--overwrite-notes") == 0
    assert img.read_bytes() != b"different"


def _mindtree(env):
    return next((env["vault"] / "attachments").glob("*-mindtree.png"))


def test_mindtree_png_differs_with_kept_note_warns_and_keeps(env, capsys):
    assert run(env, FakeClient()) == 0
    png = _mindtree(env)
    png.write_bytes(b"old")
    capsys.readouterr()
    assert run(env, FakeClient()) == 0
    assert png.read_bytes() == b"old"
    assert "mind tree PNG differs from the one in the vault (kept)" in capsys.readouterr().err


def test_mindtree_png_differs_with_overwrite_notes_rewrites(env):
    assert run(env, FakeClient()) == 0
    png = _mindtree(env)
    png.write_bytes(b"old")
    assert run(env, FakeClient(), "--overwrite-notes") == 0
    assert png.read_bytes() != b"old"


def test_mindtree_png_differs_with_fresh_note_overwrites(env):
    assert run(env, FakeClient()) == 0
    png = _mindtree(env)
    png.write_bytes(b"old")
    for n in notes(env):
        n.unlink()
    assert run(env, FakeClient()) == 0
    assert png.read_bytes() != b"old"


def test_analysis_json_restored_when_note_kept(env):
    run(env, FakeClient())
    aj = env["vault"] / DATE / "tea-and-sympathy.analysis.json"
    aj.unlink()
    run(env, FakeClient())
    assert aj.is_file()


def test_approve_force_keeps_old_article_if_swap_fails(env, monkeypatch, capsys):
    run(env, FakeClient())
    art = f"{DATE}/tea-and-sympathy"
    assert approve(env, art) == 0
    target = env["repo"] / "content" / DATE / "tea-and-sympathy"
    (target / "index.md").write_text("OLD", encoding="utf-8")
    real = os.replace
    state = {"n": 0}

    def flaky(src, dst):
        if os.path.basename(str(dst)) == "tea-and-sympathy" and state["n"] == 0:
            state["n"] += 1
            raise OSError("boom")
        return real(src, dst)

    monkeypatch.setattr(os, "replace", flaky)
    assert approve(env, art, "--force") != 0
    assert (target / "index.md").read_text(encoding="utf-8") == "OLD"
    assert [p.name for p in target.parent.iterdir()] == ["tea-and-sympathy"]


def test_convert_only_needs_no_ai_config(env, capsys):
    out = env["work"] / "out"
    rc = main(["convert", str(env["pdf"]), "--issue-date", DATE, "--out-dir", str(out)])
    assert rc == 0
    assert list(out.rglob("*.md"))


def test_convert_rejects_bad_date(env):
    assert main(["convert", str(env["pdf"]), "--issue-date", "2026-1-1",
                 "--out-dir", str(env["work"])]) == 1


@pytest.mark.parametrize("scene", ["wechat", "zsxq"])
def test_render_writes_scene_file_next_to_note(env, scene):
    run(env, FakeClient())
    slug = "dragons-and-data"
    vnote = env["vault"] / DATE / f"{slug}.md"
    before = vnote.read_bytes()
    assert main(["render", f"{DATE}/{slug}", "--scene", scene, "--vault", str(env["vault"])]) == 0
    out = env["vault"] / DATE / f"{slug}.{scene}.md"
    text = out.read_text(encoding="utf-8")
    assert "[[" not in text and "## Original Text" not in text and "## Questions" in text
    assert "![](attachments/" in text and text.startswith("---\n")
    assert vnote.read_bytes() == before


@pytest.mark.parametrize("scene", ["wechat", "zsxq"])
def test_render_carries_reviewer_edits_and_flattens_links(env, scene):
    run(env, FakeClient())
    slug = "tea-and-sympathy"
    vnote = env["vault"] / DATE / f"{slug}.md"
    text = vnote.read_text(encoding="utf-8")
    text = text.replace("- a\n", "- REVIEWED TAKEAWAY see [[Other note|the label]] and [[Bare]]\n", 1)
    text += "\n![[attachments/x.png|200]]\n\nstray ]] and ![[Embedded note]]\n"
    text = text.replace("title:", "title: '[[Wiki]] '\nold_title:", 1)
    vnote.write_text(text, encoding="utf-8")
    (env["vault"] / DATE / f"{slug}.analysis.json").unlink()  # the render needs no analysis JSON
    assert main(["render", f"{DATE}/{slug}", "--scene", scene, "--vault", str(env["vault"])]) == 0
    out = (env["vault"] / DATE / f"{slug}.{scene}.md").read_text(encoding="utf-8")
    assert "REVIEWED TAKEAWAY see the label and Bare" in out
    assert "![](attachments/x.png)" in out and "|200" not in out
    assert "stray  and Embedded note" in out
    assert "[[" not in out and "]]" not in out
    assert "Wiki" in out.split("---\n")[1]
    assert "- b\n" in out  # untouched analysis lines come through from the note


def test_render_rejects_unknown_scene_and_bad_id(env, capsys):
    run(env, FakeClient())
    with pytest.raises(SystemExit) as e:  # argparse refuses scenes other than wechat/zsxq
        main(["render", f"{DATE}/dragons-and-data", "--scene", "vault", "--vault", str(env["vault"])])
    assert e.value.code == 2
    assert main(["render", "../x", "--scene", "wechat", "--vault", str(env["vault"])]) == 1
    assert main(["render", f"{DATE}/nope", "--scene", "wechat", "--vault", str(env["vault"])]) == 1


# --- run scoping ---

def _long_pdf(tmp_path):
    import pymupdf
    from tests.conftest import _page
    def words(tag):  # about 650 characters per column; unique so it is not taken for furniture
        return " ".join(f"{tag}{i}" for i in range(110))

    doc = pymupdf.open()
    _page(doc, "BRITAIN", "Long read one", words("a"), words("b"), 1)
    _page(doc, "CHINA", "Long read two", words("c"), words("d"), 2)
    _page(doc, "WORLD", "Short stub", "tiny text.", "more tiny.", 3)
    pdf = tmp_path / "long.pdf"
    doc.save(pdf)
    doc.close()
    return pdf


@pytest.fixture
def long_env(env, tmp_path):
    return {**env, "pdf": _long_pdf(tmp_path)}


def test_default_min_chars_skips_and_reports_stubs(long_env, capsys):
    client = FakeClient()
    assert main(["run", str(long_env["pdf"]), "--issue-date", DATE, "--vault", str(long_env["vault"]),
                 "--work-dir", str(long_env["work"])], client=client) == 0
    out = capsys.readouterr().out
    assert "3 articles found, 2 to analyze (~2 model calls), 1 skipped (1 under 800 chars)" in out
    assert "skipped 2026-11-01/short-stub" in out and "--min-chars" in out
    assert client.calls == 2
    assert [p.name for p in notes(long_env)] == ["long-read-one.md", "long-read-two.md"]


def test_min_chars_zero_disables_stub_skipping(long_env, capsys):
    client = FakeClient()
    assert run(long_env, client) == 0
    assert "3 articles found, 3 to analyze (~3 model calls), 0 skipped" in capsys.readouterr().out
    assert client.calls == 3


def test_only_analyzes_just_that_article(long_env, capsys):
    client = FakeClient()
    assert run(long_env, client, "--only", "long-read-two") == 0
    assert client.calls == 1
    assert [p.name for p in notes(long_env)] == ["long-read-two.md"]
    assert "3 articles found, 1 to analyze (~1 model calls), 2 skipped" in capsys.readouterr().out


def test_only_is_repeatable_and_unknown_slug_errors(long_env, capsys):
    client = FakeClient()
    assert run(long_env, client, "--only", "long-read-one", "--only", "short-stub") == 0
    assert client.calls == 2
    assert run(long_env, FakeClient(), "--only", "nope") == 1
    assert "no such article" in capsys.readouterr().err


def test_limit_caps_articles(long_env):
    client = FakeClient()
    assert run(long_env, client, "--limit", "1") == 0
    assert client.calls == 1 and len(notes(long_env)) == 1


def test_reanalyze_calls_client_only_for_selected(long_env):
    client = FakeClient()
    run(long_env, client)
    assert client.calls == 3
    run(long_env, client, "--only", "long-read-one", "--reanalyze")
    assert client.calls == 4
    run(long_env, client, "--reanalyze")
    assert client.calls == 7
    run(long_env, client)  # cached
    assert client.calls == 7


def test_notes_untouched_without_overwrite_notes(long_env, capsys):
    run(long_env, FakeClient())
    note = long_env["vault"] / DATE / "long-read-one.md"
    note.write_text("REVIEWED", encoding="utf-8")
    other = long_env["vault"] / DATE / "long-read-two.md"
    other_before = other.read_bytes()
    run(long_env, FakeClient(), "--reanalyze")
    assert note.read_text(encoding="utf-8") == "REVIEWED"
    assert "--overwrite-notes" in capsys.readouterr().out
    run(long_env, FakeClient(), "--only", "long-read-one", "--overwrite-notes")
    assert note.read_text(encoding="utf-8") != "REVIEWED"
    assert other.read_bytes() == other_before


def test_all_skipped_exits_nonzero(long_env, capsys):
    assert main(["run", str(long_env["pdf"]), "--issue-date", DATE, "--vault", str(long_env["vault"]),
                 "--work-dir", str(long_env["work"]), "--min-chars", "100000"],
                client=FakeClient()) == 1
    assert "nothing to analyze" in capsys.readouterr().err


def test_auth_failure_stops_the_run(long_env, capsys):
    class Denied:
        calls = 0

        def complete(self, prompt):
            from scripts.analyze import ModelAuthError
            Denied.calls += 1
            raise ModelAuthError("HTTP 401 from model endpoint: check the API key and its permissions")

    assert run(long_env, Denied()) == 1
    assert Denied.calls == 1 and "401" in capsys.readouterr().err


# --- skipped pages, empty results ---

def _pdf_with_cover(tmp_path, only_scanned=False):
    import pymupdf
    from tests.conftest import FOOTER, _page
    doc = pymupdf.open()

    def scan(n):
        page = doc.new_page(width=612, height=792)
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
        pix.set_rect(pix.irect, (5, 5, 5))
        page.insert_image(pymupdf.Rect(100, 100, 500, 500), pixmap=pix)
        page.insert_textbox(pymupdf.Rect(50, 760, 450, 775), FOOTER, fontsize=8, fontname="helv")
        page.insert_textbox(pymupdf.Rect(520, 760, 560, 775), str(n), fontsize=8, fontname="helv")

    scan(1)
    if only_scanned:
        scan(2)
    else:
        _page(doc, "BRITAIN", "Tea and sympathy", "LEFTONE a b.", "RIGHTONE c d.", 2)
        _page(doc, "CHINA", "Dragons and data", "LEFTTHREE one.", "RIGHTTHREE two.", 3)
    pdf = tmp_path / ("scanned.pdf" if only_scanned else "cover.pdf")
    doc.save(pdf)
    doc.close()
    return pdf


def test_image_only_first_page_reported(env, tmp_path, capsys):
    pdf = _pdf_with_cover(tmp_path)
    assert main(["run", str(pdf), "--issue-date", DATE, "--vault", str(env["vault"]),
                 "--work-dir", str(env["work"]), "--min-chars", "0"], client=FakeClient()) == 0
    assert "skipped page 1 (no text layer)" in capsys.readouterr().out
    assert main(["convert", str(pdf), "--issue-date", DATE, "--out-dir", str(env["work"] / "c")]) == 0
    assert "skipped page 1 (no text layer)" in capsys.readouterr().out


def test_scanned_only_pdf_exits_nonzero(env, tmp_path, capsys):
    pdf = _pdf_with_cover(tmp_path, only_scanned=True)
    assert main(["convert", str(pdf), "--issue-date", DATE, "--out-dir", str(env["work"] / "c")]) == 1
    cap = capsys.readouterr()
    assert "skipped page 1" in cap.out and "skipped page 2" in cap.out
    assert "no articles found" in cap.err
    assert main(["run", str(pdf), "--issue-date", DATE, "--vault", str(env["vault"]),
                 "--work-dir", str(env["work"])], client=FakeClient()) == 1
    assert "no articles found" in capsys.readouterr().err
    assert not env["vault"].exists()


# --- approve validation ---

def _approve_with_front(env, mutate, capsys):
    run(env, FakeClient())
    slug = "tea-and-sympathy"
    note = env["vault"] / DATE / f"{slug}.md"
    note.write_text(mutate(note.read_text(encoding="utf-8")), encoding="utf-8")
    rc = approve(env, f"{DATE}/{slug}")
    return rc, capsys.readouterr().err


@pytest.mark.parametrize("mutate,needle", [
    (lambda t: t.replace("title: Tea and sympathy\n", "title: ''\n"), "'title'"),
    (lambda t: t.replace("section: BRITAIN\n", ""), "'section'"),
    (lambda t: t.replace("issue_date: '2026-11-01'", "issue_date: 2026-11-01"), "'issue_date'"),
    (lambda t: t.replace(f"id: {DATE}/tea-and-sympathy", f"id: {DATE}/other"), "does not match"),
    (lambda t: t.replace("section: BRITAIN\n", "section: [unclosed\n"), "valid YAML"),
    (lambda t: t.split("---\n", 2)[2], "front matter"),
])
def test_approve_rejects_bad_front_matter_and_copies_nothing(env, capsys, mutate, needle):
    rc, err = _approve_with_front(env, mutate, capsys)
    assert rc == 1 and needle in err and "error:" in err
    assert not (env["repo"] / "content").exists()


def test_approve_accepts_valid_front_matter(env, capsys):
    rc, err = _approve_with_front(env, lambda t: t, capsys)
    assert rc == 0 and err == ""


# --- misc ---

def test_unexpected_exception_prints_clean_error(env, monkeypatch, capsys):
    import scripts.cli as cli

    def boom(*a, **k):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(cli, "convert_pdf", boom)
    assert main(["convert", str(env["pdf"]), "--issue-date", DATE,
                 "--out-dir", str(env["work"])]) == 1
    err = capsys.readouterr().err
    assert err.startswith("error: RuntimeError: kaboom") and "Traceback" not in err


def test_config_default_is_resolved_against_repo_root():
    from scripts.cli import REPO_ROOT, build_parser
    args = build_parser().parse_args(["run", "x.pdf", "--issue-date", DATE])
    assert args.config == REPO_ROOT / "config" / "ai.yaml" and args.config.is_absolute()


def test_embed_pattern_excludes_drive_relative_names():
    from scripts.cli import _EMBED
    assert _EMBED.findall("![[attachments/ok.png]] ![[attachments/C:evil.png]]") == ["ok.png"]


def test_image_extraction_failure_is_skipped_and_reported(env, monkeypatch, capsys):
    import pymupdf
    real = pymupdf.Pixmap

    def flaky(*a, **k):
        if len(a) == 2 and isinstance(a[0], pymupdf.Document):
            raise RuntimeError("bad image")
        return real(*a, **k)

    monkeypatch.setattr(pymupdf, "Pixmap", flaky)
    out = env["work"] / "c"
    assert main(["convert", str(env["pdf"]), "--issue-date", DATE, "--out-dir", str(out)]) == 0
    cap = capsys.readouterr()
    assert "skipped image" in cap.err and "bad image" in cap.err
    assert not list(out.rglob("*.png"))


# ---- run --from-dir (series folders written by `issue`) ----

def _series_dir(tmp_path, date=DATE, with_series_img=True, with_fallback_img=False, fm_date=None):
    issue = tmp_path / "issues" / date
    sdir = issue / "series" / "world"
    (sdir / "attachments").mkdir(parents=True)
    (issue / "articles" / "attachments").mkdir(parents=True)
    img = f"{date}_one-p1-1.png"
    if with_series_img:
        (sdir / "attachments" / img).write_bytes(b"PNG-bytes")
    if with_fallback_img:
        (issue / "articles" / "attachments" / img).write_bytes(b"PNG-bytes")
    for slug, body in (("one", f"Body one. ![](attachments/{img})\n"), ("two", "Body two.\n")):
        fm = (f"---\ntitle: Title {slug}\nsection: WORLD\nissue_date: '{fm_date or date}'\n"
              f"id: {date}/{slug}\nsource: x.pdf\n---\n\n")
        (sdir / f"{slug}.md").write_text(fm + body, encoding="utf-8")
    return sdir


def run_dir(tmp_path, sdir, client, *extra, date=DATE):
    return main(["run", "--from-dir", str(sdir), "--issue-date", date, "--vault",
                 str(tmp_path / "vault"), "--min-chars", "0", *extra], client=client)


def snapshot(root):
    return {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_run_from_dir_writes_vault_notes(tmp_path):
    sdir = _series_dir(tmp_path)
    before = snapshot(tmp_path / "issues")
    client = FakeClient()
    assert run_dir(tmp_path, sdir, client) == 0
    out = tmp_path / "vault" / DATE
    assert sorted(p.name for p in out.glob("*.md")) == ["one.md", "two.md"]
    assert (out / "one.analysis.json").is_file()
    assert "## Takeaways" in (out / "one.md").read_text(encoding="utf-8")
    assert client.calls == 2
    assert snapshot(tmp_path / "issues") == before  # nothing written under issues/


def test_from_dir_and_pdf_are_mutually_exclusive(tmp_path, env):
    sdir = _series_dir(tmp_path)
    with pytest.raises(SystemExit) as both:
        main(["run", str(env["pdf"]), "--from-dir", str(sdir), "--issue-date", DATE])
    assert both.value.code == 2
    with pytest.raises(SystemExit) as neither:
        main(["run", "--issue-date", DATE])
    assert neither.value.code == 2


def test_from_dir_missing_folder_clear_error(tmp_path, capsys):
    assert run_dir(tmp_path, tmp_path / "nope", FakeClient()) == 1
    assert "not found" in capsys.readouterr().err


def test_from_dir_copies_referenced_images(tmp_path):
    sdir = _series_dir(tmp_path)
    assert run_dir(tmp_path, sdir, FakeClient()) == 0
    name = f"{DATE}_one-p1-1.png"
    assert (tmp_path / "vault" / "attachments" / name).read_bytes() == b"PNG-bytes"
    assert "## Original Text" not in (tmp_path / "vault" / DATE / "one.md").read_text(encoding="utf-8")


def test_from_dir_image_falls_back_to_articles_attachments(tmp_path):
    sdir = _series_dir(tmp_path, with_series_img=False, with_fallback_img=True)
    assert run_dir(tmp_path, sdir, FakeClient()) == 0
    assert (tmp_path / "vault" / "attachments" / f"{DATE}_one-p1-1.png").is_file()


def test_from_dir_missing_image_fails_that_article(tmp_path, capsys):
    sdir = _series_dir(tmp_path, with_series_img=False)
    assert run_dir(tmp_path, sdir, FakeClient()) == 1
    err = capsys.readouterr().err
    assert "one" in err and "image" in err
    assert not (tmp_path / "vault" / DATE / "one.md").exists()
    assert (tmp_path / "vault" / DATE / "two.md").is_file()


def test_from_dir_issue_date_mismatch_fails(tmp_path, capsys):
    sdir = _series_dir(tmp_path, fm_date="2026-10-01")
    assert run_dir(tmp_path, sdir, FakeClient()) == 1
    assert "issue_date" in capsys.readouterr().err
    assert not (tmp_path / "vault" / DATE).exists()


def test_from_dir_rerun_idempotent(tmp_path):
    sdir = _series_dir(tmp_path)
    client = FakeClient()
    assert run_dir(tmp_path, sdir, client) == 0
    first = snapshot(tmp_path / "vault")
    assert run_dir(tmp_path, sdir, client) == 0
    assert client.calls == 2  # cache reused from the vault
    assert snapshot(tmp_path / "vault") == first
