"""Render an analysis mind tree as a left-to-right PNG (matplotlib, Agg, deterministic)."""
from __future__ import annotations

import textwrap
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.patches import FancyBboxPatch, PathPatch  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

WRAP_WIDTH = 38
ROOT_WRAP_WIDTH = 30
DPI = 200
FONT = "DejaVu Sans"
# purple, blue, teal, green, orange, red
PALETTE = ["#7e57c2", "#1e88e5", "#00897b", "#43a047", "#fb8c00", "#e53935"]
ROOT_FACE, ROOT_EDGE, TEXT_COLOR = "#eceff1", "#b0bec5", "#263238"
FONT_SIZES = {1: 11.5, 2: 10.5, 3: 10, 4: 10}
LINE_SPACING = 1.25
PAD_X, PAD_Y, GAP_X, GAP_Y, MARGIN = 0.12, 0.07, 0.95, 0.42, 0.5  # inches
BOX_PAD_X, BOX_PAD_Y, BOX_ROUND, BOX_LINE = 0.16, 0.11, 0.09, 1.5  # node boxes: inches / points
BOX_TINT = 0.86  # share of white mixed into the branch colour for the lightest (level 4) fill
DEPTH_TINT = {1: 0.68, 2: 0.80}  # level 2 / level 3 fills; deeper levels use BOX_TINT
L2_WRAP_WIDTH = 34  # bold level-2 labels wrap a little narrower


def mindtree_filename(issue_date: str, slug: str) -> str:
    return f"{issue_date}_{slug}-mindtree.png"


def wrap_label(text: str, width: int = WRAP_WIDTH) -> list[str]:
    """Wrap to lines of at most `width` characters (long unbroken words are split)."""
    words = " ".join(str(text).split())
    return textwrap.wrap(words, width=width, break_long_words=True) or [""]


def assign_colors(tree: dict) -> dict[int, str]:
    """Map id(node) -> colour: each top-level branch (and its descendants) gets one palette colour."""
    colors = {id(tree): ROOT_EDGE}

    def paint(node: dict, color: str) -> None:
        colors[id(node)] = color
        for child in node.get("children", []):
            paint(child, color)

    for i, branch in enumerate(tree.get("children", [])):
        paint(branch, PALETTE[i % len(PALETTE)])
    return colors


def leaf_nodes(tree: dict) -> list[dict]:
    """Nodes without children, in drawing order (top to bottom)."""
    kids = tree.get("children", [])
    if not kids:
        return [tree]
    return [leaf for k in kids for leaf in leaf_nodes(k)]


def tint(color: str, share: float = BOX_TINT) -> str:
    """Light tint of a #rrggbb colour (mixed towards white)."""
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(c + (255 - c) * share):02x}" for c in rgb)


@dataclass
class _Node:
    src: dict
    depth: int
    lines: list[str]
    color: str
    w: float = 0.0
    h: float = 0.0
    x: float = 0.0
    y: float = 0.0  # centre of the text block, measured downward
    kids: list["_Node"] = field(default_factory=list)


def _size(fig, renderer, lines: list[str], fontsize: float, weight: str) -> tuple[float, float]:
    t = fig.text(0, 0, "\n".join(lines), fontsize=fontsize, fontweight=weight, family=FONT,
                 linespacing=LINE_SPACING, parse_math=False)
    bb = t.get_window_extent(renderer)
    t.remove()
    return bb.width / DPI, bb.height / DPI


def _build(node: dict, depth: int, colors: dict) -> _Node:
    width = ROOT_WRAP_WIDTH if depth == 0 else L2_WRAP_WIDTH if depth == 1 else WRAP_WIDTH
    n = _Node(node, depth, wrap_label(node["label"], width), colors[id(node)])
    n.kids = [_build(c, depth + 1, colors) for c in node.get("children", [])]
    return n


def _walk(n: _Node):
    yield n
    for k in n.kids:
        yield from _walk(k)


