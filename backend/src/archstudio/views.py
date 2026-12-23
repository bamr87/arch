"""Turning a view into a picture: which elements show, how relations are lifted, where things go.

One layout engine serves the studio, the SVG export and the command line, so a diagram looks
the same wherever it is drawn.
"""

from __future__ import annotations

from collections import defaultdict
from math import ceil, sqrt
from typing import Literal

from pydantic import BaseModel, Field

from .model import Element, Index, Model, View

NODE_W, NODE_H = 208.0, 92.0
GAP_LAYER, GAP_ITEM = 136.0, 40.0
COLUMN = 8  # a longer rank is folded into several
SCREEN = (1000.0, 800.0)
PAD, HEADER = 28.0, 44.0


class Box(BaseModel):
    """One drawn element. `x` and `y` are relative to the parent box, as React Flow wants them."""

    key: str
    element: str
    parent: str | None = None
    group: bool = False
    x: float = 0
    y: float = 0
    w: float = NODE_W
    h: float = NODE_H


class Line(BaseModel):
    source: str
    target: str
    kinds: list[str] = Field(default_factory=list)
    label: str = ""
    relations: list[str] = Field(default_factory=list, description="Keys of the relations this line stands for.")


class Picture(BaseModel):
    boxes: list[Box]
    lines: list[Line]
    width: float
    height: float
    direction: Literal["LR", "TB"]


def default_views(model: Model) -> list[View]:
    """The views a model gets when nobody has written any: every C4 level it has content for."""
    index = Index(model)
    out: list[View] = []
    systems = [e for e in model.elements if e.kind == "system"]
    if len(systems) + sum(e.kind == "person" for e in model.elements) > 1:
        out.append(View(id="landscape", name="Landscape", kind="landscape"))
    if any(e.kind == "container" for e in model.elements):
        out.append(View(id="containers", name="Containers", kind="container"))
    for e in model.elements:
        if e.kind == "container" and len(index.children.get(e.id, [])) > 1:
            out.append(View(id=f"{e.id[:68]}-components", name=f"{e.name} components", kind="component", scope=e.id))
    if any(e.runs_on for e in model.elements):
        out.append(View(id="deployment", name="Deployment", kind="deployment"))
    return out or [View(id="everything", name="Everything", kind="custom")]


def picture(model: Model, view: View) -> Picture:
    boxes = _select(model, view)
    lines = _lift(model, boxes, view)
    if view.scope and view.kind in ("context", "container", "component"):
        boxes, lines = _neighbours_only(view.scope, boxes, lines)

    def laid_out(direction: Literal["LR", "TB"]) -> Picture:
        mine = [b.model_copy() for b in boxes]
        width, height = _place(mine, lines, view, direction)
        return Picture(boxes=mine, lines=lines, width=width, height=height, direction=direction)

    def scale(p: Picture) -> float:
        return min(1.0, SCREEN[0] / max(1.0, p.width), SCREEN[1] / max(1.0, p.height))

    if view.direction:
        return laid_out(view.direction)
    across, down = laid_out("LR"), laid_out("TB")
    return down if scale(down) > 1.1 * scale(across) else across


# --------------------------------------------------------------------------- what shows


def _select(model: Model, view: View) -> list[Box]:
    index = Index(model)
    hidden = set(view.exclude_tags)
    shown = [e for e in model.elements if not hidden & set(e.tags)]
    if view.kind == "deployment":
        return _deployment(shown, index)

    def level(e: Element) -> bool:
        if e.kind == "node":
            return False
        if view.kind == "custom":
            return not view.include or e.id in view.include
        if view.kind in ("landscape", "context"):
            return e.kind in ("person", "system") or e.parent is None
        inside = view.scope is None or e.id == view.scope or any(a.id == view.scope for a in index.ancestors(e.id))
        if view.kind == "container":
            return e.kind in ("person", "system") or (e.kind == "container" and (inside or e.parent is None))
        # component: the scope opened up, everything else at container level
        return e.kind != "component" or inside

    keep = {e.id for e in shown if level(e)}
    boxes: dict[str, Box] = {}
    for e in shown:
        if e.id in keep:
            parent = next((a.id for a in index.ancestors(e.id) if a.id in keep), None)
            boxes[e.id] = Box(key=e.id, element=e.id, parent=parent)
    for b in boxes.values():
        if b.parent:
            boxes[b.parent].group = True
    return _parents_first(list(boxes.values()))


def _deployment(shown: list[Element], index: Index) -> list[Box]:
    nodes = {e.id for e in shown if e.kind == "node"}
    out = [Box(key=e.id, element=e.id, parent=e.parent if e.parent in nodes else None) for e in shown if e.id in nodes]
    for e in shown:
        if e.kind != "container":
            continue
        places = [n for n in e.runs_on if n in nodes]
        out += [Box(key=f"{n}/{e.id}" if len(places) > 1 else e.id, element=e.id, parent=n) for n in places]
    used = {b.parent for b in out}
    for b in out:
        b.group = b.key in used or b.element in nodes
    return _parents_first(out)


