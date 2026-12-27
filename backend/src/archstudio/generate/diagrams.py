"""Diagrams as text (Mermaid, PlantUML, Structurizr, D2) and as a standalone SVG."""

from __future__ import annotations

import re
from collections.abc import Callable
from html import escape
from textwrap import wrap

from ..model import STORES, Element, Entity, Flow, Index, Model, View
from ..views import SCREEN, Box, Picture, default_views, layered, picture


def views_of(model: Model, view_id: str) -> list[View]:
    views = model.views or default_views(model)
    if not view_id:
        return views
    found = [v for v in views if v.id == view_id]
    if not found:
        raise ValueError(f"no view has the id '{view_id}'")
    return found


def _ident(key: str) -> str:
    """An identifier every diagram language accepts. `end` and friends are reserved words."""
    return "n_" + re.sub(r"\W", "_", key)


def _q(text: str) -> str:
    return text.replace('"', "'").replace("\n", " ")


def _tree(boxes: list[Box]) -> dict[str | None, list[Box]]:
    out: dict[str | None, list[Box]] = {}
    for b in boxes:
        out.setdefault(b.parent, []).append(b)
    return out


# --------------------------------------------------------------------------- Mermaid

SHAPE = {"database": ("[(", ")]"), "storage": ("[(", ")]"), "queue": ("{{", "}}"), "cache": ("[(", ")]")}


def mermaid_view(model: Model, view: View) -> str:
    index, pic = Index(model), picture(model, view)
    tree = _tree(pic.boxes)
    out = [f"flowchart {pic.direction}"]

    def walk(parent: str | None, depth: int) -> None:
        pad = "  " * depth
        for b in tree.get(parent, []):
            e = index.by_id[b.element]
            if b.group:
                out.append(f'{pad}subgraph {_ident(b.key)}["{_mm(e.name)}"]')
                walk(b.key, depth + 1)
                out.append(f"{pad}end")
                continue
            start, end = ("([", "])") if e.kind == "person" else SHAPE.get(e.type, ("[", "]"))
            detail = f"<br/><small>{_mm(e.technology)}</small>" if e.technology else ""
            out.append(f'{pad}{_ident(b.key)}{start}"{_mm(e.name)}{detail}"{end}')

    walk(None, 1)
    for x in pic.lines:
        arrow = "-.->" if set(x.kinds) <= {"publishes", "subscribes"} else "-->"
        label = f'|"{_mm(x.label)}"|' if x.label else ""
        out.append(f"  {_ident(x.source)} {arrow}{label} {_ident(x.target)}")
    return "\n".join(out) + "\n"


def _mm(text: str) -> str:
    return text.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def mermaid_er(entities: list[Entity], around: str = "") -> str:
    """All entities, or one with those it points at and those that point at it."""
    if around:
        near = {(f.ref or "").split(".")[0] for e in entities if e.id == around for f in e.fields}
        entities = [
            e
            for e in entities
            if e.id == around or e.id in near or any((f.ref or "").split(".")[0] == around for f in e.fields)
        ]
        if around not in {e.id for e in entities}:
            raise ValueError(f"no entity has the id '{around}'")
    out = ["erDiagram"]
    for e in entities:
        out.append(f'  {_ident(e.id)}["{_q(e.name)}"] {{')
        for f in e.fields:
            keys = ",".join(k for k, on in (("PK", f.pk), ("FK", bool(f.ref)), ("UK", f.unique and not f.pk)) if on)
            out.append(f"    {f.type} {re.sub(r'[^A-Za-z0-9_-]', '_', f.name)} {keys}".rstrip())
        out.append("  }")
    names = {e.id for e in entities}
    for e in entities:
        for f in e.fields:
            target = (f.ref or "").split(".")[0]
            if target in names:
                left = "|o" if f.nullable else "||"
                right = "o|" if f.unique else "o{"
                out.append(f'  {_ident(target)} {left}--{right} {_ident(e.id)} : "{_q(f.name)}"')
    return "\n".join(out) + "\n"


