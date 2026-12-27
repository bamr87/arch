"""Comparing the design with what the code says, so the diagram cannot quietly go stale."""

from __future__ import annotations

from collections.abc import Collection
from typing import Literal

from pydantic import BaseModel, Field

from .edit import home_for, remove_elements, remove_entity
from .extract import SourceTree, extract
from .model import Element, Index, Model, slug
from .store import parse

FIELDS = ("type", "technology", "image", "port", "replicas")


class Difference(BaseModel):
    what: Literal["element", "relation", "entity", "operation"]
    change: Literal["undocumented", "missing", "changed"]
    id: str
    message: str
    source: str = ""
    field: str = Field("", description="The field that differs, for an element that changed.")


class Drift(BaseModel):
    differences: list[Difference]
    found: Model
    warnings: list[str]


def _same(design: Model, code: Model) -> dict[str, str | None]:
    """Which element of the design each element of the code is, if any."""
    ids = {e.id for e in design.elements}
    names = {slug(e.name): e.id for e in design.elements}
    # A thing keeps its identity by id, or by name when the design calls it something nicer.
    same = {e.id: e.id if e.id in ids else names.get(slug(e.name)) or names.get(slug(e.id)) for e in code.elements}
    # The one system wrapped around everything is the same system, whatever each side calls it.
    ours = [e.id for e in design.elements if e.kind == "system" and not e.external]
    theirs = [e.id for e in code.elements if e.kind == "system" and not e.external]
    if len(ours) == len(theirs) == 1:
        same[theirs[0]] = ours[0]
    return same


def compare(design: Model, code: Model, unread: Collection[str] = ()) -> list[Difference]:
    """`undocumented`: in the code only. `missing`: in the design only, and not marked planned.

    `unread` names elements whose code was not available. Nothing is said about their relations.
    """
    out: list[Difference] = []
    want, have = Index(design), Index(code)
    same = _same(design, code)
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
                        field,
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


def _d(what: str, change: str, id: str, message: str, source: str, field: str = "") -> Difference:
    return Difference.model_validate(
        {"what": what, "change": change, "id": id, "message": message, "source": source or "", "field": field}
    )


def adopt(design: Model, code: Model, differences: Collection[Difference]) -> Model:
    """The design with the code's side of these differences taken over. `code` is `Drift.found`."""
    m = design.model_copy(deep=True)
    same = _same(design, code)
    chosen = {(d.what, d.change, d.id, d.field) for d in differences}

    def new(what: str, id: str) -> bool:
        return (what, "undocumented", id, "") in chosen

    for e in code.elements:
        target = same[e.id]
        if target is None:
            if not new("element", e.id):
                continue
            home = None if e.kind == "node" else home_for(m, e.kind)
            places = [p for x in e.runs_on if (p := same.get(x))]
            m.elements.append(e.model_copy(update={"parent": same.get(e.parent or "") or home, "runs_on": places}))
            same[e.id] = e.id
            continue
        mine = next(x for x in m.elements if x.id == target)
        for field in FIELDS:
            if ("element", "changed", target, field) in chosen and getattr(e, field) not in (None, ""):
                setattr(mine, field, getattr(e, field))
    known = {r.key for r in m.relations}
    for r in code.relations:
        a, b = same.get(r.from_), same.get(r.to)
        if a and b and new("relation", f"{a}:{b}"):
            r = r.model_copy(update={"from_": a, "to": b})
            if r.key not in known:
                m.relations.append(r)
    m.entities += [
        x.model_copy(update={"store": same.get(x.store or "")}, deep=True) for x in code.entities if new("entity", x.id)
    ]
    for o in code.operations:
        if new("operation", f"{o.method} {o.path}") and (owner := same.get(o.element)):
            m.operations.append(o.model_copy(update={"element": owner}))

    gone = {(d.what, d.id) for d in differences if d.change == "missing"}
    m.relations = [r for r in m.relations if not (r.source and ("relation", f"{r.from_}:{r.to}") in gone)]
    m.operations = [o for o in m.operations if not (o.source and ("operation", f"{o.method} {o.path}") in gone)]
    for what, id in gone:
        if what == "entity":
            remove_entity(m, id)
    remove_elements(m, [id for what, id in gone if what == "element"])
    _drop_dangling(m)
    return parse(m.document())


def _drop_dangling(m: Model) -> None:
    """What was taken over may point at parts that were left out."""
    fields = {f"{x.id}.{f.name}" for x in m.entities for f in x.fields}
    entities = {x.id for x in m.entities}
    for x in m.entities:
        for f in x.fields:
            f.ref = f.ref if f.ref in fields else None
    for o in m.operations:
        o.request = o.request if o.request in entities else None
        o.response = o.response if o.response in entities else None


def drift(design: Model, tree: SourceTree, only: list[str] | None = None) -> Drift:
    x = extract(tree, design.name, only)
    return Drift(differences=compare(design, x.model, x.unread), found=x.model, warnings=x.warnings)
