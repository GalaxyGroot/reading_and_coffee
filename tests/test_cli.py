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
                 "--work-dir", str(env["work"]), *extra], client=client)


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
    assert "## Takeaways" in note and "LEFTONE" in note
    assert (env["vault"] / DATE / "tea-and-sympathy.analysis.json").is_file()
    atts = list((env["vault"] / "attachments").glob("*.png"))
    assert atts and all(f"![[attachments/{a.name}]]" in
                        "".join(p.read_text(encoding="utf-8") for p in notes(env)) for a in atts)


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
    assert not (target / "attachments").exists()  # this article embeds no images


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
                 "--work-dir", str(env["work"])], client=FakeClient()) == 0
    embeds = []
    for d in (DATE, "2026-11-08"):
        t = (env["vault"] / d / "dragons-and-data.md").read_text(encoding="utf-8")
        embeds.append(re.findall(r"!\[\[attachments/([^\]]+)\]\]", t))
    assert embeds[0] and embeds[1] and not set(embeds[0]) & set(embeds[1])
    a, b = (env["vault"] / "attachments" / embeds[0][0], env["vault"] / "attachments" / embeds[1][0])
    assert a.read_bytes() != b.read_bytes()
    # each file still holds its own issue's bytes
    assert a.read_bytes() == (env["work"] / DATE / "attachments" / embeds[0][0]).read_bytes()
    assert b.read_bytes() == (env["work"] / "2026-11-08" / "attachments" / embeds[1][0]).read_bytes()


def test_image_name_collision_with_different_bytes_errors(env, capsys):
    assert run(env, FakeClient()) == 0
    img = next((env["vault"] / "attachments").glob("*.png"))
    img.write_bytes(b"different")
    (env["vault"] / DATE / "dragons-and-data.md").unlink()
    assert run(env, FakeClient()) != 0
    assert img.read_bytes() == b"different"
    assert "differ" in capsys.readouterr().err
    assert not (env["vault"] / DATE / "dragons-and-data.md").exists()
    assert run(env, FakeClient(), "--force") == 0
    assert img.read_bytes() != b"different"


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
    assert "[[" not in text and "## Original Text" in text and "## Questions" in text
    assert vnote.read_bytes() == before


def test_render_rejects_unknown_scene_and_bad_id(env, capsys):
    run(env, FakeClient())
    with pytest.raises(SystemExit) as e:  # argparse refuses scenes other than wechat/zsxq
        main(["render", f"{DATE}/dragons-and-data", "--scene", "vault", "--vault", str(env["vault"])])
    assert e.value.code == 2
    assert main(["render", "../x", "--scene", "wechat", "--vault", str(env["vault"])]) == 1
    assert main(["render", f"{DATE}/nope", "--scene", "wechat", "--vault", str(env["vault"])]) == 1