def mermaid_flow(model: Model, flow: Flow) -> str:
    index = Index(model)
    out = ["sequenceDiagram", "  autonumber"]
    for id in dict.fromkeys(x for s in flow.steps for x in (s.from_, s.to)):
        role = "actor" if index.by_id[id].kind == "person" else "participant"
        out.append(f"  {role} {_ident(id)} as {_seq(index.by_id[id].name)}")
    arrows = {"call": "->>", "async": "-)", "return": "-->>"}
    out += [f"  {_ident(s.from_)}{arrows[s.kind]}{_ident(s.to)}: {_seq(s.message)}" for s in flow.steps]
    return "\n".join(out) + "\n"


def _seq(text: str) -> str:
    """`;` ends a statement and `#` starts an entity in a sequence diagram."""
    return text.replace("#", "#35;").replace(";", "#59;").replace("\n", " ")


# --------------------------------------------------------------------------- PlantUML (C4)


def plantuml_view(model: Model, view: View) -> str:
    index, pic = Index(model), picture(model, view)
    tree = _tree(pic.boxes)
    out = [
        "@startuml",
        "!include <C4/C4_Container>",
        "!include <C4/C4_Component>",
        "!include <C4/C4_Deployment>",
        f"title {_q(model.name)}: {_q(view.name)}",
        "LAYOUT_LEFT_RIGHT()" if pic.direction == "LR" else "LAYOUT_TOP_DOWN()",
    ]

    def walk(parent: str | None, depth: int) -> None:
        pad = "  " * depth
        for b in tree.get(parent, []):
            e = index.by_id[b.element]
            if b.group:
                macro = {"system": "System_Boundary", "node": "Deployment_Node"}.get(e.kind, "Container_Boundary")
                out.append(f'{pad}{macro}({_ident(b.key)}, "{_q(e.name)}") {{')
                walk(b.key, depth + 1)
                out.append(f"{pad}}}")
                continue
            base = {"person": "Person", "system": "System", "component": "Component", "node": "Deployment_Node"}
            macro = base.get(e.kind, "Container")
            if e.kind in ("container", "component") and e.type in STORES:
                macro += "Queue" if e.type == "queue" else "Db"
            macro += "_Ext" if e.external and e.kind != "node" else ""
            args = [_ident(b.key), f'"{_q(e.name)}"']
            if e.kind in ("container", "component"):
                args.append(f'"{_q(e.technology)}"')
            args.append(f'"{_q(e.description)}"')
            out.append(f"{pad}{macro}({', '.join(args)})")

    walk(None, 0)
    out += [f'Rel({_ident(x.source)}, {_ident(x.target)}, "{_q(x.label or x.kinds[0])}")' for x in pic.lines]
    return "\n".join([*out, "@enduml"]) + "\n"


# --------------------------------------------------------------------------- Structurizr DSL


def structurizr(model: Model) -> str:
    """The whole model as one workspace: Structurizr keeps views and model together, as this does."""
    index = Index(model)
    out = [f'workspace "{_q(model.name)}" "{_q(model.description)}" {{', "  !identifiers flat", "  model {"]
    known: set[str] = set()

    def declare(e: Element, depth: int) -> None:
        keyword = {"person": "person", "system": "softwareSystem"}.get(e.kind, e.kind)
        args = [f'"{_q(e.name)}"', f'"{_q(e.description)}"']
        if e.kind in ("container", "component"):
            args.append(f'"{_q(e.technology)}"')
        pad = "  " * depth
        out.append(f"{pad}{_ident(e.id)} = {keyword} {' '.join(args)} {{")
        known.add(e.id)
        tags = [e.type.title(), *(["External"] if e.external else []), *e.tags]
        out.append(f'{pad}  tags "{_q(",".join(tags))}"')
        inside = {"system": "container", "container": "component"}.get(e.kind)
        for c in index.children.get(e.id, []):
            if c.kind == inside:
                declare(c, depth + 1)
        out.append(f"{pad}}}")

    loose = [e for e in model.elements if e.kind == "container" and e.parent is None]
    for e in model.elements:
        if e.kind in ("person", "system") and (e.parent is None or index.by_id[e.parent].kind != "container"):
            declare(e, 2)
    if loose:
        out.append(f'    n_unassigned = softwareSystem "{_q(model.name)} parts" {{')
        for e in loose:
            declare(e, 3)
        out.append("    }")
    seen: set[tuple[str, str]] = set()
    for r in model.relations:
        related = any(a.id == r.to for a in index.ancestors(r.from_)) or any(
            a.id == r.from_ for a in index.ancestors(r.to)
        )
        if {r.from_, r.to} <= known and not related and (r.from_, r.to) not in seen:
            seen.add((r.from_, r.to))
            out.append(
                f'    {_ident(r.from_)} -> {_ident(r.to)} "{_q(r.label or r.kind.capitalize())}" "{_q(r.technology)}"'
            )
    out += ["  }", "  views {"]
    systems = [e for e in model.elements if e.kind == "system"]
    out += ['    systemLandscape "landscape" {', "      include *", "      autolayout lr", "    }"]
    for s in systems:
        if any(c.kind == "container" for c in index.children.get(s.id, [])):
            out += [f'    container {_ident(s.id)} "{s.id}" {{', "      include *", "      autolayout lr", "    }"]
    for c in model.elements:
        if c.id in known and c.kind == "container" and index.children.get(c.id):
            out += [
                f'    component {_ident(c.id)} "{c.id}-parts" {{',
                "      include *",
                "      autolayout lr",
                "    }",
            ]
    out += [
        "    styles {",
        '      element "Person" {',
        "        shape person",
        "      }",
        '      element "Database" {',
        "        shape cylinder",
        "      }",
        '      element "Queue" {',
        "        shape pipe",
        "      }",
        '      element "External" {',
        "        background #8a8f98",
        "      }",
        "    }",
        "  }",
        "}",
    ]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- D2


