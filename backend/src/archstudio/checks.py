"""Judging a model: built-in rules, the model's own constraints, and a STRIDE pass.

A finding always says what is wrong, where, and what to do about it. A rule fires only on what
the model states: when a fact is missing the rule stays quiet or asks for the fact, it never
guesses. There is no overall score, because a number would hide which finding matters.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Callable, Iterator
from typing import Literal

from pydantic import BaseModel, computed_field

from .model import COMPUTE, STORES, ZONE_ORDER, Element, Index, Model, is_secret

Severity = Literal["error", "warning", "info"]


class Finding(BaseModel):
    rule: str
    severity: Severity
    message: str
    fix: str
    elements: list[str]
    relation: str | None = None
    accepted: str | None = None

    @computed_field(description="Stable name of this finding, used to accept it.")
    @property
    def key(self) -> str:
        return f"{self.rule}:{self.relation or '+'.join(self.elements)}"


class Rule(BaseModel):
    id: str
    severity: Severity
    title: str
    why: str


# The elements, the message, the fix, the relation when it is about one, and a severity other than the rule's.
Found = tuple[list[str], str, str, str | None] | tuple[list[str], str, str, str | None, Severity]
RULES: dict[str, tuple[Rule, Callable[[Model, Index], Iterator[Found]]]] = {}


# Rules whose findings say where a system is weak. They are for its owner, and stay off a public page.
SECURITY = frozenset({"exposed-store", "zone-skip", "plaintext", "literal-secret"})


def rule(id: str, severity: Severity, title: str, why: str) -> Callable:
    def register(fn: Callable[[Model, Index], Iterator[Found]]) -> Callable:
        RULES[id] = (Rule(id=id, severity=severity, title=title, why=why), fn)
        return fn

    return register


def run(model: Model) -> list[Finding]:
    index = Index(model)
    out = [
        Finding(
            rule=r.id,
            severity=other[0] if other else r.severity,
            elements=ids,
            message=message,
            fix=fix,
            relation=relation,
        )
        for r, fn in RULES.values()
        for ids, message, fix, relation, *other in fn(model, index)
    ]
    out += _constraints(model, index)
    for f in out:
        f.accepted = model.accepted.get(f.key)
    order = {"error": 0, "warning": 1, "info": 2}
    return sorted(out, key=lambda f: (f.accepted is not None, order[f.severity], f.rule, f.elements))


def open_counts(model: Model) -> dict[str, int]:
    """How many findings of each severity nobody has accepted."""
    counts: dict[str, int] = {}
    for f in run(model):
        if f.accepted is None:
            counts[f.severity] = counts.get(f.severity, 0) + 1
    return counts


def _constraints(model: Model, index: Index) -> Iterator[Finding]:
    for c in model.constraints:
        for r in model.relations:
            if not index.matches(r.from_, c.source):
                continue
            hit = index.matches(r.to, c.target)
            if hit != c.allow:
                a, b = index.by_id[r.from_].name, index.by_id[r.to].name
                yield Finding(
                    rule=c.id,
                    severity=c.severity,
                    elements=[r.from_, r.to],
                    relation=r.key,
                    message=f"{a} → {b}: {c.description}",
                    fix="Reroute the relation, or change the constraint if the design has moved on.",
                )


# --------------------------------------------------------------------------- structure


@rule(
    "dependency-cycle",
    "error",
    "Dependency cycle",
    "Parts that need each other cannot be built, released or understood one at a time.",
)
def _cycle(model: Model, index: Index) -> Iterator[Found]:
    kinds = {"calls", "uses", "depends"}
    graph: dict[str, set[str]] = defaultdict(set)
    for r in model.relations:
        if r.kind in kinds and index.by_id[r.from_].parent == index.by_id[r.to].parent:
            graph[r.from_].add(r.to)
    for group in _components(graph):
        loop = _shortest_loop(graph, group)
        names = " → ".join(index.by_id[i].name for i in [*loop, loop[0]])
        yield (
            group,
            f"{len(group)} parts depend on each other. The shortest loop is {names}"
            if len(group) > len(loop)
            else f"{names} is a loop",
            "Move what they share into a third part, or invert one side.",
            None,
            # Modules of one program are still released together.
            "warning" if index.by_id[group[0]].kind == "component" else "error",
        )


def _components(graph: dict[str, set[str]]) -> list[list[str]]:
    """Strongly connected components of two or more (Tarjan, iterative)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    out: list[list[str]] = []
    for root in sorted(graph):
        if root in index:
            continue
        work = [(root, iter(sorted(graph[root])))]
        index[root] = low[root] = len(index)
        stack.append(root)
        on.add(root)
        while work:
            node, rest = work[-1]
            nxt = next(rest, None)
            if nxt is not None:
                if nxt not in index:
                    index[nxt] = low[nxt] = len(index)
                    stack.append(nxt)
                    on.add(nxt)
                    work.append((nxt, iter(sorted(graph.get(nxt, ())))))
                elif nxt in on:
                    low[node] = min(low[node], index[nxt])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                group = []
                while True:
                    top = stack.pop()
                    on.discard(top)
                    group.append(top)
                    if top == node:
                        break
                if len(group) > 1:
                    out.append(sorted(group))
    return out


