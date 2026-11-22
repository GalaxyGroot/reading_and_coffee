import json

import pytest

from scripts.cli import main

DATE = "2026-11-14"
SERIES = """series:
  - slug: the-world-this-week
    name: The world this week
    titles: ["Politics", "Business"]
    exclude_titles: ["KAL's cartoon"]
"""


def note(slug, title, image=None):
    body = "## Takeaways\n\n- t1\n\n## Key Points\n\n- k1\n"
    if image:
        body += f"\n## Mind Tree\n\n![[attachments/{image}]]\n"
    return (f"---\ntitle: {title}\nsection: The world this week\nissue_date: '{DATE}'\n"
            f"id: {DATE}/{slug}\n---\n\n{body}")


@pytest.fixture
def env(tmp_path):
    vault, repo = tmp_path / "vault", tmp_path / "repo"
    (vault / DATE).mkdir(parents=True)
    (vault / "attachments").mkdir()
    (repo / "issues" / DATE).mkdir(parents=True)
    (tmp_path / "series.yaml").write_text(SERIES, encoding="utf-8")
    for slug, title in (("business", "Business"), ("politics", "Politics"), ("other", "Other")):
        img = f"{DATE}_{slug}-mindtree.png"
        (vault / "attachments" / img).write_bytes(b"png")
        (vault / DATE / f"{slug}.md").write_text(note(slug, title, img), encoding="utf-8")
        (vault / DATE / f"{slug}.analysis.json").write_text(json.dumps({"takeaways": ["t"]}), encoding="utf-8")
        (vault / DATE / f"{slug}.wechat.md").write_text("derived file", encoding="utf-8")
    return {"vault": vault, "repo": repo, "series": tmp_path / "series.yaml"}


def run(env, *extra, date=DATE):
    return main(["headlines", date, "--vault", str(env["vault"]), "--repo", str(env["repo"]),
                 "--series", str(env["series"]), *extra])


def out_file(env):
    return env["repo"] / "issues" / DATE / "headlines.md"


def answers(monkeypatch, *texts):
    it = iter(texts)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(it))


def test_asks_lists_candidates_and_writes_into_the_issue_folder(env, monkeypatch, capsys):
    answers(monkeypatch, "1,2", "y")
    assert run(env) == 0
    listing = capsys.readouterr().out
    assert "The world this week" in listing and "1. Politics" in listing and "2. Business" in listing
    assert "Other" not in listing  # not in the series
    text = out_file(env).read_text(encoding="utf-8")
    assert text.index("## Politics") < text.index("## Business")  # series titles order, not file order
    assert "### Takeaways" in text and "### Key Points" in text  # demoted one level
    assert "![](headlines_images/2026-11-14_politics-mindtree.png)" in text and "![[" not in text
    assert "articles:\n- 2026-11-14/politics\n- 2026-11-14/business" in text
    imgs = env["repo"] / "issues" / DATE / "headlines_images"
    assert sorted(p.name for p in imgs.iterdir()) == [f"{DATE}_business-mindtree.png", f"{DATE}_politics-mindtree.png"]
    assert not (env["repo"] / "content").exists()


def test_pick_one_article(env, monkeypatch):
    answers(monkeypatch, "2", "y")  # 2 = Business
    assert run(env) == 0
    text = out_file(env).read_text(encoding="utf-8")
    assert "## Business" in text and "## Politics" not in text
    assert not (env["repo"] / "issues" / DATE / "headlines_images" / f"{DATE}_politics-mindtree.png").exists()


def test_enter_means_all_and_bad_answers_are_asked_again(env, monkeypatch, capsys):
    answers(monkeypatch, "9", "x", "", "y")
    assert run(env) == 0
    assert "outside 1-2" in capsys.readouterr().out
    assert "## Politics" in out_file(env).read_text(encoding="utf-8")


def test_three_bad_answers_cancel(env, monkeypatch, capsys):
    answers(monkeypatch, "9", "9", "9")
    assert run(env) == 1
    assert not out_file(env).exists()