def d2_view(model: Model, view: View) -> str:
    index, pic = Index(model), picture(model, view)
    tree, path = _tree(pic.boxes), {}
    out = [f"direction: {'right' if pic.direction == 'LR' else 'down'}"]

    def walk(parent: str | None, prefix: str, depth: int) -> None:
        pad = "  " * depth
        for b in tree.get(parent, []):
            e, key = index.by_id[b.element], _ident(b.key)
            path[b.key] = f"{prefix}{key}"
            label = e.name if b.group or not e.technology else f"{e.name}\\n{e.technology}"
            out.append(f'{pad}{key}: "{_q(label)}" {{')
            if not b.group:
                shape = (
                    "person" if e.kind == "person" else "queue" if e.type == "queue" else "cylinder"
                    if e.type in STORES else "rectangle"
                )  # fmt: skip
                out.append(f"{pad}  shape: {shape}")
            walk(b.key, f"{prefix}{key}.", depth + 1)
            out.append(f"{pad}}}")

    walk(None, "", 0)
    out += [f'{path[x.source]} -> {path[x.target]}: "{_q(x.label)}"'.removesuffix(': ""') for x in pic.lines]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- SVG

# The studio's colours, from frontend/src/theme.css. A test keeps the two the same.
LIGHT = {
    "bg": "#eef1f5", "panel": "#ffffff", "ink": "#13202e", "dim": "#4c5e70", "line": "#51657a", "group": "#5b6470",
    "people": "#51606f", "compute": "#1b5aa3", "edge": "#a04a10", "store": "#1c6b56", "message": "#6a3fa0",
}  # fmt: skip
DARK = {
    "bg": "#0b1a29", "panel": "#12263a", "ink": "#e6eef6", "dim": "#a7bacc", "line": "#9fb2c5", "group": "#a9b8c6",
    "people": "#b3c0cd", "compute": "#8dbdf2", "edge": "#f3ab72", "store": "#6fd3b4", "message": "#c5a6f3",
}  # fmt: skip
ROOM = 40.0  # the least gap a line can bend in; the studio's geometry.ts says the same
TONES = {
    "user": "people",
    **dict.fromkeys(("webapp", "mobile", "desktop", "cli", "gateway"), "edge"),
    **dict.fromkeys(("database", "cache", "storage", "search"), "store"),
    "queue": "message",
}
FONT = "'IBM Plex Sans',system-ui,sans-serif"


def _colours(c: dict[str, str]) -> str:
    tones = "".join(
        f".{t}{{stroke:{c[t]}}}.t-{t}{{fill:{c[t]}}}" for t in ("people", "compute", "edge", "store", "message")
    )
    return (
        f".bg,.tag{{fill:{c['bg']}}}.box{{fill:{c['panel']}}}.name{{fill:{c['ink']}}}.sub{{fill:{c['dim']}}}"
        f".line{{stroke:{c['line']}}}.tip{{fill:{c['line']}}}.grp{{fill:{c['group']};stroke:{c['group']}}}{tones}"
    )