def _shortest_loop(graph: dict[str, set[str]], group: list[str]) -> list[str]:
    """A way round that exists, the shortest there is: the easiest one to cut."""
    inside, best = set(group), []
    for start in group:
        came: dict[str, str] = {}
        queue = deque([start])
        while queue and start not in came:
            node = queue.popleft()
            for nxt in sorted(graph.get(node, set()) & inside - came.keys()):
                came[nxt] = node
                queue.append(nxt)
        path = [came[start]]
        while path[-1] != start:
            path.append(came[path[-1]])
        if not best or len(path) < len(best):
            best = path[::-1]
    return best


@rule(
    "shared-database",
    "warning",
    "Database shared between services",
    "Two services on one database share its schema, so neither can change it alone.",
)
def _shared_database(model: Model, index: Index) -> Iterator[Found]:
    users: dict[str, set[str]] = defaultdict(set)
    for r in model.relations:
        source, target = index.by_id[r.from_], index.by_id[r.to]
        if target.type == "database" and source.type == "service" and not target.external:
            users[target.id].add(source.id)
    for db, services in users.items():
        if len(services) > 1:
            names = ", ".join(sorted(index.by_id[s].name for s in services))
            yield (
                [db, *sorted(services)],
                f"{index.by_id[db].name} is used directly by {len(services)} services: {names}",
                "Give the data one owner and let the others go through its API or its events.",
                None,
            )


@rule(
    "orphan",
    "warning",
    "Nothing connects to it",
    "A part with no relations is either unused or not modelled yet.",
)
def _orphan(model: Model, index: Index) -> Iterator[Found]:
    linked = {x for r in model.relations for x in (r.from_, r.to)}
    linked |= {a.id for x in list(linked) for a in index.ancestors(x)}
    if not model.relations:
        return
    for e in model.elements:
        if e.kind in ("container", "person") and e.id not in linked and e.type not in ("pipeline", "cli"):
            yield [e.id], f"{e.name} has no relation to anything", "Connect it, or remove it.", None


@rule(
    "hub",
    "info",
    "Everything goes through it",
    "A part most others depend on is where change is slowest and an outage is widest.",
)
def _hub(model: Model, index: Index) -> Iterator[Found]:
    callers: dict[str, set[str]] = defaultdict(set)
    for r in model.relations:
        if index.by_id[r.to].kind == "container" and index.by_id[r.from_].kind == "container":
            callers[r.to].add(r.from_)
    total = sum(e.kind == "container" for e in model.elements)
    for target, xs in callers.items():
        if len(xs) >= 6 and len(xs) >= total * 0.4:
            yield (
                [target],
                f"{index.by_id[target].name} is used by {len(xs)} of {total} containers",
                "Check that it does one job. Record the decision if it is meant to be central.",
                None,
            )


# --------------------------------------------------------------------------- running it


@rule(
    "single-instance",
    "warning",
    "One instance in a request path",
    "When the only instance stops, everything that calls it stops too.",
)
def _single(model: Model, index: Index) -> Iterator[Found]:
    called = {r.to for r in model.relations if r.kind in ("calls", "uses", "reads", "writes")}
    for e in model.elements:
        if e.kind == "container" and e.replicas == 1 and e.id in called and not e.external and e.type in COMPUTE:
            yield (
                [e.id],
                f"{e.name} runs as one instance and others call it",
                "Run two or more, or accept the finding with the reason.",
                None,
            )


