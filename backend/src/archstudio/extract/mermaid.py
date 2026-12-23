"""Reading a Mermaid flowchart back into a model, so a sketch can become a design."""

from __future__ import annotations

import re

from ..model import slug
from .common import Builder, from_name

SHAPES: tuple[tuple[str, str, str], ...] = (
    ("[(", ")]", "database"),
    ("([", "])", "user"),
    ("((", "))", "user"),
    ("[[", "]]", "service"),
    ("{{", "}}", "queue"),
    ("[", "]", ""),
    ("(", ")", ""),
    ("{", "}", ""),
    (">", "]", ""),
)
ARROW = re.compile(
    r"\s*(?:<)?(?P<dash>--+|-\.+-?|==+)(?:\s*(?P<inline>[^-=.|>][^|>]*?)\s*(?:--+|\.+-|==+))?(?P<head>[>xo]?)"
    r"(?:\|(?P<label>[^|]*)\|)?\s*"
)
NODE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*?(?=\s|$|\[|\(|\{|>|--|-\.|==|&|:::|;)")


def mermaid(b: Builder) -> None:
    for path in b.tree.glob("*.mmd", "*.mermaid"):
        text = b.tree.read(path)
        body = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S).strip()
        if re.match(r"(flowchart|graph)\b", re.sub(r"^\s*%%.*\n", "", body)):
            _flowchart(b, body, path)
        elif body:
            b.warn(f"{path}: only Mermaid flowcharts can be read back into a model")


def _flowchart(b: Builder, text: str, path: str) -> None:
    ids: dict[str, str] = {}
    groups: list[str] = []
    for raw in re.split(r"\n|;", text)[1:]:
        line = raw.strip()
        if not line or line.startswith(("%%", "classDef", "class ", "style ", "linkStyle", "click ", "direction ")):
            continue
        if m := re.match(r"subgraph\s+(\S+?)\s*(?:\[(.+)\])?$", line) or re.match(r"subgraph\s+(.+)()$", line):
            label = _clean(m[2] or m[1])
            groups.append(b.element(m[1], kind="system", type="system", name=label, source=path))
            ids[m[1]] = groups[-1]
            continue
        if line == "end":
            if groups:
                groups.pop()
            continue
        _statement(b, line, ids, groups[-1] if groups else None, path)


def _statement(b: Builder, line: str, ids: dict[str, str], parent: str | None, path: str) -> None:
    left, rest = _nodes(b, line, ids, parent, path)
    while left and (arrow := ARROW.match(rest)) and arrow.end():
        right, rest = _nodes(b, rest[arrow.end() :], ids, parent, path)
        label = _clean(arrow["label"] or arrow["inline"] or "")
        for s in left:
            for t in right:
                b.relate(s, t, "publishes" if arrow["dash"].startswith("-.") else "calls", label=label, source=path)
        left = right


def _nodes(b: Builder, text: str, ids: dict[str, str], parent: str | None, path: str) -> tuple[list[str], str]:
    out: list[str] = []
    while True:
        text = text.lstrip()
        m = NODE.match(text)
        if not m:
            return out, text
        name, text = m[0], text[m.end() :]
        label, shape = "", ""
        for start, end, role in SHAPES:
            if text.startswith(start) and (stop := text.find(end, len(start))) > 0:
                label, shape, text = _clean(text[len(start) : stop]), role, text[stop + len(end) :]
                break
        text = re.sub(r"^:::\w+", "", text)
        if name not in ids:
            person = shape == "user"
            ids[name] = b.element(
                slug(name),
                kind="person" if person else "container",
                type=shape or from_name(label or name),
                name=label or name,
                parent=None if person else parent,
                source=path,
            )
        out.append(ids[name])
        if not text.lstrip().startswith("&"):
            return out, text
        text = text.lstrip()[1:]


def _clean(text: str) -> str:
    text = re.sub(r"<br\s*/?>.*", "", text.strip().strip("\"'"), flags=re.S)
    return re.sub(r"</?\w+>|\*\*", "", text).strip()[:120]
