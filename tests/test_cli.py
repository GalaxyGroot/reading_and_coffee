import json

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
    assert json.loads((target / "analysis.json").read_text(encoding="utf-8")) == GOOD
    # the image-only page belongs to the last article, so just check consistency
    for img in (target / "attachments").glob("*") if (target / "attachments").exists() else []:
        assert img.is_file()


def test_approve_copies_referenced_images(env):
    run(env, FakeClient())
    slug = "dragons-and-data"
    note = env["vault"] / DATE / f"{slug}.md"
    text = note.read_text(encoding="utf-8")
    assert "![[attachments/" in text
    assert approve(env, f"{DATE}/{slug}") == 0
    target = env["repo"] / "content" / DATE / slug
    imgs = list((target / "attachments").glob("*.png"))
    assert imgs and f"![[attachments/{imgs[0].name}]]" in (target / "index.md").read_text(encoding="utf-8")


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