@rule(
    "deprecated-in-use",
    "warning",
    "Deprecated part still in use",
    "New work keeps landing on something that is meant to go away.",
)
def _deprecated(model: Model, index: Index) -> Iterator[Found]:
    for r in model.relations:
        a, b = index.by_id[r.from_], index.by_id[r.to]
        if b.status == "deprecated" and a.status != "deprecated":
            yield (
                [a.id, b.id],
                f"{a.name} still depends on {b.name}, which is deprecated",
                "Plan its replacement.",
                r.key,
            )


@rule(
    "sync-chain",
    "info",
    "Long chain of synchronous calls",
    "Latency adds up along the chain and availability multiplies down it.",
)
def _chain(model: Model, index: Index) -> Iterator[Found]:
    after: dict[str, list[str]] = defaultdict(list)
    for r in model.relations:
        if r.kind == "calls" and index.by_id[r.from_].type in COMPUTE and index.by_id[r.to].type in COMPUTE:
            after[r.from_].append(r.to)
    starts = set(after) - {b for xs in after.values() for b in xs}
    for start in sorted(starts):
        best: list[str] = []
        stack = [[start]]
        budget = 5000
        while stack and budget:
            budget -= 1
            path = stack.pop()
            best = max(best, path, key=len)
            stack += [[*path, n] for n in after[path[-1]] if n not in path]
        if len(best) >= 5:
            names = " → ".join(index.by_id[i].name for i in best)
            yield best, f"{len(best) - 1} calls in a row: {names}", "Make a step asynchronous, or cache a result.", None


# --------------------------------------------------------------------------- security


@rule(
    "exposed-store",
    "error",
    "Datastore in a public zone",
    "A store the internet can reach is one leaked credential away from a breach.",
)
def _exposed(model: Model, index: Index) -> Iterator[Found]:
    for e in model.elements:
        if e.type in STORES and e.data != "public" and index.zone(e.id) == "public":
            yield [e.id], f"{e.name} sits in the public zone", "Move it to a private or restricted zone.", None


@rule(
    "zone-skip",
    "warning",
    "Relation that jumps a trust zone",
    "Traffic from the public zone straight to a restricted one skips the layer meant to check it.",
)
def _zone_skip(model: Model, index: Index) -> Iterator[Found]:
    for r in model.relations:
        a, b = index.zone(r.from_), index.zone(r.to)
        if a and b and ZONE_ORDER.index(b) - ZONE_ORDER.index(a) >= 2 and index.by_id[r.from_].kind != "person":
            x, y = index.by_id[r.from_].name, index.by_id[r.to].name
            yield (
                [r.from_, r.to],
                f"{x} ({a}) reaches {y} ({b}) directly",
                "Put a gateway or service between them.",
                r.key,
            )


@rule(
    "plaintext",
    "error",
    "Sensitive data in the clear",
    "Confidential data on an unencrypted connection can be read by anyone on the path.",
)
def _plaintext(model: Model, index: Index) -> Iterator[Found]:
    sensitive = {"confidential", "regulated"}
    for r in model.relations:
        a, b = index.by_id[r.from_], index.by_id[r.to]
        if r.encrypted is False and (a.data in sensitive or b.data in sensitive):
            yield [a.id, b.id], f"{a.name} → {b.name} carries sensitive data unencrypted", "Use TLS.", r.key


@rule(
    "literal-secret",
    "error",
    "Secret written in the model",
    "The model is committed and shared. A value in it is a leaked value.",
)
def _secret(model: Model, index: Index) -> Iterator[Found]:
    for e in model.elements:
        for name, value in e.env.items():
            if value and not value.startswith("${") and is_secret(name, value):
                yield (
                    [e.id],
                    f"{e.name} has a literal value for {name}",
                    f"Write ${{{name}}} and rotate the value.",
                    None,
                )


# --------------------------------------------------------------------------- documentation


@rule(
    "no-owner",
    "info",
    "No owner",
    "When it breaks, nobody knows whose job it is.",
)
def _owner(model: Model, index: Index) -> Iterator[Found]:
    if model.owner:
        return
    for e in model.elements:
        owned = e.owner or any(a.owner for a in index.ancestors(e.id))
        if e.kind == "system" and not e.external and not owned:
            yield [e.id], f"{e.name} has no owner", "Set `owner` on it, or on the whole model.", None


