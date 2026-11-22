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
    (tmp_path / "series.yaml").write_text(SERIES, encoding="utf-8")
    for slug, title in (("business", "Business"), ("politics", "Politics"), ("other", "Other")):
        img = f"{DATE}_{slug}-mindtree.png"
        (vault / "attachments" / img).write_bytes(b"png")
        (vault / DATE / f"{slug}.md").write_text(note(slug, title, img), encoding="utf-8")
        (vault / DATE / f"{slug}.analysis.json").write_text(json.dumps({"takeaways": ["t"]}), encoding="utf-8")
        (vault / DATE / f"{slug}.wechat.md").write_text("derived file", encoding="utf-8")
    return {"vault": vault, "repo": repo, "series": tmp_path / "series.yaml"}


def run(env, date=DATE):
    return main(["headlines", date, "--vault", str(env["vault"]), "--repo", str(env["repo"]),
                 "--series", str(env["series"])])


def test_combines_series_notes_in_series_order(env):
    assert run(env) == 0
    text = (env["repo"] / "content" / DATE / "headlines.md").read_text(encoding="utf-8")
    assert text.index("## Politics") < text.index("## Business")  # titles order, not file order
    assert "## Other" not in text  # not in the series
    assert "derived file" not in text
    assert "### Takeaways" in text and "### Key Points" in text  # demoted one level
    assert "![](attachments/2026-11-14_politics-mindtree.png)" in text
    assert "![[" not in text
    assert "articles:\n- 2026-11-14/politics\n- 2026-11-14/business" in text
    for slug in ("politics", "business"):
        assert (env["repo"] / "content" / DATE / "attachments" / f"{DATE}_{slug}-mindtree.png").is_file()
    assert not (env["repo"] / "content" / DATE / "attachments" / f"{DATE}_other-mindtree.png").exists()


def test_rerun_overwrites_and_drops_stale_images(env):
    assert run(env) == 0
    stale = env["repo"] / "content" / DATE / "attachments" / "old.png"
    stale.write_bytes(b"x")
    (env["vault"] / DATE / "politics.md").write_text(note("politics", "Politics"), encoding="utf-8")
    assert run(env) == 0
    assert not stale.exists()
    assert "attachments/2026-11-14_politics-mindtree.png" not in (
        env["repo"] / "content" / DATE / "headlines.md").read_text(encoding="utf-8")


def test_headings_in_code_fences_are_not_demoted(env):
    body = "## Takeaways\n\n```\n# not a heading\n```\n"
    (env["vault"] / DATE / "politics.md").write_text(
        note("politics", "Politics").split("## Takeaways")[0] + body, encoding="utf-8")
    assert run(env) == 0
    text = (env["repo"] / "content" / DATE / "headlines.md").read_text(encoding="utf-8")
    assert "\n# not a heading\n" in text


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
    assert run(env) == 1
    assert message in capsys.readouterr().err
    assert not (env["repo"] / "content" / DATE / "headlines.md").exists()


def test_no_series_notes_is_an_error(env, capsys):
    for slug in ("politics", "business"):
        (env["vault"] / DATE / f"{slug}.md").unlink()
    assert run(env) == 1
    assert "no reviewed series notes" in capsys.readouterr().err


def test_bad_date_and_missing_folder(env, capsys):
    assert run(env, "2026-13-xx") == 1
    assert run(env, "2026-12-01") == 1
    assert "no vault folder" in capsys.readouterr().err
