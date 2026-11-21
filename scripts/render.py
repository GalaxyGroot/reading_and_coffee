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
_EMBED = re.compile(r"!\[\[(attachments/[^\]|#]+)\]\]")


def _inline(text: str) -> str:
    """One physical line: collapse whitespace, neutralise a leading block marker."""
    s = " ".join(str(text).split())
    return "\\" + s if s[:1] in "#>" else s


def _tree(node: dict, depth: int = 0) -> list[dict]:
    out = [{"depth": depth, "label": _inline(node["label"])}]
    for child in node.get("children", []):
        out += _tree(child, depth + 1)
    return out


def _body(article_md: str, scene: str) -> str:
    body = _FRONT.sub("", article_md, count=1).strip()
    if scene == "vault":
        return _IMAGE.sub(lambda m: f"![[{m.group(1)}]]", body)
    # Other scenes: standard Markdown links with vault-relative paths, no wikilinks.
    body = _EMBED.sub(lambda m: f"![]({m.group(1)})", body)
    return _IMAGE.sub(lambda m: f"![]({m.group(1)})", body)


def render_note(article_md: str, front_matter: dict, analysis: dict, scene: str = "vault") -> str:
    if scene not in SCENES:
        raise ValueError(f"unknown scene {scene!r}; valid: {sorted(SCENES)}")
    lines = lambda key: [_inline(t) for t in analysis[key]]  # noqa: E731
    return _ENV.get_template(SCENES[scene]).render(
        front_matter_yaml=yaml.safe_dump(front_matter, allow_unicode=True, sort_keys=False),
        takeaways=lines("takeaways"), key_points=lines("key_points"),
        background=lines("background"), questions=lines("questions"),
        mind_tree=_tree(analysis["mind_tree"]), body=_body(article_md, scene))
