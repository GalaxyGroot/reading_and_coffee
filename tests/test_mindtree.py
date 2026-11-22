import json
import re
import struct

import pytest

from scripts.cli import main
from scripts.mindtree import (assign_colors, leaf_nodes, mindtree_filename, node_boxes,
                              render_mindtree, tint, wrap_label)
from scripts.render import render_note, scene_from_note
from tests.test_cli import DATE, GOOD, FakeClient, approve, env, run  # noqa: F401

LONG = ("Evidence: the first talks in nine months ended with no breakthrough, apart from agreed "
        "prisoner swaps, which observers called a minor result and not a sign of real progress ") * 2
TREE = {"label": "Thesis: " + LONG, "children": [
    {"label": f"Claim {i}: " + LONG[:100], "children": [
        {"label": "Evidence: " + LONG[:140], "children": [
            {"label": "Assumption: " + LONG[:90], "children": []}]},
        {"label": "Evidence: short", "children": []}]} for i in range(1, 7)]}


def _size(path):
    data = path.read_bytes()
    return struct.unpack(">II", data[16:24])


def test_png_is_written_and_valid(tmp_path):
    out = render_mindtree(TREE, "Politics", tmp_path / "t.png")
    data = out.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = _size(out)
    assert w > h * 0.8
    assert len(data) > 20_000


def test_deterministic_for_same_input(tmp_path):
    a = render_mindtree(TREE, "Politics", tmp_path / "a.png").read_bytes()
    b = render_mindtree(TREE, "Politics", tmp_path / "b.png").read_bytes()
    assert a == b


def test_long_labels_wrapped_no_overflow():
    lines = wrap_label(LONG)
    assert len(lines) > 3 and all(len(l) <= 40 for l in lines)
    assert all(len(l) <= 40 for l in wrap_label("x" * 120))
    assert wrap_label("") == [""]


def test_branch_colors_inherited():
    colors = assign_colors(TREE)
    seen = []
    for branch in TREE["children"]:
        stack, found = [branch], set()
        while stack:
            n = stack.pop()
            found.add(colors[id(n)])
            stack += n["children"]
        assert len(found) == 1
        seen.append(found.pop())
    assert len(set(seen)) == len(seen) == 6


def test_single_node_tree_ok(tmp_path):
    out = render_mindtree({"label": "Only", "children": []}, "Only", tmp_path / "s.png")
    assert out.read_bytes()[:4] == b"\x89PNG"


def test_filename_format():
    assert mindtree_filename("2026-11-14", "politics") == "2026-11-14_politics-mindtree.png"


ART = "---\ntitle: T\n---\n\nBody.\n"
FM = {"title": "T", "section": "S", "issue_date": "2026-11-01", "id": "2026-11-01/t"}
NAME = "2026-11-01_t-mindtree.png"


def _mind_section(note):
    return note.split("## Mind Tree\n", 1)[1].split("\n## Questions", 1)[0]


def test_render_note_embeds_only_the_image():
    vault = _mind_section(render_note(ART, FM, GOOD, "vault", mindtree_image=NAME))
    assert vault.strip() == f"![[attachments/{NAME}]]"
    for scene in ("wechat", "zsxq"):
        sec = _mind_section(render_note(ART, FM, GOOD, scene, mindtree_image=NAME))
        assert sec.strip() == f"![](attachments/{NAME})"
    assert "mindtree" not in render_note(ART, FM, GOOD, "vault")


def test_scene_from_note_with_and_without_image():
    with_img = render_note(ART, FM, GOOD, "vault", mindtree_image=NAME)
    assert f"![](attachments/{NAME})" in scene_from_note(with_img, "wechat")
    assert "[[" not in scene_from_note(with_img, "zsxq")
    assert "mindtree" not in scene_from_note(render_note(ART, FM, GOOD, "vault"), "wechat")


def _pngs(env):
    return sorted((env["vault"] / "attachments").glob("*-mindtree.png"))


def test_run_writes_mindtree_png_to_vault_attachments(env):
    assert run(env, FakeClient()) == 0
    pngs = _pngs(env)
    assert [p.name for p in pngs] == [f"{DATE}_dragons-and-data-mindtree.png",
                                      f"{DATE}_tea-and-sympathy-mindtree.png"]
    assert all(p.read_bytes()[:4] == b"\x89PNG" for p in pngs)
    note = (env["vault"] / DATE / "tea-and-sympathy.md").read_text(encoding="utf-8")
    sec = _mind_section(note)
    assert sec.strip() == f"![[attachments/{DATE}_tea-and-sympathy-mindtree.png]]"


def test_rerun_does_not_rewrite_identical_png(env):
    run(env, FakeClient())
    png = _pngs(env)[0]
    import os
    os.utime(png, ns=(1_000_000_000, 1_000_000_000))
    assert run(env, FakeClient(), "--overwrite-notes") == 0
    assert png.stat().st_mtime_ns == 1_000_000_000