def _parents_first(boxes: list[Box]) -> list[Box]:
    by_parent: dict[str | None, list[Box]] = defaultdict(list)
    for b in boxes:
        by_parent[b.parent].append(b)
    out: list[Box] = []

    def walk(parent: str | None) -> None:
        for b in by_parent[parent]:
            out.append(b)
            walk(b.key)

    walk(None)
    return out


def _lift(model: Model, boxes: list[Box], view: View) -> list[Line]:
    """Draw each relation between the nearest shown ancestors of its ends, merging what coincides."""
    index = Index(model)
    drawn: dict[str, list[str]] = defaultdict(list)
    for b in boxes:
        drawn[b.element].append(b.key)
    parent = {b.key: b.parent for b in boxes}

    def ends(element_id: str) -> list[str]:
        if element_id in drawn:
            return drawn[element_id]
        return next((drawn[a.id] for a in index.ancestors(element_id) if a.id in drawn), [])

    def inside(a: str, b: str) -> bool:
        current: str | None = a
        while current:
            if current == b:
                return True
            current = parent.get(current)
        return False

    merged: dict[tuple[str, str], Line] = {}
    for r in model.relations:
        for s in ends(r.from_):
            for t in ends(r.to):
                if inside(s, t) or inside(t, s):
                    continue
                line = merged.setdefault((s, t), Line(source=s, target=t))
                line.relations.append(r.key)
                if r.kind not in line.kinds:
                    line.kinds.append(r.kind)
                text = r.label or (r.technology if view.kind != "landscape" else "")
                if text and text not in line.label.split(", "):
                    line.label = f"{line.label}, {text}" if line.label else text
    for line in merged.values():
        labels = line.label.split(", ")
        if len(labels) > 2:
            line.label = f"{', '.join(labels[:2])} +{len(labels) - 2}"
    return list(merged.values())


def _neighbours_only(scope: str, boxes: list[Box], lines: list[Line]) -> tuple[list[Box], list[Line]]:
    """A scoped view shows its subject, what it touches, and the boundaries around those."""
    parent = {b.key: b.parent for b in boxes}

    def chain(key: str) -> list[str]:
        out, current = [], key if key in parent else None
        while current:
            out.append(current)
            current = parent.get(current)
        return out

    core = {b.key for b in boxes if scope in chain(b.key)}
    lines = [x for x in lines if x.source in core or x.target in core]
    keep = set(chain(scope)) | core
    for x in lines:
        keep |= set(chain(x.source)) | set(chain(x.target))
    kept = [b for b in boxes if b.key in keep]
    parents = {b.parent for b in kept}
    for b in kept:
        b.group = b.key in parents
    return kept, lines


# --------------------------------------------------------------------------- where it goes


def _place(boxes: list[Box], lines: list[Line], view: View, direction: str) -> tuple[float, float]:
    children: dict[str | None, list[Box]] = defaultdict(list)
    parent = {b.key: b.parent for b in boxes}
    for b in boxes:
        children[b.parent].append(b)

    def path(key: str) -> list[str | None]:
        out: list[str | None] = [key]
        while out[-1] is not None:
            out.append(parent.get(out[-1]))
        return out[::-1]

    # An edge matters to the one level where its two ends sit in different boxes.
    level_edges: dict[str | None, set[tuple[str, str]]] = defaultdict(set)
    for x in lines:
        a, b = path(x.source), path(x.target)
        depth = 0
        while depth + 1 < min(len(a), len(b)) and a[depth + 1] == b[depth + 1]:
            depth += 1
        if depth + 1 < min(len(a), len(b)):
            level_edges[a[depth]].add((str(a[depth + 1]), str(b[depth + 1])))

    def arrange(key: str | None) -> tuple[float, float]:
        items = children[key]
        for b in items:
            if children[b.key]:
                w, h = arrange(b.key)
                b.w, b.h = max(NODE_W, w + 2 * PAD), h + HEADER + PAD
            elif b.group:
                b.h = NODE_H
        w, h = layered(items, level_edges[key], direction)
        for b in items:
            if b.key in view.positions:
                b.x, b.y = view.positions[b.key]
            elif key is not None:
                b.x, b.y = b.x + PAD, b.y + HEADER
        if key is not None:  # a dragged child may have outgrown the box
            w = max([w, *(b.x + b.w - PAD for b in items)])
            h = max([h, *(b.y + b.h - HEADER for b in items)])
        else:
            w = max([w, *(b.x + b.w for b in items)])
            h = max([h, *(b.y + b.h for b in items)])
        return w, h

    return arrange(None)


