"""Comparing the design with what the code says, so the diagram cannot quietly go stale."""

from __future__ import annotations

from collections.abc import Collection
from typing import Literal

from pydantic import BaseModel

from .extract import SourceTree, extract
from .model import Element, Index, Model, slug

FIELDS = ("type", "technology", "image", "port", "replicas")


class Difference(BaseModel):
    what: Literal["element", "relation", "entity", "operation"]
    change: Literal["undocumented", "missing", "changed"]
    id: str
    message: str
    source: str = ""


class Drift(BaseModel):
    differences: list[Difference]
    found: Model
    warnings: list[str]


def compare(design: Model, code: Model, unread: Collection[str] = ()) -> list[Difference]:
    """`undocumented`: in the code only. `missing`: in the design only, and not marked planned.

    `unread` names elements whose code was not available. Nothing is said about their relations.
    """
    out: list[Difference] = []
    want, have = Index(design), Index(code)
    names = {slug(e.name): e.id for e in design.elements}
    # A thing keeps its identity by id, or by name when the design calls it something nicer.
    same = {
        e.id: e.id if e.id in want.by_id else names.get(slug(e.name)) or names.get(slug(e.id)) for e in code.elements
    }
    # The one system wrapped around everything is the same system, whatever each side calls it.
    ours = [e.id for e in design.elements if e.kind == "system" and not e.external]
    theirs = [e.id for e in code.elements if e.kind == "system" and not e.external]
    if len(ours) == len(theirs) == 1:
        same[theirs[0]] = ours[0]
    detailed = {e.parent for e in design.elements if e.kind == "component"}

    def in_scope(e: Element) -> bool:
        # Components are compared only inside containers the design describes at that level.
        return e.kind != "component" or same.get(e.parent or "") in detailed

    for e in code.elements:
        target = same[e.id]
        if target is None:
            if in_scope(e):
                out.append(_d("element", "undocumented", e.id, f"{e.name} ({e.kind}) is not in the model", e.source))
            continue
        mine = want.by_id[target]
        for field in FIELDS:
            a, b = getattr(mine, field), getattr(e, field)
            if a not in (None, "") and b not in (None, "") and a != b and not (field == "type" and b == "service"):
                out.append(
                    _d(
                        "element",
                        "changed",
                        target,
                        f"{mine.name}: {field} is {b} in the code, {a} in the model",
                        e.source,
                    )
                )
    seen = {v for v in same.values() if v}
    extracted_kinds = {e.kind for e in code.elements}
    for e in design.elements:
        if e.id in seen or e.status == "planned" or e.external or e.kind not in extracted_kinds:
            continue
        if e.source:
            out.append(_d("element", "missing", e.id, f"{e.name} is in the model but not in the code", e.source))

    drawn = {(r.from_, r.to) for r in design.relations}
    for r in code.relations:
        a, b = same.get(r.from_), same.get(r.to)
        if not (a and b) or a == b or not (in_scope(have.by_id[r.from_]) and in_scope(have.by_id[r.to])):
            continue
        if (a, b) not in drawn:
            message = f"{want.by_id[a].name} → {want.by_id[b].name} is not in the model"
            out.append(_d("relation", "undocumented", f"{a}:{b}", message, r.source))
    found = {(same.get(r.from_), same.get(r.to)) for r in code.relations}
    silent = {same.get(id) for id in unread}
    for r in design.relations:
        if r.source and (r.from_, r.to) not in found and {r.from_, r.to} <= seen and r.from_ not in silent:
            message = f"{want.by_id[r.from_].name} → {want.by_id[r.to].name} is no longer in the code"
            out.append(_d("relation", "missing", f"{r.from_}:{r.to}", message, r.source))

    if design.entities:
        out += _sets("entity", {e.id: e.source for e in design.entities}, {e.id: e.source for e in code.entities})
    if design.operations:
        mine = {f"{o.method} {o.path}": o.source for o in design.operations}
        out += _sets("operation", mine, {f"{o.method} {o.path}": o.source for o in code.operations})
    return out


def _sets(what: Literal["entity", "operation"], want: dict[str, str], have: dict[str, str]) -> list[Difference]:
    if not have:
        return []
    out = [_d(what, "undocumented", k, f"{k} is not in the model", have[k]) for k in have if k not in want]
    return out + [
        _d(what, "missing", k, f"{k} is in the model but not in the code", v)
        for k, v in want.items()
        if k not in have and v
    ]


def _d(what: str, change: str, id: str, message: str, source: str) -> Difference:
    return Difference.model_validate(
        {"what": what, "change": change, "id": id, "message": message, "source": source or ""}
    )


def drift(design: Model, tree: SourceTree, only: list[str] | None = None) -> Drift:
    x = extract(tree, design.name, only)
    return Drift(differences=compare(design, x.model, x.unread), found=x.model, warnings=x.warnings)
