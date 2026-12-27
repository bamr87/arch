"""What changed between two versions of a design, what it means for others, and whether a decision says why.

This is the change control of an architecture: a pull request shows it before a merge, and the public site
keeps the list of what was published. `drift` compares a design with code. This compares a design with itself.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field

from .model import ZONE_ORDER, Element, Index, Model

What = Literal["element", "relation", "entity", "operation", "flow", "decision", "quality", "constraint"]
Weight = Literal["breaks", "structure", "detail"]
DATA_ORDER = ("public", "internal", "confidential", "regulated")


class Change(BaseModel):
    what: What
    change: Literal["added", "removed", "changed"]
    id: str
    message: str
    weight: Weight = Field(
        "detail", description="`breaks`: others rely on what is gone. `structure`: the shape of the system."
    )
    elements: list[str] = Field(default_factory=list, description="The parts it is about.")
    decide: bool = Field(False, description="Hard to undo, so a decision should say why.")
    decisions: list[str] = Field(default_factory=list, description="The new or changed decisions that say why.")


class Changes(BaseModel):
    changes: list[Change] = Field(default_factory=list)

    @computed_field(description="Changes that are hard to undo and that no decision explains.")
    @property
    def unexplained(self) -> list[str]:
        return [f"{c.what}:{c.id}" for c in self.changes if c.decide and not c.decisions]


def changes(before: Model, after: Model) -> Changes:
    old, new = Index(before), Index(after)
    out: list[Change] = []

    def name(id: str) -> str:
        e = new.by_id.get(id) or old.by_id.get(id)
        return e.name if e else id

    def add(what: What, change: Any, id: str, message: str, weight: Weight = "detail", **more: Any) -> None:
        out.append(Change(what=what, change=change, id=id, message=message, weight=weight, **more))

    for id, a, b in _pairs(before.elements, after.elements):
        e: Element = b or a
        main = e.kind in ("system", "container", "node")
        if not (a and b):
            did = "Added" if b else "Removed"
            made = f" ({e.technology})" if e.technology else ""
            # Somebody else's system is a new thing to depend on. A part inside a container is easy to undo.
            add("element", did.lower(), id, f"{did} {e.kind} {e.name}{made}", "structure" if main else "detail",
                elements=[id], decide=main and e.kind != "node")  # fmt: skip
            continue
        plain: list[str] = []
        for field, weight in ELEMENT_FIELDS.items():
            x, y = getattr(a, field), getattr(b, field)
            if x == y:
                continue
            called = FIELD_NAMES.get(field, field)
            # Saying what was not said before describes the system. It does not change it.
            if weight == "detail" or x in (None, "", []):
                plain.append(called)
                continue
            looser = (field == "zone" and y and ZONE_ORDER.index(y) < ZONE_ORDER.index(x)) or (
                field == "data" and y and DATA_ORDER.index(y) > DATA_ORDER.index(x)
            )
            said = [name(v) if field == "parent" and v else _say(v) for v in (x, y)]
            add("element", "changed", id, f"{e.name}: {called} was {said[0]}, is {said[1]}",
                weight if main else "detail", elements=[id],
                decide=bool(looser) or (main and field in ("technology", "type")))  # fmt: skip
        if plain:
            add("element", "changed", id, f"{e.name}: new {', '.join(plain)}", elements=[id])

    for id, a, b in _pairs(before.relations, after.relations, key=lambda r: r.key):
        r = b or a
        if a and b:
            if (a.label, a.technology, a.encrypted, a.authenticated) != (
                b.label,
                b.technology,
                b.encrypted,
                b.authenticated,
            ):
                add(
                    "relation",
                    "changed",
                    id,
                    f"{name(r.from_)} → {name(r.to)}: described anew",
                    elements=[r.from_, r.to],
                )
            continue
        did = "Added" if b else "Removed"
        ends = [(new if b else old).by_id.get(x) for x in (r.from_, r.to)]
        main = all(x is not None and x.kind != "component" for x in ends)
        add("relation", did.lower(), id, f"{did}: {name(r.from_)} {r.kind} {name(r.to)}", "structure" if main else "detail",
            elements=[r.from_, r.to])  # fmt: skip

    for id, a, b in _pairs(before.operations, after.operations, key=lambda o: o.key):
        o = b or a
        where = f"{o.method} {o.path} of {name(o.element)}"
        if not b:
            add("operation", "removed", id, f"Removed {where}", "breaks", elements=[o.element], decide=True)
        elif not a:
            add("operation", "added", id, f"Added {where}", elements=[o.element])
        elif (a.request, a.response, a.many) != (b.request, b.response, b.many):
            add(
                "operation",
                "changed",
                id,
                f"{where}: takes or answers something else",
                "breaks",
                elements=[o.element],
                decide=True,
            )

    for id, a, b in _pairs(before.entities, after.entities):
        e = b or a
        at = [e.store] if e.store else []
        if not (a and b):
            did = "Added" if b else "Removed"
            add(
                "entity",
                did.lower(),
                id,
                f"{did} data {e.name}",
                "detail" if b else "breaks",
                elements=at,
                decide=not b,
            )
            continue
        mine, theirs = {f.name: f for f in a.fields}, {f.name: f for f in b.fields}
        gone = [n for n in mine if n not in theirs]
        other = [
            f"{n} was {mine[n].type}, is {f.type}" for n, f in theirs.items() if n in mine and f.type != mine[n].type
        ]
        fresh = [n for n in theirs if n not in mine]
        if gone or other:
            said = [*(f"{n} is gone" for n in gone), *other]
            add("entity", "changed", id, f"{e.name}: {', '.join(said)}", "breaks", elements=at, decide=True)
        if fresh:
            add("entity", "changed", id, f"{e.name}: added {', '.join(fresh)}", elements=at)

    for id, a, b in _pairs(before.constraints, after.constraints):
        c = b or a
        did = "Added" if not a else "Removed" if not b else "Changed"
        if a != b:
            add("constraint", did.lower(), id, f"{did} the rule: {c.description}", "structure", decide=bool(a))

    for id, a, b in _pairs(before.decisions, after.decisions):
        d = b or a
        if not a or not b:
            did = "Added" if b else "Removed"
            add("decision", did.lower(), id, f"{did} the decision: {d.title} ({d.status})", elements=d.elements)
        elif a.status != b.status:
            add("decision", "changed", id, f"{d.title}: was {a.status}, is {b.status}", elements=d.elements)
        elif a != b:
            add("decision", "changed", id, f"{d.title}: written anew", elements=d.elements)
    for what, xs, ys in (("flow", before.flows, after.flows), ("quality", before.qualities, after.qualities)):
        for id, a, b in _pairs(xs, ys):
            if a != b:
                did = "Added" if not a else "Removed" if not b else "Changed"
                x = b or a
                label = x.name if what == "flow" else x.scenario
                add(what, did.lower(), id, f"{did} the {'flow' if what == 'flow' else 'goal'}: {label}")

    _explain(out, before, after, new, old)
    order = {"breaks": 0, "structure": 1, "detail": 2}
    return Changes(changes=sorted(out, key=lambda c: order[c.weight]))


ELEMENT_FIELDS: dict[str, Weight] = {
    **{"name": "detail", "description": "detail", "status": "detail", "owner": "detail", "source": "detail"},
    **{"tags": "detail", "env": "detail", "properties": "detail"},
    **{"kind": "structure", "type": "structure", "technology": "structure", "parent": "structure"},
    **{"runs_on": "structure", "external": "structure", "zone": "structure", "data": "structure"},
    **{"image": "detail", "port": "detail", "replicas": "detail"},
}
FIELD_NAMES = {"parent": "its place", "runs_on": "where it runs", "data": "the data it holds", "zone": "trust zone",
               "env": "settings", "source": "place in the code"}  # fmt: skip


def _say(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(value) or "nowhere"
    return "not set" if value in (None, "") else str(value)


def _pairs(before: Iterable[Any], after: Iterable[Any], key: Any = lambda x: x.id) -> list[tuple[str, Any, Any]]:
    a, b = {key(x): x for x in before}, {key(x): x for x in after}
    return [(k, a.get(k), b.get(k)) for k in dict.fromkeys([*a, *b])]


def _explain(found: list[Change], before: Model, after: Model, new: Index, old: Index) -> None:
    """Tie each change that needs one to the decisions that came with it."""
    had = {d.id: d for d in before.decisions}
    fresh = [d for d in after.decisions if d.status != "rejected" and had.get(d.id) != d]
    for c in found:
        if not c.decide:
            continue
        about = set(c.elements)
        for id in c.elements:
            about |= {a.id for index in (new, old) for a in index.ancestors(id) if a.kind == "container"}
        words = {c.id, *(p for p in c.id.split(":") if p.startswith("/"))}
        c.decisions = [
            d.id for d in fresh
            if about & set(d.elements) or any(w in f"{d.title} {d.context} {d.decision} {d.consequences}" for w in words)
        ]  # fmt: skip


HEADINGS = {"breaks": "Breaks for others", "structure": "Shape of the system", "detail": "Details"}


def report(found: Changes, title: str = "What changes in the architecture") -> str:
    """The changes as Markdown, for a pull request."""
    if not found.changes:
        return f"## {title}\n\nNothing.\n"
    lines = [f"## {title}", ""]
    if missing := [c for c in found.changes if c.decide and not c.decisions]:
        lines += ["**These need a decision that says why:**", "", *(f"- {c.message}" for c in missing), ""]
    for heading, rows in in_order(found):
        lines += [f"### {heading}", "", *(f"- {x}" for x in rows[:40])]
        lines += [f"- and {len(rows) - 40} more"] if len(rows) > 40 else []
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def in_order(found: Changes) -> list[tuple[str, list[str]]]:
    """The changes under headings, as a person reads them: what breaks and why first, and repetition in one line."""
    groups: dict[str, list[Change]] = {}
    for c in found.changes:
        groups.setdefault("Decisions" if c.what == "decision" else HEADINGS[c.weight], []).append(c)
    order = [HEADINGS["breaks"], "Decisions", HEADINGS["structure"], HEADINGS["detail"]]
    return [(x, _folded(groups[x])) for x in order if x in groups]


def _folded(rows: list[Change], most: int = 3) -> list[str]:
    """One line for a change, or one for many of the same kind, such as fifty dependencies between modules."""
    alike: dict[str, list[str]] = {}
    for c in rows:
        same, one = _halves(c)
        alike.setdefault(same, []).append(one)
    out: dict[str, None] = {}  # a set that keeps its order
    for c in rows:
        many = alike[_halves(c)[0]]
        if len(many) <= most:
            out[c.message + (f" (decided in {', '.join(c.decisions)})" if c.decisions else "")] = None
        else:
            same = _halves(c)[0]
            what = f"{same} {len(many)} connections inside" if c.what == "relation" else f"{len(many)} parts: {same}"
            out[f"{what}, such as {', '.join(many[:most])}"] = None
    return list(out)


def _halves(c: Change) -> tuple[str, str]:
    """What a change has in common with others of its kind, and what is its own. Only a detail has the first."""
    start, colon, rest = c.message.partition(": ")
    if not colon or c.weight != "detail" or c.what not in ("relation", "element"):
        return c.message, ""
    return (rest, start) if c.what == "element" or c.change == "changed" else (start, rest)
