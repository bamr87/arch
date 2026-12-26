"""Changes to a model, as data. A person, a script and an agent all edit through these.

Each edit keeps every reference valid: a rename is carried everywhere the old id was named, and
what pointed at something removed goes with it. All edits of one call apply, or none does.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError

from . import checks
from .model import (
    STORES,
    Constraint,
    Decision,
    Doc,
    Element,
    Entity,
    EntityField,
    Flow,
    Index,
    Model,
    Operation,
    Quality,
    Relation,
    View,
    slug,
)
from .store import parse
from .views import default_views

Section = Literal[
    "elements",
    "relations",
    "entities",
    "fields",
    "operations",
    "flows",
    "views",
    "decisions",
    "qualities",
    "constraints",
]
OF: dict[str, type[Doc]] = {
    "elements": Element,
    "relations": Relation,
    "entities": Entity,
    "operations": Operation,
    "flows": Flow,
    "views": View,
    "decisions": Decision,
    "qualities": Quality,
    "constraints": Constraint,
}
KEYED = ("relations", "operations")
KEY = "The item's id. A relation is `from:kind:to`, an operation is `element:METHOD:/path`, a field is `entity.field`."


class EditError(ValueError):
    """An edit that cannot be applied, with the reason."""


class Describe(Doc):
    """Change what the model says about itself."""

    op: Literal["describe"]
    name: str | None = None
    description: str | None = None
    owner: str | None = None


class Put(Doc):
    """Add an item, or change only the named fields of the one that is there."""

    op: Literal["put"]
    section: Section
    id: str = Field("", description=f"{KEY} Leave it out to add something and have an id made from its name.")
    fields: dict[str, Any] = Field(description="Fields of the item, as in the model schema.")


class Remove(Doc):
    """Remove an item, everything inside it, and everything that pointed at it."""

    op: Literal["remove"]
    section: Section
    id: str = Field(description=KEY)


class Rename(Doc):
    """Give an item another id, everywhere it is named."""

    op: Literal["rename"]
    section: Section
    id: str = Field(description=KEY)
    to: str = Field(description="The new id. For a field, its new name.")


class Accept(Doc):
    """Accept a finding of the checks on purpose. The reason is kept in the model."""

    op: Literal["accept"]
    finding: str = Field(description="The `key` of the finding.")
    reason: str = Field(min_length=1)


class Reopen(Doc):
    """Take back the acceptance of a finding."""

    op: Literal["reopen"]
    finding: str


Edit = Annotated[Describe | Put | Remove | Rename | Accept | Reopen, Field(discriminator="op")]


def apply(model: Model, edits: Iterable[Edit]) -> Model:
    """A changed copy of the model. Raises EditError, or ModelError when the result does not hold together."""
    out = model.model_copy(deep=True)
    for n, e in enumerate(edits, 1):
        try:
            _DO[type(e)](out, e)
        except ValidationError as x:
            problems = "; ".join(f"{'.'.join(map(str, p['loc']))}: {p['msg']}" for p in x.errors())
            raise EditError(f"edit {n} ({e.op}): {problems}") from x
        except EditError as x:
            raise EditError(f"edit {n} ({e.op}): {x}") from x
    return parse(out.document())


def _describe(m: Model, e: Describe) -> None:
    for name in ("name", "description", "owner"):
        if (value := getattr(e, name)) is not None:
            setattr(m, name, value)


def _put(m: Model, e: Put) -> None:
    if e.section == "fields":
        return _put_field(m, e)
    if e.section == "views" and not m.views:
        # A suggested view is written into the model the first time one of them changes.
        m.views = default_views(m)
    items, fields = getattr(m, e.section), dict(e.fields)
    if e.section in KEYED:
        key = e.id or _key(m, e.section, fields)
    else:
        if e.id and fields.get("id", e.id) != e.id:
            raise EditError("use rename to change an id, so that everything follows")
        key = e.id or str(fields.get("id") or "")
    at = _find(items, key)
    if at is not None:
        items[at] = OF[e.section].model_validate({**items[at].model_dump(by_alias=True), **fields})
        return None
    if e.section in KEYED:
        if e.id:
            raise EditError(f"there is no '{e.id}' in {e.section}")
    else:
        label = str(fields.get("name") or fields.get("title") or fields.get("attribute") or e.section)
        fields["id"] = key or free_id((x.id for x in items), label)
    if e.section == "elements":
        fields.setdefault("name", fields["id"])
        if fields.get("parent") is None:
            fields["parent"] = home_for(m, str(fields.get("kind")))
    items.append(OF[e.section].model_validate(fields))
    return None


def _put_field(m: Model, e: Put) -> None:
    entity, name = _entity_field(m, e.id)
    if e.fields.get("name", name) != name:
        raise EditError("use rename to change a field's name, so that foreign keys follow")
    at = next((i for i, f in enumerate(entity.fields) if f.name == name), None)
    have = entity.fields[at].model_dump() if at is not None else {"name": name}
    field = EntityField.model_validate({**have, **e.fields})
    if at is None:
        entity.fields.append(field)
    else:
        entity.fields[at] = field


def _remove(m: Model, e: Remove) -> None:
    if e.section == "fields":
        entity, name = _entity_field(m, e.id)
        if name not in {f.name for f in entity.fields}:
            raise EditError(f"'{entity.id}' has no field '{name}'")
        entity.fields = [f for f in entity.fields if f.name != name]
        _repoint(m, e.id, None)
        return
    if _find(getattr(m, e.section), e.id) is None:
        raise EditError(f"there is no '{e.id}' in {e.section}")
    if e.section == "elements":
        remove_elements(m, [e.id])
    elif e.section == "entities":
        remove_entity(m, e.id)
    else:
        setattr(m, e.section, [x for x in getattr(m, e.section) if _id(x) != e.id])


def _rename(m: Model, e: Rename) -> None:
    if e.section == "fields":
        entity, name = _entity_field(m, e.id)
        if name not in {f.name for f in entity.fields}:
            raise EditError(f"'{entity.id}' has no field '{name}'")
        for f in entity.fields:
            if f.name == name:
                f.name = e.to
        _repoint(m, e.id, f"{entity.id}.{e.to}")
        return
    if e.section in KEYED:
        raise EditError("its id is made of what it says; put the new value of that field instead")
    items = getattr(m, e.section)
    at = _find(items, e.id)
    if at is None:
        raise EditError(f"there is no '{e.id}' in {e.section}")
    if e.to != e.id and _find(items, e.to) is not None:
        raise EditError(f"'{e.to}' is already used in {e.section}")
    if e.section == "elements":
        rename_element(m, e.id, e.to)
        return
    items[at].id = e.to
    if e.section == "entities":
        for x in m.entities:
            for f in x.fields:
                if f.ref and f.ref.split(".")[0] == e.id:
                    f.ref = f"{e.to}.{f.ref.split('.', 1)[1]}"
        for o in m.operations:
            o.request = e.to if o.request == e.id else o.request
            o.response = e.to if o.response == e.id else o.response


def _accept(m: Model, e: Accept) -> None:
    known = {f.key for f in checks.run(m)}
    if e.finding not in known:
        raise EditError(f"the checks have no finding '{e.finding}'")
    m.accepted[e.finding] = e.reason


def _reopen(m: Model, e: Reopen) -> None:
    if m.accepted.pop(e.finding, None) is None:
        raise EditError(f"'{e.finding}' was not accepted")


_DO: dict[type, Callable[[Model, Any], None]] = {
    Describe: _describe,
    Put: _put,
    Remove: _remove,
    Rename: _rename,
    Accept: _accept,
    Reopen: _reopen,
}


# --------------------------------------------------------------------------- what the edits are made of


def _id(x: Any) -> str:
    return x.key if isinstance(x, Relation | Operation) else x.id


def _find(items: list[Any], key: str) -> int | None:
    return next((i for i, x in enumerate(items) if _id(x) == key), None)


def _key(m: Model, section: str, fields: dict[str, Any]) -> str:
    if section == "operations":
        return f"{fields.get('element')}:{fields.get('method')}:{fields.get('path')}"
    a, b = str(fields.get("from") or ""), str(fields.get("to") or "")
    if not fields.get("kind"):
        between = [r for r in m.relations if (r.from_, r.to) == (a, b)]
        if len(between) == 1:
            return between[0].key
        by = Index(m).by_id
        if missing := [x for x in (a, b) if x not in by]:
            raise EditError(f"no element has the id '{missing[0]}'")
        fields["kind"] = likely_kind(by[a], by[b])
    return f"{a}:{fields['kind']}:{b}"


def _entity_field(m: Model, key: str) -> tuple[Entity, str]:
    entity_id, _, name = key.partition(".")
    entity = next((x for x in m.entities if x.id == entity_id), None)
    if entity is None or not name:
        raise EditError(f"'{key}' is not an entity.field; no entity has the id '{entity_id}'" if name else KEY)
    return entity, name


def _repoint(m: Model, old: str, new: str | None) -> None:
    for x in m.entities:
        for f in x.fields:
            if f.ref == old:
                f.ref = new


def free_id(taken: Iterable[str], name: str) -> str:
    used, base = set(taken), slug(name)[:70]
    out, n = base, 2
    while out in used:
        out, n = f"{base}-{n}", n + 1
    return out


def home_for(m: Model, kind: str) -> str | None:
    """Where a new element of this kind goes when nobody says."""
    level = {"component": "container", "container": "system"}.get(kind)
    return next((e.id for e in m.elements if level and e.kind == level and not e.external), None)


def likely_kind(a: Element, b: Element) -> str:
    """What a new relation most likely means."""
    if b.type == "queue":
        return "publishes"
    if a.type == "queue":
        return "subscribes"
    if b.type in STORES:
        return "uses"
    if a.kind == b.kind == "component":
        return "depends"
    return "uses" if a.kind == "person" else "calls"


def remove_elements(m: Model, ids: Iterable[str]) -> None:
    index = Index(m)
    gone = {x for id in ids for x in (id, *(d.id for d in index.descendants(id)))}
    m.elements = [e for e in m.elements if e.id not in gone]
    for e in m.elements:
        e.runs_on = [x for x in e.runs_on if x not in gone]
    m.relations = [r for r in m.relations if not {r.from_, r.to} & gone]
    for x in m.entities:
        x.store = None if x.store in gone else x.store
    m.operations = [o for o in m.operations if o.element not in gone]
    for f in m.flows:
        f.steps = [s for s in f.steps if not {s.from_, s.to} & gone]
    m.views = [v for v in m.views if v.scope not in gone]
    for v in m.views:
        v.include = [x for x in v.include if x not in gone]
    for item in (*m.decisions, *m.qualities):
        item.elements = [x for x in item.elements if x not in gone]
    m.constraints = [c for c in m.constraints if not {c.source.id, c.source.under, c.target.id, c.target.under} & gone]


def rename_element(m: Model, old: str, new: str) -> None:
    def swap(id: Any) -> Any:
        return new if id == old else id

    for e in m.elements:
        e.id, e.parent, e.runs_on = swap(e.id), swap(e.parent), [swap(x) for x in e.runs_on]
    for r in m.relations:
        r.from_, r.to = swap(r.from_), swap(r.to)
    for x in m.entities:
        x.store = swap(x.store)
    for o in m.operations:
        o.element = swap(o.element)
    for f in m.flows:
        for s in f.steps:
            s.from_, s.to = swap(s.from_), swap(s.to)
    for v in m.views:
        v.scope, v.include = swap(v.scope), [swap(x) for x in v.include]
        v.positions = {"/".join(swap(x) for x in k.split("/")): at for k, at in v.positions.items()}
    for item in (*m.decisions, *m.qualities):
        item.elements = [swap(x) for x in item.elements]
    for c in m.constraints:
        for s in (c.source, c.target):
            s.id, s.under = swap(s.id), swap(s.under)
    # A finding is named after its rule and its elements, so what was accepted stays accepted.
    m.accepted = {
        "".join(x if i == 0 else swap(x) for i, x in enumerate(re.split(r"([+:])", key))): why
        for key, why in m.accepted.items()
    }


def remove_entity(m: Model, id: str) -> None:
    m.entities = [x for x in m.entities if x.id != id]
    for x in m.entities:
        for f in x.fields:
            if f.ref and f.ref.split(".")[0] == id:
                f.ref = None
    for o in m.operations:
        o.request = None if o.request == id else o.request
        o.response = None if o.response == id else o.response