@rule(
    "undescribed",
    "info",
    "No description",
    "A box with only a name makes every reader ask the same question.",
)
def _undescribed(model: Model, index: Index) -> Iterator[Found]:
    for e in model.elements:
        if e.kind in ("system", "container") and not e.description:
            yield [e.id], f"{e.name} has no description", "Say in one sentence what it is responsible for.", None


@rule(
    "no-primary-key",
    "warning",
    "Entity without a primary key",
    "Rows that cannot be told apart cannot be updated, joined or replicated safely.",
)
def _no_pk(model: Model, index: Index) -> Iterator[Found]:
    for entity in model.entities:
        if entity.store and entity.fields and not any(f.pk for f in entity.fields):
            yield [entity.store], f"{entity.name} has no primary key", "Mark the field that identifies a row.", None


# --------------------------------------------------------------------------- threats

Stride = Literal["spoofing", "tampering", "repudiation", "disclosure", "denial", "elevation"]


class Threat(BaseModel):
    category: Stride
    elements: list[str]
    relation: str | None = None
    threat: str
    mitigation: str
    status: Literal["open", "mitigated", "unknown"]


def threats(model: Model) -> list[Threat]:
    """STRIDE over every relation that crosses a trust boundary, and every store of sensitive data."""
    index = Index(model)
    out: list[Threat] = []

    def state(value: bool | None) -> Literal["open", "mitigated", "unknown"]:
        return "unknown" if value is None else "mitigated" if value else "open"

    for r in model.relations:
        a, b = index.by_id[r.from_], index.by_id[r.to]
        if not _crosses(index, a, b):
            continue
        ends = [a.id, b.id]
        name = f"{a.name} → {b.name}"
        out.append(
            Threat(
                category="spoofing",
                elements=ends,
                relation=r.key,
                status=state(r.authenticated),
                threat=f"{name}: a caller pretends to be {a.name}",
                mitigation="Authenticate every request at the boundary (OIDC, mTLS or a signed token).",
            )
        )
        for category, threat in (
            ("tampering", f"{name}: a message is changed on the way"),
            ("disclosure", f"{name}: a message is read on the way"),
        ):
            out.append(
                Threat(
                    category=category,
                    elements=ends,
                    relation=r.key,
                    status=state(r.encrypted),
                    threat=threat,
                    mitigation="Encrypt the connection with TLS and verify the certificate.",
                )
            )
        if a.kind == "person" or index.zone(a.id) == "public" or a.external:
            out.append(
                Threat(
                    category="denial",
                    elements=ends,
                    relation=r.key,
                    status="unknown",
                    threat=f"{b.name} is flooded from outside",
                    mitigation="Limit the rate per caller, cap request size and set timeouts.",
                )
            )
    for e in model.elements:
        if e.type in STORES and e.data in ("confidential", "regulated"):
            out.append(
                Threat(
                    category="disclosure",
                    elements=[e.id],
                    status="unknown",
                    threat=f"{e.name}: {e.data} data is read from a copy, a backup or a dump",
                    mitigation="Encrypt at rest, restrict who can export, and expire backups.",
                )
            )
            writers = [r.from_ for r in model.relations if r.to == e.id and r.kind in ("writes", "uses")]
            out.append(
                Threat(
                    category="repudiation",
                    elements=[e.id, *writers],
                    status="unknown",
                    threat=f"A change to {e.name} cannot be traced to who made it",
                    mitigation="Write an append-only audit record with the actor for every change.",
                )
            )
            if len(writers) > 1:
                out.append(
                    Threat(
                        category="elevation",
                        elements=[e.id, *writers],
                        status="unknown",
                        threat=f"{len(writers)} parts write to {e.name}; the weakest one sets its security",
                        mitigation="Give each a role with only the tables and verbs it needs.",
                    )
                )
    order = {"open": 0, "unknown": 1, "mitigated": 2}
    return sorted(out, key=lambda t: order[t.status])


def _crosses(index: Index, a: Element, b: Element) -> bool:
    return a.kind == "person" or a.external != b.external or index.zone(a.id) != index.zone(b.id)