def test_kept_note_still_gets_png_and_hint(env, capsys):
    run(env, FakeClient())
    for p in _pngs(env):
        p.unlink()
    note = env["vault"] / DATE / "tea-and-sympathy.md"
    note.write_text("REVIEWED", encoding="utf-8")
    capsys.readouterr()
    assert run(env, FakeClient()) == 0
    out = capsys.readouterr().out
    assert note.read_text(encoding="utf-8") == "REVIEWED"
    assert len(_pngs(env)) == 2
    assert out.count("mind tree") == 1 and "--overwrite-notes" in out.split("mind tree")[1]


def test_render_failure_warns_and_run_continues(env, monkeypatch, capsys):
    import scripts.cli as cli

    def boom(tree, title, out):
        raise RuntimeError("no font")
    monkeypatch.setattr(cli, "render_mindtree", boom)
    assert run(env, FakeClient()) == 0
    cap = capsys.readouterr()
    assert "warning" in cap.err and "tea-and-sympathy" in cap.err
    assert not _pngs(env)
    assert "mindtree" not in (env["vault"] / DATE / "tea-and-sympathy.md").read_text(encoding="utf-8")


def test_different_png_bytes_kept_with_warning_without_overwrite(env, capsys):
    run(env, FakeClient())
    png = _pngs(env)[0]
    png.write_bytes(b"other")
    assert run(env, FakeClient()) == 0
    assert png.read_bytes() == b"other"
    assert "mind tree PNG differs" in capsys.readouterr().err
    assert run(env, FakeClient(), "--overwrite-notes") == 0
    assert png.read_bytes()[:4] == b"\x89PNG"


def test_approve_copies_mindtree_png_and_keeps_embed(env):
    run(env, FakeClient())
    slug = "tea-and-sympathy"
    assert approve(env, f"{DATE}/{slug}") == 0
    target = env["repo"] / "content" / DATE / slug
    name = f"{DATE}_{slug}-mindtree.png"
    assert (target / "attachments" / name).read_bytes() == \
        (env["vault"] / "attachments" / name).read_bytes()
    assert f"![[attachments/{name}]]" in (target / "index.md").read_text(encoding="utf-8")


def test_dollar_signs_not_parsed_as_math(tmp_path):
    a = render_mindtree({"label": "Cost $1.4trn-$1.5trn", "children": []}, "", tmp_path / "a.png")
    b = render_mindtree({"label": "Cost 1.4trn-1.5trn", "children": []}, "", tmp_path / "b.png")
    assert _size(a)[0] - _size(b)[0] in range(0, 60)  # '$' widens the box by ~2 glyphs, no mathtext


def test_leaf_nodes_are_exactly_the_childless_nodes_in_drawing_order():
    leaves = leaf_nodes(TREE)
    assert all(not n["children"] for n in leaves)
    assert len(leaves) == 12
    assert [n["label"] for n in leaves[:2]] == ["Assumption: " + LONG[:90], "Evidence: short"]
    assert leaf_nodes({"label": "x", "children": [{"label": "a", "children": []}]})[0]["label"] == "a"


def _count(node):
    return 1 + sum(_count(c) for c in node["children"])


def test_every_non_root_node_is_boxed():
    boxes = node_boxes(TREE, "Politics")
    assert len(boxes) == _count(TREE) - 1 == 6 * 4
    assert all(w > 0 and h > 0 for _, _, w, h in boxes)
    single = {"label": "R", "children": [{"label": "A", "children": [{"label": "a1", "children": []}]}]}
    assert len(node_boxes(single, "R")) == 2
    assert node_boxes({"label": "Only", "children": []}, "Only") == []


def test_boxes_do_not_overlap_or_clip():
    boxes = node_boxes(TREE, "Politics")
    for i, (x, y, w, h) in enumerate(boxes):
        assert x >= 0 and y >= 0
        for x2, y2, w2, h2 in boxes[i + 1:]:
            assert x + w <= x2 or x2 + w2 <= x or y + h <= y2 or y2 + h2 <= y


def test_deterministic_boxes():
    assert node_boxes(TREE, "Politics") == node_boxes(TREE, "Politics")


def test_fill_tint_gets_lighter_with_depth_and_stays_light():
    from scripts.mindtree import BOX_TINT, DEPTH_TINT
    assert DEPTH_TINT[1] < DEPTH_TINT[2] < BOX_TINT
    for share in (DEPTH_TINT[1], DEPTH_TINT[2], BOX_TINT):
        r, g, b = (int(tint("#e53935", share)[i:i + 2], 16) for i in (1, 3, 5))
        assert min(r, g, b) > 120 and (r + g + b) / 3 > 150  # dark text stays readable