STYLE = (
    f".box{{stroke-width:1.5}}.grp{{fill-opacity:.07;stroke-width:1.25}}.name{{font:600 14px {FONT}}}.sub{{font:12px {FONT}}}"
    ".line{fill:none;stroke-width:1.4}.async{stroke-dasharray:6 4}.ext{stroke-dasharray:4 3}"
    f"{_colours(LIGHT)}@media (prefers-color-scheme:dark){{{_colours(DARK)}}}"
)


def _absolute(pic: Picture) -> dict[str, tuple[float, float, float, float]]:
    at: dict[str, tuple[float, float, float, float]] = {}
    for b in pic.boxes:  # parents come first
        x, y = at[b.parent][:2] if b.parent else (0.0, 0.0)
        at[b.key] = (x + b.x, y + b.y, b.w, b.h)
    return at


Link = Callable[[Element], str]


def _tip(id: str) -> str:
    return (
        f'<defs><marker id="{id}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto">'
        '<path class="tip" d="M0 0L8 4L0 8z"/></marker></defs>'
    )


def _open(left: float, top: float, right: float, bottom: float, label: str, attributes: str = "") -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg"{attributes} width="{right - left:.0f}" height="{bottom - top:.0f}"'
        f' viewBox="{left:.0f} {top:.0f} {right - left:.0f} {bottom - top:.0f}" role="img" aria-label="{escape(label)}">'
    )


def svg_view(model: Model, view: View, link: Link | None = None) -> str:
    """One view. With `link` it is for a page: the page has the colours, and every box leads somewhere."""
    index, pic = Index(model), picture(model, view)
    at = _absolute(pic)
    head = 64 if link is None else 24
    side = 32 if link is None else 24
    left = min((v[0] for v in at.values()), default=0) - side
    top = min((v[1] for v in at.values()), default=0) - head
    right = max((v[0] + v[2] for v in at.values()), default=200) + side
    bottom = max((v[1] + v[3] for v in at.values()), default=100) + side
    tip = "tip" if link is None else f"tip-{view.id}"
    label = f"{model.name}: {view.name}"
    if link is None:
        out = [
            _open(left, top, right, bottom, label),
            f"<style>{STYLE}</style>",
            _tip(tip),
            f'<rect class="bg" x="{left:.0f}" y="{top:.0f}" width="{right - left:.0f}" height="{bottom - top:.0f}"/>',
            f'<text class="name" x="{left + 32:.0f}" y="{top + 34:.0f}">{escape(model.name)}: {escape(view.name)}</text>',
        ]
    else:
        # A picture with links in it is a group to a screen reader, not one image.
        out = [_open(left, top, right, bottom, label).replace('role="img"', 'role="group"'), _tip(tip)]

    def leads(e: Element, drawn: list[str]) -> list[str]:
        to = link(e) if link else ""
        return [f'<a href="{escape(to)}">', *drawn, "</a>"] if to else drawn

    for b in pic.boxes:
        if b.group:
            x, y, w, h = at[b.key]
            e = index.by_id[b.element]
            out.append(f'<rect class="grp" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="6"/>')
            out += leads(e, [f'<text class="name" x="{x + 14:.0f}" y="{y + 26:.0f}">{escape(e.name)}</text>'])
    labels = []
    taken = [at[b.key] for b in pic.boxes if not b.group]
    for line in pic.lines:
        path, mx, my, room = _curve(at[line.source], at[line.target], pic.direction)
        cls = "line async" if set(line.kinds) <= {"publishes", "subscribes"} else "line"
        # On a page, the whole label shows when the pointer rests on the line.
        said = f"<title>{escape(line.label)}</title>" if link and line.label else ""
        out.append(f'<path class="{cls}" d="{path}" marker-end="url(#{tip})"' + (f">{said}</path>" if said else "/>"))
        if line.label:
            text = _cut(line.label, room)
            w = len(text) * 6.2 + 8
            if link and (spot := _free(path, w, taken)):
                mx, my = spot
            elif link:
                continue
            labels.append(
                f'<rect class="tag" x="{mx - w / 2:.0f}" y="{my - 9:.0f}" width="{w:.0f}" height="17" rx="3"/>'
            )
            labels.append(f'<text class="sub" x="{mx:.0f}" y="{my + 4:.0f}" text-anchor="middle">{escape(text)}</text>')
    for b in pic.boxes:
        if b.group:
            continue
        e = index.by_id[b.element]
        x, y, w, h = at[b.key]
        tone = TONES.get(e.type, "compute")
        cls = " ".join(c for c in ("box", tone, "ext" if e.external else "") if c)
        drawn = [
            f'<rect class="{cls}" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="6"/>',
            f'<text class="name" x="{x + 14:.0f}" y="{y + 26:.0f}">{escape(_cut(e.name, 24))}</text>',
        ]
        rows = [e.technology or ("person" if e.type == "user" else e.type), *wrap(e.description, 32)]
        if len(rows) > 3:
            rows = [*rows[:2], _cut(rows[2] + " …", 32)]
        for i, row in enumerate(rows):
            shade = "sub" if i else f"sub t-{tone}"
            drawn.append(
                f'<text class="{shade}" x="{x + 14:.0f}" y="{y + 44 + i * 16:.0f}">{escape(_cut(row, 32))}</text>'
            )
        out += leads(e, drawn)
    return "\n".join([*out, *labels, "</svg>"]) + "\n"


