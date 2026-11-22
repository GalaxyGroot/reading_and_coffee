import pytest
import yaml

from scripts.render import render_note, scene_from_note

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


SECTIONS = ["## Takeaways", "## Key Points", "## Background", "## Mind Tree", "## Questions"]
IMG = "2026-11-01_tea-mindtree.png"
IMAGE_LINE = {"vault": f"![[attachments/{IMG}]]", "wechat": f"![](attachments/{IMG})",
              "zsxq": f"![](attachments/{IMG})"}


def _heads(body):
    return [l for l in body.splitlines() if l.startswith("## ")]


def test_sections_in_order():
    _, body = _split(render_note(ARTICLE, FM, ANALYSIS, mindtree_image=IMG))
    assert _heads(body) == SECTIONS
    assert "title: Tea" not in body


@pytest.mark.parametrize("scene", ["vault", "wechat", "zsxq"])
def test_note_has_no_original_text_section(scene):
    note = render_note(ARTICLE, FM, ANALYSIS, scene=scene, mindtree_image=IMG)
    assert "Original Text" not in note
    assert "First paragraph." not in note and "Second paragraph." not in note
    assert "tea-p1-1.png" not in note


@pytest.mark.parametrize("scene", ["vault", "wechat", "zsxq"])
def test_mind_tree_section_is_image_only(scene):
    note = render_note(ARTICLE, FM, ANALYSIS, scene=scene, mindtree_image=IMG)
    sec = note.split("## Mind Tree\n", 1)[1].split("## Questions", 1)[0]
    assert sec.strip() == IMAGE_LINE[scene]
    assert "- " not in sec
    assert "- Root" not in note and "- A1" not in note


@pytest.mark.parametrize("scene", ["vault", "wechat", "zsxq"])
def test_mind_tree_section_omitted_without_png(scene):
    note = render_note(ARTICLE, FM, ANALYSIS, scene=scene)
    assert "Mind Tree" not in note and "mindtree" not in note
    _, body = _split(note)
    assert _heads(body) == ["## Takeaways", "## Key Points", "## Background", "## Questions"]
    assert "\n\n\n" not in body


def test_scene_from_note_new_format_and_old_format():
    new = render_note(ARTICLE, FM, ANALYSIS, scene="vault", mindtree_image=IMG)
    out = scene_from_note(new, "wechat")
    assert f"![](attachments/{IMG})" in out and "[[" not in out and "Original Text" not in out
    old = new.replace("## Mind Tree\n", "## Original Text\n\nSee [[x|label]] ![[attachments/a.png]]\n\n"
                      "## Mind Tree\n\n- Root\n  - A\n\n", 1)
    for scene in ("wechat", "zsxq"):
        out = scene_from_note(old, scene)
        assert "[[" not in out and "## Original Text" in out and "See label ![](attachments/a.png)" in out
        assert "- Root\n  - A\n" in out


def test_special_characters_in_title_escaped_in_front_matter():
    title = 'He said: "Yes" - it\'s #1 \u201c\u7ecf\u6d4e\u201d'
    fm, _ = _split(render_note(ARTICLE, {**FM, "title": title}, ANALYSIS))
    assert fm["title"] == title and fm["id"] == FM["id"]


def test_images_point_to_attachments():
    _, body = _split(render_note(ARTICLE, FM, ANALYSIS, mindtree_image=IMG))
    assert f"![[attachments/{IMG}]]" in body
    assert "![](" not in body


def test_analysis_strings_cannot_break_structure():
    a = {**ANALYSIS, "takeaways": ["line one\n## Injected\nline two", "# lead", "x"]}
    _, body = _split(render_note(ARTICLE, FM, a))
    assert not any(l.startswith("## Injected") for l in body.splitlines())
    assert "- line one ## Injected line two\n" in body
    assert "- \\# lead\n" in body
    assert [l for l in body.splitlines() if l.startswith("## ")].count("## Takeaways") == 1


def test_wechat_scene_has_no_obsidian_wikilinks():
    note = render_note(ARTICLE, FM, ANALYSIS, scene="wechat", mindtree_image=IMG)
    assert "[[" not in note and "![[" not in note


def test_wechat_images_are_standard_markdown():
    _, body = _split(render_note(ARTICLE, FM, ANALYSIS, scene="wechat", mindtree_image=IMG))
    assert f"![](attachments/{IMG})" in body


def test_zsxq_scene_has_all_sections():
    note = render_note(ARTICLE, FM, ANALYSIS, scene="zsxq", mindtree_image=IMG)
    _, body = _split(note)
    assert _heads(body) == SECTIONS
    assert "[[" not in note and f"![](attachments/{IMG})" in body


def test_unknown_scene_raises():
    with pytest.raises(ValueError):
        render_note(ARTICLE, FM, ANALYSIS, scene="twitter")


@pytest.mark.parametrize("scene", ["wechat", "zsxq"])
def test_scenes_escape_analysis_strings(scene):
    a = {**ANALYSIS, "takeaways": ["x\n## Injected\ny", "# lead", "z"]}
    _, body = _split(render_note(ARTICLE, FM, a, scene=scene))
    assert not any(l.startswith("## Injected") for l in body.splitlines())
    assert "- \\# lead\n" in body


@pytest.mark.parametrize("scene", ["wechat", "zsxq"])
def test_wikilinks_in_analysis_flattened(scene):
    a = {**ANALYSIS, "takeaways": ["see [[x]]", "[[x|label]]", "z"],
         "mind_tree": {"label": "[[Root]]", "children": []}}
    note = render_note(ARTICLE, FM, a, scene=scene)
    assert "[[" not in note
    assert "- see x\n" in note and "- label\n" in note


def test_vault_scene_escapes_wikilinks_in_analysis():
    a = {**ANALYSIS, "takeaways": ["see [[x]]", "b", "c"]}
    note = render_note(ARTICLE, FM, a, scene="vault")
    assert "- see \\[\\[x\\]\\]\n" in note


def test_empty_inline_renders_no_lone_backslash():
    from scripts.render import _inline
    assert _inline("") == "" and _inline("   ") == ""
    assert _inline("# x") == "\\# x" and _inline("> q") == "\\> q"
