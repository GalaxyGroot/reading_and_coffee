import pytest
import yaml

from scripts.render import render_note

FM = {"title": "Tea and sympathy", "section": "Britain", "issue_date": "2026-11-01",
      "id": "2026-11-01/tea-and-sympathy", "source": "issue.pdf"}
ARTICLE = ("---\ntitle: Tea and sympathy\n---\n\nFirst paragraph.\n\nSecond paragraph.\n\n"
           "![](attachments/tea-p1-1.png)\n")
ANALYSIS = {
    "takeaways": ["T one", "T two", "T three"],
    "key_points": ["K one"],
    "background": ["B one"],
    "mind_tree": {"label": "Root", "children": [
        {"label": "A", "children": [{"label": "A1", "children": []}]},
        {"label": "B", "children": []}]},
    "questions": ["Q one?"],
}


def _split(note):
    assert note.startswith("---\n")
    _, fm, body = note.split("---\n", 2)
    return yaml.safe_load(fm), body


def test_sections_in_order():
    _, body = _split(render_note(ARTICLE, FM, ANALYSIS))
    heads = [l for l in body.splitlines() if l.startswith("## ")]
    assert heads == ["## Takeaways", "## Key Points", "## Background", "## Original Text",
                     "## Mind Tree", "## Questions"]
    assert "First paragraph." in body and "title: Tea" not in body


def test_mind_tree_nested_bullets():
    _, body = _split(render_note(ARTICLE, FM, ANALYSIS))
    assert "- Root\n  - A\n    - A1\n  - B\n" in body


def test_special_characters_in_title_escaped_in_front_matter():
    title = 'He said: "Yes" - it\'s #1 \u201c\u7ecf\u6d4e\u201d'
    fm, _ = _split(render_note(ARTICLE, {**FM, "title": title}, ANALYSIS))
    assert fm["title"] == title and fm["id"] == FM["id"]


def test_images_point_to_attachments():
    _, body = _split(render_note(ARTICLE, FM, ANALYSIS))
    assert "![[attachments/tea-p1-1.png]]" in body
    assert "![](" not in body


def test_analysis_strings_cannot_break_structure():
    a = {**ANALYSIS, "takeaways": ["line one\n## Injected\nline two", "# lead", "x"]}
    _, body = _split(render_note(ARTICLE, FM, a))
    assert not any(l.startswith("## Injected") for l in body.splitlines())
    assert "- line one ## Injected line two\n" in body
    assert "- \\# lead\n" in body
    assert [l for l in body.splitlines() if l.startswith("## ")].count("## Takeaways") == 1


def test_unknown_scene_raises():
    with pytest.raises(ValueError):
        render_note(ARTICLE, FM, ANALYSIS, scene="wechat")


def test_wechat_scene_has_no_obsidian_wikilinks():
    note = render_note(ARTICLE, FM, ANALYSIS, scene="wechat")
    assert "[[" not in note and "![[" not in note
    assert "- Root\n  - A\n    - A1\n  - B\n" in note


def test_wechat_images_are_standard_markdown():
    _, body = _split(render_note(ARTICLE, FM, ANALYSIS, scene="wechat"))
    assert "![](attachments/tea-p1-1.png)" in body


def test_zsxq_scene_has_all_sections():
    note = render_note(ARTICLE, FM, ANALYSIS, scene="zsxq")
    _, body = _split(note)
    heads = [l for l in body.splitlines() if l.startswith("## ")]
    assert heads == ["## Takeaways", "## Key Points", "## Background", "## Original Text",
                     "## Mind Tree", "## Questions"]
    assert "[[" not in note and "![](attachments/tea-p1-1.png)" in body


def test_unknown_scene_raises():
    with pytest.raises(ValueError):
        render_note(ARTICLE, FM, ANALYSIS, scene="twitter")


@pytest.mark.parametrize("scene", ["vault", "wechat", "zsxq"])
def test_original_text_unchanged_in_all_scenes(scene):
    _, body = _split(render_note(ARTICLE, FM, ANALYSIS, scene=scene))
    orig = body.split("## Original Text\n\n", 1)[1].split("\n\n## Mind Tree", 1)[0]
    assert orig.startswith("First paragraph.\n\nSecond paragraph.\n\n")


@pytest.mark.parametrize("scene", ["wechat", "zsxq"])
def test_scenes_escape_analysis_strings(scene):
    a = {**ANALYSIS, "takeaways": ["x\n## Injected\ny", "# lead", "z"]}
    _, body = _split(render_note(ARTICLE, FM, a, scene=scene))
    assert not any(l.startswith("## Injected") for l in body.splitlines())
    assert "- \# lead\n" in body