LANE, ROW = 212.0, 15.0


def svg_flow(model: Model, flow: Flow, link: Link) -> str:
    """A flow as a sequence diagram, for a page: who talks to whom, from the top down."""
    index = Index(model)
    who = list(dict.fromkeys(x for s in flow.steps for x in (s.from_, s.to)))
    at = {id: i * LANE + 90 for i, id in enumerate(who)}
    tip = f"tip-{flow.id}"
    y, drawn = 82.0, []
    for n, s in enumerate(flow.steps, start=1):
        x1, x2 = at[s.from_], at[s.to]
        alone = x1 == x2
        room = LANE - 40 if alone else abs(x2 - x1) - 24
        rows = wrap(s.message, max(16, int(room / 6.2))) or [""]
        middle = x1 + 30 if alone else (x1 + x2) / 2
        for row in rows:
            anchor = "start" if alone else "middle"
            drawn.append(f'<text class="sub" x="{middle:.0f}" y="{y:.0f}" text-anchor="{anchor}">{escape(row)}</text>')
            y += ROW
        y -= 6
        cls = "line async" if s.kind != "call" else "line"
        path = f"M{x1:.0f} {y:.0f}h24v14h-20" if alone else f"M{x1:.0f} {y:.0f}H{x2 - (4 if x2 > x1 else -4):.0f}"
        drawn.append(f'<path class="{cls}" d="{path}" marker-end="url(#{tip})"/>')
        drawn.append(f'<circle class="num" cx="{x1:.0f}" cy="{y:.0f}" r="9"/>')
        drawn.append(f'<text class="nr" x="{x1:.0f}" y="{y + 4:.0f}" text-anchor="middle">{n}</text>')
        y += 44 if alone else 30
    right = max(at.values(), default=90) + 100
    out = [_open(-10, 0, right, y + 8, f"{model.name}: {flow.name}").replace('role="img"', 'role="group"'), _tip(tip)]
    for id in who:
        e, x = index.by_id[id], at[id]
        out.append(f'<path class="life" d="M{x:.0f} 50V{y:.0f}"/>')
        tone = TONES.get(e.type, "compute")
        to = link(e)
        out += [
            f'<a href="{escape(to)}">' if to else "<g>",
            f'<rect class="box {tone}" x="{x - 92:.0f}" y="8" width="184" height="42" rx="6"/>',
            f'<text class="name" x="{x:.0f}" y="34" text-anchor="middle">{escape(_cut(e.name, 23))}</text>',
            "</a>" if to else "</g>",
        ]
    return "\n".join([*out, *drawn, "</svg>"]) + "\n"


