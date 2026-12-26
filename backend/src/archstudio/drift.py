"""Comparing the design with what the code says, so the diagram cannot quietly go stale."""

from __future__ import annotations

from collections.abc import Collection
from typing import Literal

from pydantic import BaseModel, Field

from .edit import home_for, remove_elements, remove_entity
from .extract import EXTRACTORS, SourceTree, extract
from .model import STORES, Element, Index, Model, slug
from .store import parse

FIELDS = ("type", "technology", "image", "port", "replicas")


class Difference(BaseModel):
    what: Literal["element", "relation", "entity", "operation", "decision"]
    change: Literal["undocumented", "missing", "changed"]
    id: str
    message: str
    source: str = ""
    field: str = Field("", description="The field that differs, for an element that changed.")


class Drift(BaseModel):
    differences: list[Difference]
    found: Model
    warnings: list[str]
    unread: list[str] = Field(default_factory=list, description="Elements whose code was not there to read.")


def matches(design: Model, code: Model) -> dict[str, str | None]:
    """Which element of the design each element of the code is, if any. No two are the same one."""
    by_id = {e.id: e for e in design.elements}
    same: dict[str, str | None] = dict.fromkeys(e.id for e in code.elements)
    taken: set[str] = set()

    def pair(theirs: Element, ours: Element) -> None:
        same[theirs.id] = ours.id
        taken.add(ours.id)

    # The one system wrapped around everything is the same system, whatever each side calls it.
    ours = [e for e in design.elements if e.kind == "system" and not e.external]
    theirs = [e for e in code.elements if e.kind == "system" and not e.external]
    if len(ours) == len(theirs) == 1:
        pair(theirs[0], ours[0])
    # A thing keeps its identity by id, or by name when the design calls it something nicer.
    for e in code.elements:
        if same[e.id] is None and e.id in by_id and e.id not in taken and _alike(e, by_id[e.id]):
            pair(e, by_id[e.id])
    names: dict[str, list[Element]] = {}
    for x in design.elements:
        names.setdefault(slug(x.name), []).append(x)
    # Containers go first, because a name says which module it is only inside its container.
    for e in sorted(code.elements, key=lambda e: e.kind == "component"):
        if same[e.id] is not None:
            continue
        for x in [*names.get(slug(e.name), []), *names.get(slug(e.id), [])]:
            inside = "component" not in (e.kind, x.kind) or same.get(e.parent or "") == x.parent
            if x.id not in taken and _alike(e, x) and inside:
                pair(e, x)
                break
    # Or by the file it comes from, when that file has only one of its kind that is still without a partner.
    places: dict[tuple[str, str, str], tuple[list[Element], list[Element]]] = {}
    for n, elements in enumerate((code.elements, design.elements)):
        for e in elements:
            if e.source and (same[e.id] is None if n == 0 else e.id not in taken):
                places.setdefault((e.source, e.kind, e.type), ([], []))[n].append(e)
    for left, right in places.values():
        if len(left) == len(right) == 1:
            pair(left[0], right[0])
    return same


def _alike(a: Element, b: Element) -> bool:
    # Where a container ends and a module begins is a matter of view. A system or a place is something else.
    return a.kind == b.kind or {a.kind, b.kind} == {"container", "component"}