def _layout(tree: dict, title: str):
    """Measure and place every node. Returns (fig, root, title_lines, total_w, total_h, renderer)."""
    colors = assign_colors(tree)
    root = _build(tree, 0, colors)
    fig = Figure(dpi=DPI)
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    canvas = FigureCanvasAgg(fig)
    renderer = canvas.get_renderer()

    title_lines = wrap_label(title, ROOT_WRAP_WIDTH) if title and title != tree["label"] else []
    for n in _walk(root):
        if n.depth == 0:
            w, h = _size(fig, renderer, n.lines, 11, "normal")
            if title_lines:
                tw, th = _size(fig, renderer, title_lines, 13, "bold")
                w, h = max(w, tw), h + th + 0.15
            n.w, n.h = w + 2 * 0.25, h + 2 * 0.22
        else:
            weight = "bold" if n.depth == 1 else "normal"
            w, h = _size(fig, renderer, n.lines, FONT_SIZES.get(n.depth, 10), weight)
            n.w, n.h = w + 2 * BOX_PAD_X, h + 2 * BOX_PAD_Y

    # Columns: x from the widest node of each level.
    depth_max = max(n.depth for n in _walk(root))
    colw = [max(n.w for n in _walk(root) if n.depth == d) for d in range(depth_max + 1)]
    xs = [MARGIN]
    for d in range(depth_max):
        xs.append(xs[-1] + colw[d] + GAP_X)
    for n in _walk(root):
        n.x = xs[n.depth]

    # Rows: leaves stack top to bottom; parents centre on their children. A parent taller than
    # the block of its children pushes the children down so neighbours never overlap.
    cursor = [MARGIN]

    def shift(n: _Node, dy: float) -> None:
        for m in _walk(n):
            m.y += dy

    def place(n: _Node) -> None:
        top = cursor[0]
        if not n.kids:
            n.y = top + n.h / 2
            cursor[0] = top + n.h + GAP_Y
            return
        for k in n.kids:
            place(k)
        span = (cursor[0] - GAP_Y) - top
        if n.h > span:
            extra = (n.h - span) / 2
            for k in n.kids:
                shift(k, extra)
            cursor[0] += n.h - span
        n.y = (n.kids[0].y + n.kids[-1].y) / 2

    place(root)
    total_h = cursor[0] - GAP_Y + MARGIN
    total_w = xs[-1] + colw[-1] + MARGIN
    return fig, root, title_lines, total_w, total_h, renderer


def node_boxes(tree: dict, title: str = "") -> list[tuple[float, float, float, float]]:
    """(x, y_top, width, height) in inches of the box of every non-root node, in drawing order."""
    _, root, *_ = _layout(tree, title)
    return [(n.x, n.y - n.h / 2, n.w, n.h) for n in _walk(root) if n.depth > 0]


def render_mindtree(tree: dict, title: str, out_path: Path) -> Path:
    fig, root, title_lines, total_w, total_h, renderer = _layout(tree, title)
    fig.set_size_inches(total_w, total_h)
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, total_w)
    ax.set_ylim(total_h, 0)  # y grows downward
    ax.axis("off")

    # Branches first (under the boxes): right-middle edge of the parent to left-middle of the child.
    for n in _walk(root):
        for k in n.kids:
            x0, y0 = n.x + n.w, n.y
            x1, y1 = k.x, k.y
            mid = (x0 + x1) / 2
            path = MPath([(x0, y0), (mid, y0), (mid, y1), (x1, y1)],
                         [MPath.MOVETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4])
            ax.add_patch(PathPatch(path, fill=False, edgecolor=k.color,
                                   linewidth=2.4 if k.depth == 1 else 1.6, capstyle="round"))
    for n in _walk(root):
        if n.depth == 0:
            ax.add_patch(FancyBboxPatch((n.x, n.y - n.h / 2), n.w, n.h,
                                        boxstyle="round,pad=0,rounding_size=0.22",
                                        facecolor=ROOT_FACE, edgecolor=ROOT_EDGE, linewidth=1.5))
            top = n.y - n.h / 2 + 0.22
            if title_lines:
                ax.text(n.x + n.w / 2, top, "\n".join(title_lines), ha="center", va="top",
                        fontsize=13, fontweight="bold", family=FONT, color=TEXT_COLOR,
                        linespacing=LINE_SPACING, parse_math=False)
                th = _size(fig, renderer, title_lines, 13, "bold")[1]
                top += th + 0.15
            ax.text(n.x + n.w / 2, top, "\n".join(n.lines), ha="center", va="top", fontsize=11,
                    family=FONT, color=TEXT_COLOR, linespacing=LINE_SPACING, parse_math=False)
            continue
        ax.add_patch(FancyBboxPatch((n.x, n.y - n.h / 2), n.w, n.h,
                                    boxstyle=f"round,pad=0,rounding_size={BOX_ROUND}",
                                    facecolor=tint(n.color, DEPTH_TINT.get(n.depth, BOX_TINT)),
                                    edgecolor=n.color, linewidth=BOX_LINE))
        ax.text(n.x + BOX_PAD_X, n.y, "\n".join(n.lines), ha="left", va="center",
                fontsize=FONT_SIZES.get(n.depth, 10), family=FONT, color=TEXT_COLOR,
                fontweight="bold" if n.depth == 1 else "normal",
                linespacing=LINE_SPACING, parse_math=False)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=DPI, facecolor="white", format="png", metadata={"Software": None})
    return out_path