def svg_entities(entities: list[Entity], link: Callable[[Entity], str]) -> str:
    """The entities and what points at what, for a page. Their fields are in the tables below it."""
    known = {e.id for e in entities}
    ties = {(e.id, t) for e in entities for f in e.fields if (t := (f.ref or "").partition(".")[0]) in known}
    edges = {(a, b) for a, b in ties if a != b}

    def laid_out(direction: str) -> tuple[float, float, list[Box]]:
        boxes = [Box(key=e.id, element=e.id, h=54) for e in entities]
        return *layered(boxes, edges, direction), boxes

    def scale(size: tuple[float, float, list[Box]]) -> float:
        return min(1.0, SCREEN[0] / max(1.0, size[0]), SCREEN[1] / max(1.0, size[1]))

    across, down = laid_out("LR"), laid_out("TB")
    direction, (_, _, boxes) = ("TB", down) if scale(down) > 1.1 * scale(across) else ("LR", across)
    at = {b.key: (b.x, b.y, b.w, b.h) for b in boxes}
    left, top = min(b.x for b in boxes) - 24, min(b.y for b in boxes) - 24
    right, bottom = max(b.x + b.w for b in boxes) + 24, max(b.y + b.h for b in boxes) + 24
    out = [_open(left, top, right, bottom, "Data").replace('role="img"', 'role="group"'), _tip("tip-data")]
    for a, b in sorted(edges):
        path, *_ = _curve(at[a], at[b], direction)
        out.append(f'<path class="line" d="{path}" marker-end="url(#tip-data)"/>')
    for e in entities:
        x, y, w, h = at[e.id]
        out += [
            f'<a href="{escape(link(e))}">',
            f'<rect class="box store" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="6"/>',
            f'<text class="name" x="{x + 14:.0f}" y="{y + 24:.0f}">{escape(_cut(e.name, 24))}</text>',
            f'<text class="sub" x="{x + 14:.0f}" y="{y + 41:.0f}">{len(e.fields)} fields</text>',
            "</a>",
        ]
    return "\n".join([*out, "</svg>"]) + "\n"


def _cut(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _free(path: str, width: float, taken: list[tuple[float, float, float, float]]) -> tuple[float, float] | None:
    """A place on the curve where a label covers nothing: the middle if it is free, or the nearest that is."""
    x1, y1, x2, y2, x3, y3, x4, y4 = (float(n) for n in re.findall(r"-?\d+", path))
    for t in (0.5, 0.42, 0.58, 0.34, 0.66, 0.26, 0.74, 0.18, 0.82):
        a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3
        x, y = a * x1 + b * x2 + c * x3 + d * x4, a * y1 + b * y2 + c * y3 + d * y4
        left, top = x - width / 2, y - 9
        if all(left + width <= q[0] or left >= q[0] + q[2] or top + 17 <= q[1] or top >= q[1] + q[3] for q in taken):
            taken.append((left, top, width, 17))
            return x, y
    return None


def _curve(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float], direction: str
) -> tuple[str, float, float, int]:
    """A curve between two facing sides of the boxes, its midpoint, and how many letters fit there.

    Lines run the way the layout does.
    """
    room = 34
    ax, ay, bx, by = a[0] + a[2] / 2, a[1] + a[3] / 2, b[0] + b[2] / 2, b[1] + b[3] / 2
    gap_x = max(b[0] - (a[0] + a[2]), a[0] - (b[0] + b[2]))
    gap_y = max(b[1] - (a[1] + a[3]), a[1] - (b[1] + b[3]))
    if (direction == "LR" and gap_x >= ROOM) or (gap_y < ROOM and gap_x >= gap_y):
        side = 1 if bx >= ax else -1
        room = min(room, max(8, int((gap_x - 16) / 6.2)))
        x1, y1, x2, y2 = ax + side * a[2] / 2, ay, bx - side * b[2] / 2, by
        bend = max(24.0, abs(x2 - x1) / 2) * side
        path = f"M{x1:.0f} {y1:.0f}C{x1 + bend:.0f} {y1:.0f} {x2 - bend:.0f} {y2:.0f} {x2:.0f} {y2:.0f}"
    else:
        side = 1 if by >= ay else -1
        x1, y1, x2, y2 = ax, ay + side * a[3] / 2, bx, by - side * b[3] / 2
        bend = max(24.0, abs(y2 - y1) / 2) * side
        path = f"M{x1:.0f} {y1:.0f}C{x1:.0f} {y1 + bend:.0f} {x2:.0f} {y2 - bend:.0f} {x2:.0f} {y2:.0f}"
    return path, (x1 + x2) / 2, (y1 + y2) / 2, room