def compare(design: Model, code: Model, unread: Collection[str] = (), *, whole: bool = False) -> list[Difference]:
    """`undocumented`: in the code only. `missing`: in the design only, and not marked planned.

    `unread` names elements whose code was not available. Nothing is said about their relations.
    A design without data, operations, decisions or the parts of a container says nothing about them, unless it
    is meant to be `whole`.
    """
    out: list[Difference] = []
    want, have = Index(design), Index(code)
    same = matches(design, code)
    detailed = {e.parent for e in design.elements if e.kind == "component"}

    def in_scope(e: Element) -> bool:
        # Components are compared only inside containers the design describes at that level.
        return whole or e.kind != "component" or same.get(e.parent or "") in detailed

    for e in code.elements:
        target = same[e.id]
        if target is None:
            if in_scope(e):
                out.append(_d("element", "undocumented", e.id, f"{e.name} ({e.kind}) is not in the model", e.source))
            continue
        mine = want.by_id[target]
        for field in FIELDS:
            a, b = getattr(mine, field), getattr(e, field)
            # What a store is shows in its image. The role of something that runs is a guess, and a person knows better.
            guessed = field == "type" and not {a, b} & STORES
            if a not in (None, "") and b not in (None, "") and a != b and not guessed:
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

    if design.entities or whole:
        out += _sets("entity", {e.id: e.source for e in design.entities}, {e.id: e.source for e in code.entities})
    if design.operations or whole:
        mine = {f"{o.method} {o.path}": o.source for o in design.operations}
        out += _sets("operation", mine, {f"{o.method} {o.path}": o.source for o in code.operations})
    if design.decisions or whole:
        out += _sets("decision", {d.id: d.source for d in design.decisions}, {d.id: d.source for d in code.decisions})
        status = {d.id: d.status for d in design.decisions}
        for x in code.decisions:
            if (now := status.get(x.id, x.status)) != x.status:
                message = f"{x.title}: status is {x.status} in the record, {now} in the model"
                out.append(_d("decision", "changed", x.id, message, x.source, "status"))
    return out


def _sets(
    what: Literal["entity", "operation", "decision"], want: dict[str, str], have: dict[str, str]
) -> list[Difference]:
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


def settle(design: Model, d: Drift, *, whole: bool = False) -> tuple[Model, Drift]:
    """The design with the code's side of every difference in `d`, and what is left after that."""
    # Relations of an element show up once the element is there, so it takes a few rounds.
    while d.differences and (changed := adopt(design, d.found, d.differences)) != design:
        design = changed
        d = d.model_copy(update={"differences": compare(design, d.found, d.unread, whole=whole)})
    return design, d


def adopt(design: Model, code: Model, differences: Collection[Difference]) -> Model:
    """The design with the code's side of these differences taken over. `code` is `Drift.found`."""
    m = design.model_copy(deep=True)
    same = matches(design, code)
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
            id = _free(e, {x.id for x in m.elements})
            m.elements.append(
                e.model_copy(update={"id": id, "parent": same.get(e.parent or "") or home, "runs_on": places})
            )
            same[e.id] = id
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
    for x in code.decisions:
        if new("decision", x.id) or ("decision", "changed", x.id, "status") in chosen:
            mine = next((d for d in m.decisions if d.id == x.id), None)
            about = mine.elements if mine else [i for e in x.elements if (i := same.get(e))]
            at = m.decisions.index(mine) if mine else len(m.decisions)
            m.decisions[at : at + 1] = [x.model_copy(update={"elements": about}, deep=True)]

    gone = {(d.what, d.id) for d in differences if d.change == "missing"}
    m.decisions = [d for d in m.decisions if not (d.source and ("decision", d.id) in gone)]
    m.relations = [r for r in m.relations if not (r.source and ("relation", f"{r.from_}:{r.to}") in gone)]
    m.operations = [o for o in m.operations if not (o.source and ("operation", f"{o.method} {o.path}") in gone)]
    for what, id in gone:
        if what == "entity":
            remove_entity(m, id)
    remove_elements(m, [id for what, id in gone if what == "element"])
    _drop_dangling(m)
    return parse(m.document())


def _free(e: Element, used: Collection[str]) -> str:
    """The element's id, or one like it when the design has given that to something else."""
    tries = [e.id, f"{e.id[:60]}-{e.type}", *(f"{e.id[:60]}-{e.type}-{n}" for n in range(2, len(used) + 3))]
    return next(x for x in tries if x not in used)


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


def drift(design: Model, tree: SourceTree, only: list[str] | None = None, *, whole: bool = False) -> Drift:
    if only is None and any(e.kind in ("container", "component") for e in design.elements):
        # This is the inside of one system. Its repository can have the registry of a landscape too.
        only = [k for k in EXTRACTORS if k != "fleet"]
    x = extract(tree, design.name, only)
    differences = compare(design, x.model, x.unread, whole=whole)
    return Drift(differences=differences, found=x.model, warnings=x.warnings, unread=x.unread)