@pytest.mark.parametrize("first,second", [("q", None), ("all", "n"), ("all", "")])
def test_quit_or_decline_writes_nothing(env, monkeypatch, first, second):
    answers(monkeypatch, *(a for a in (first, second) if a is not None))
    assert run(env) == 1
    assert not out_file(env).exists()


def test_pick_and_yes_skip_the_questions(env, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": pytest.fail("must not ask"))
    assert run(env, "--pick", "all", "--yes") == 0
    assert out_file(env).is_file()


def test_no_input_available_is_a_clear_error(env, monkeypatch, capsys):
    def eof(prompt=""):
        raise EOFError
    monkeypatch.setattr("builtins.input", eof)
    assert run(env) == 1
    assert "--pick" in capsys.readouterr().err


def test_rerun_overwrites_and_drops_stale_images(env):
    assert run(env, "--pick", "all", "--yes") == 0
    stale = env["repo"] / "issues" / DATE / "headlines_images" / "old.png"
    stale.write_bytes(b"x")
    assert run(env, "--pick", "1", "--yes") == 0
    assert not stale.exists()
    assert "## Business" not in out_file(env).read_text(encoding="utf-8")


def test_headings_in_code_fences_are_not_demoted(env):
    body = "## Takeaways\n\n```\n# not a heading\n```\n"
    (env["vault"] / DATE / "politics.md").write_text(
        note("politics", "Politics").split("## Takeaways")[0] + body, encoding="utf-8")
    assert run(env, "--pick", "all", "--yes") == 0
    assert "\n# not a heading\n" in out_file(env).read_text(encoding="utf-8")


@pytest.mark.parametrize("breakage,message", [
    ("analysis", "analysis JSON not found"),
    ("image", "referenced image not found"),
    ("id", "does not match"),
    ("front", "missing YAML front matter"),
])
def test_refuses_incomplete_notes(env, capsys, breakage, message):
    v = env["vault"]
    if breakage == "analysis":
        (v / DATE / "politics.analysis.json").unlink()
    elif breakage == "image":
        (v / "attachments" / f"{DATE}_politics-mindtree.png").unlink()
    elif breakage == "id":
        p = v / DATE / "politics.md"
        p.write_text(p.read_text(encoding="utf-8").replace(f"id: {DATE}/politics", "id: x/y"), encoding="utf-8")
    else:
        (v / DATE / "politics.md").write_text("no front matter", encoding="utf-8")
    assert run(env, "--pick", "all", "--yes") == 1
    assert message in capsys.readouterr().err
    assert not out_file(env).exists()


def test_no_series_notes_is_an_error(env, capsys):
    for slug in ("politics", "business"):
        (env["vault"] / DATE / f"{slug}.md").unlink()
    assert run(env, "--pick", "all", "--yes") == 1
    assert "no reviewed series notes" in capsys.readouterr().err


def test_missing_vault_folder_and_missing_issue_folder(env, capsys):
    assert run(env, "--pick", "all", "--yes", date="2026-12-01") == 1
    assert "no vault folder" in capsys.readouterr().err
    import shutil
    shutil.rmtree(env["repo"] / "issues" / DATE)
    assert run(env, "--pick", "all", "--yes") == 1
    assert "issue folder not found" in capsys.readouterr().err


def test_bad_pick_value(env, capsys):
    assert run(env, "--pick", "0", "--yes") == 1
    assert "--pick" in capsys.readouterr().err


def test_cover_story_listed_in_configured_order(env, capsys):
    (env["series"]).write_text(
        SERIES + "  - slug: cover-story\n    name: Cover story\n    issues:\n"
        f"      '{DATE}':\n        - Other\n", encoding="utf-8")
    assert run(env, "--pick", "all", "--yes") == 0
    text = out_file(env).read_text(encoding="utf-8")
    assert text.index("## Politics") < text.index("## Business") < text.index("## Other")
    assert "articles:\n- 2026-11-14/politics\n- 2026-11-14/business\n- 2026-11-14/other" in text