def layered(items: list[Box], edges: set[tuple[str, str]], direction: str) -> tuple[float, float]:
    """A small layered layout: rank by longest path, order by neighbours, centre each rank."""
    linked = {k for e in edges for k in e}
    ranks = _ranks([b.key for b in items if b.key in linked], edges)
    layers: dict[int, list[Box]] = defaultdict(list)
    for b in items:
        if b.key in ranks:
            layers[ranks[b.key]].append(b)
    _order(layers, edges)

    lr = direction == "LR"
    along = (lambda b: b.w) if lr else (lambda b: b.h)
    across = (lambda b: b.h) if lr else (lambda b: b.w)
    folds = [fold for r in sorted(layers) for fold in _folded(layers[r], COLUMN if lr else COLUMN // 2)]
    spans = [sum(across(b) for b in xs) + GAP_ITEM * (len(xs) - 1) for xs, _ in folds]
    widest = max(spans, default=0.0)
    cursor = 0.0
    for (xs, last), span in zip(folds, spans, strict=True):
        depth = max(along(b) for b in xs)
        offset = (widest - span) / 2
        for b in xs:
            lead = cursor + (depth - along(b)) / 2
            b.x, b.y = (lead, offset) if lr else (offset, lead)
            offset += across(b) + GAP_ITEM
        cursor += depth + (GAP_LAYER if last else GAP_ITEM)
    used = max(0.0, cursor - GAP_LAYER)
    width, height = (used, widest) if lr else (widest, used)

    # Whatever nothing points at goes in a grid underneath, not in one endless column.
    loose = [b for b in items if b.key not in ranks]
    if loose:
        columns = max(1, ceil(sqrt(len(loose) * (loose[0].h / loose[0].w) * 2.6)))
        columns = max(columns, min(len(loose), int((width + GAP_ITEM) // (NODE_W + GAP_ITEM))))
        top = height + GAP_LAYER / 2 if layers else 0.0
        for start in range(0, len(loose), columns):
            row, left = loose[start : start + columns], 0.0
            for b in row:
                b.x, b.y = left, top
                left += b.w + GAP_ITEM
            width = max(width, left - GAP_ITEM)
            top += max(b.h for b in row) + GAP_ITEM
        height = top - GAP_ITEM
    return width, height


def _folded(rank: list[Box], most: int) -> list[tuple[list[Box], bool]]:
    """A long rank as several short ones of about the same length, and whether each is the last."""
    n = ceil(len(rank) / most)
    size = ceil(len(rank) / n)
    parts = [rank[i : i + size] for i in range(0, len(rank), size)]
    return [(part, i == len(parts) - 1) for i, part in enumerate(parts)]


def _ranks(keys: list[str], edges: set[tuple[str, str]]) -> dict[str, int]:
    after: dict[str, list[str]] = defaultdict(list)
    for a, b in sorted(edges):
        after[a].append(b)
    # Ignore the edges that close a cycle, found by depth-first search in document order.
    state: dict[str, int] = {}
    back: set[tuple[str, str]] = set()
    incoming = {b for _, b in edges}
    for root in [k for k in keys if k not in incoming] + keys:
        if state.get(root):
            continue
        state[root] = 1
        stack = [(root, iter(after[root]))]
        while stack:
            node, rest = stack[-1]
            nxt = next(rest, None)
            if nxt is None:
                state[node] = 2
                stack.pop()
            elif state.get(nxt) == 1:
                back.add((node, nxt))
            elif not state.get(nxt):
                state[nxt] = 1
                stack.append((nxt, iter(after[nxt])))
    forward = [e for e in sorted(edges) if e not in back]
    ranks = dict.fromkeys(keys, 0)
    for _ in keys:
        moved = False
        for a, b in forward:
            if ranks[b] < ranks[a] + 1:
                ranks[b], moved = ranks[a] + 1, True
        if not moved:
            break
    # Pull a source next to what it points at, so a lone caller is not stranded at the far left.
    for k in keys:
        if not any(b == k for _, b in forward):
            targets = [ranks[b] for a, b in forward if a == k]
            if targets:
                ranks[k] = min(targets) - 1
    return ranks


def _order(layers: dict[int, list[Box]], edges: set[tuple[str, str]]) -> None:
    near: dict[str, set[str]] = defaultdict(set)
    for a, b in edges:
        near[a].add(b)
        near[b].add(a)
    order = sorted(layers)
    for sweep in range(6):
        for r in order if sweep % 2 == 0 else reversed(order):
            at = {b.key: i / max(1, len(xs) - 1) for q, xs in layers.items() if q != r for i, b in enumerate(xs)}
            here = {b.key: i / max(1, len(layers[r]) - 1) for i, b in enumerate(layers[r])}

            def weight(b: Box, at: dict[str, float] = at, here: dict[str, float] = here) -> float:
                spots = [at[k] for k in near[b.key] if k in at]
                return sum(spots) / len(spots) if spots else here[b.key]

            layers[r].sort(key=weight)
