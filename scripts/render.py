"""Stage 3: render article Markdown plus analysis into a scene-specific note."""
from __future__ import annotations

import re
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

SCENES_DIR = Path(__file__).resolve().parent.parent / "scenes"
SCENES = {"vault": "article.md.j2", "wechat": "wechat.md.j2", "zsxq": "zsxq.md.j2"}

_ENV = Environment(loader=FileSystemLoader(SCENES_DIR), autoescape=False,
                   undefined=StrictUndefined, keep_trailing_newline=True)
_FRONT = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL)
_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?(?:\./)?(attachments/[^)>\s]+)>?\s*\)")
_EMBED = re.compile(r"!\[\[(attachments/[^\]|#]+)(?:[|#][^\]]*)?\]\]")  # also sized/aliased/heading
_WIKILINK = re.compile(r"!?\[\[([^\[\]]*)\]\]")


def _plain_links(text: str) -> str:
    """Wikilinks and non-image embeds become plain text: [[t|label]] -> label, [[t]] -> t."""
    text = _WIKILINK.sub(lambda m: m.group(1).split("|", 1)[-1], text)
    return text.replace("[[", "").replace("]]", "")


def _inline(text: str, scene: str = "vault") -> str:
    """One physical line: collapse whitespace, neutralise a leading block marker.

    Wikilink brackets are escaped in the vault scene (no live links from analysis text)
    and flattened to plain text in the other scenes.
    """
    s = " ".join(str(text).split())
    s = s.replace("[[", "\\[\\[").replace("]]", "\\]\\]") if scene == "vault" else _plain_links(s)
    return "\\" + s if s and s[0] in "#>" else s


def _tree(node: dict, scene: str, depth: int = 0) -> list[dict]:
    out = [{"depth": depth, "label": _inline(node["label"], scene)}]
    for child in node.get("children", []):
        out += _tree(child, scene, depth + 1)
    return out


def _body(article_md: str, scene: str) -> str:
    body = _FRONT.sub("", article_md, count=1).strip()
    if scene == "vault":
        return _IMAGE.sub(lambda m: f"![[{m.group(1)}]]", body)
    # Other scenes: standard Markdown image links with vault-relative paths, and any other
    # wikilink flattened to plain text. These are the only alterations to the original text.
    body = _EMBED.sub(lambda m: f"![]({m.group(1)})", body)
    return _plain_links(_IMAGE.sub(lambda m: f"![]({m.group(1)})", body))


def render_note(article_md: str, front_matter: dict, analysis: dict, scene: str = "vault",
                mindtree_image: str | None = None) -> str:
    if scene not in SCENES:
        raise ValueError(f"unknown scene {scene!r}; valid: {sorted(SCENES)}")
    lines = lambda key: [_inline(t, scene) for t in analysis[key]]  # noqa: E731
    return _ENV.get_template(SCENES[scene]).render(
        front_matter_yaml=yaml.safe_dump(front_matter, allow_unicode=True, sort_keys=False),
        takeaways=lines("takeaways"), key_points=lines("key_points"),
        background=lines("background"), questions=lines("questions"),
        mind_tree=_tree(analysis["mind_tree"], scene), mindtree_image=mindtree_image,
        body=_body(article_md, scene))


def scene_from_note(note_md: str, scene: str) -> str:
    """Turn a reviewed vault note into its wechat/zsxq file, keeping every edit in it.

    Only links change: image embeds become standard image links, other wikilinks become plain
    text, and no `[[` or `]]` survives anywhere (front matter included).
    """
    if scene not in SCENES or scene == "vault":
        raise ValueError(f"unknown scene {scene!r}; valid: {sorted(set(SCENES) - {'vault'})}")
    text = note_md.replace("\\[\\[", "[[").replace("\\]\\]", "]]")  # undo the vault escaping
    text = _EMBED.sub(lambda m: f"![]({m.group(1)})", text)
    return _plain_links(text)
