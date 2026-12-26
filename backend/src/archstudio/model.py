"""The architecture model, `arch-model/v1`: the one document everything else reads or writes.

Extractors produce it, the studio edits it, checks judge it and generators turn it into
diagrams, code and infrastructure. The JSON Schema in `schema/` is generated from here.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

SCHEMA_ID = "arch-model/v1"

Id = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,79}$")]

Kind = Literal["person", "system", "container", "component", "node"]
ElementType = Literal[
    # people and whole systems
    "user",
    "system",
    # things that run
    "service",
    "webapp",
    "mobile",
    "desktop",
    "cli",
    "worker",
    "job",
    "function",
    "gateway",
    "pipeline",
    "model",
    # code that others build in, and that does not run by itself
    "library",
    # things that hold data
    "database",
    "cache",
    "queue",
    "storage",
    "search",
    # parts of a container
    "module",
    # places things run
    "region",
    "network",
    "cluster",
    "host",
    "namespace",
]
STORES: frozenset[str] = frozenset({"database", "cache", "queue", "storage", "search"})
COMPUTE: frozenset[str] = frozenset({"service", "webapp", "worker", "job", "function", "gateway", "model"})

RelationKind = Literal["calls", "reads", "writes", "publishes", "subscribes", "uses", "depends"]
Zone = Literal["public", "dmz", "private", "restricted"]
ZONE_ORDER: tuple[str, ...] = get_args(Zone)
DataClass = Literal["public", "internal", "confidential", "regulated"]
FieldType = Literal[
    "string",
    "text",
    "integer",
    "bigint",
    "float",
    "decimal",
    "boolean",
    "date",
    "datetime",
    "uuid",
    "json",
    "bytes",
]
ViewKind = Literal["landscape", "context", "container", "component", "deployment", "custom"]
Method = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]


class Doc(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Element(Doc):
    """A person, a system, or a part of one. `kind` is its C4 level, `type` is its role."""

    id: Id
    kind: Kind
    type: ElementType = "service"
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    technology: str = ""
    parent: Id | None = Field(None, description="The element this one is part of.")
    runs_on: list[Id] = Field(default_factory=list, description="The nodes a container is deployed on.")
    external: bool = Field(False, description="Outside this team's control.")
    owner: str = ""
    status: Literal["live", "planned", "deprecated"] = "live"
    tags: list[str] = Field(default_factory=list)
    zone: Zone | None = Field(None, description="Trust zone. Inherited from the nearest ancestor that sets one.")
    data: DataClass | None = Field(None, description="The most sensitive data it holds or handles.")
    image: str = ""
    port: int | None = Field(None, ge=1, le=65535)
    replicas: int | None = Field(None, ge=0, le=1000)
    env: dict[str, str] = Field(default_factory=dict, description="Settings. A secret is a `${NAME}` reference.")
    url: str = ""
    design: Id | None = Field(None, description="The model that shows what is inside this system.")
    source: str = Field("", description="Where an extractor found it, as path or path:line.")
    properties: dict[str, Any] = Field(default_factory=dict)


class Relation(Doc):
    from_: Id = Field(alias="from")
    to: Id
    kind: RelationKind = "uses"
    label: str = ""
    technology: str = ""
    encrypted: bool | None = Field(None, description="Leave unset when unknown.")
    authenticated: bool | None = Field(None, description="Leave unset when unknown.")
    source: str = ""

    @property
    def key(self) -> str:
        return f"{self.from_}:{self.kind}:{self.to}"


class EntityField(Doc):
    name: str = Field(min_length=1, max_length=120)
    type: FieldType = "string"
    pk: bool = False
    nullable: bool = False
    unique: bool = False
    ref: str | None = Field(None, description="Foreign key, as `entity.field`.")
    description: str = ""


class Entity(Doc):
    id: Id
    name: str = Field(min_length=1, max_length=120)
    store: Id | None = Field(None, description="The datastore element that holds it.")
    description: str = ""
    fields: list[EntityField] = Field(default_factory=list)
    source: str = ""


class Operation(Doc):
    """One endpoint an element serves."""

    element: Id
    method: Method
    path: str = Field(pattern=r"^/")
    summary: str = ""
    request: Id | None = Field(None, description="Entity id of the request body.")
    response: Id | None = Field(None, description="Entity id of the response body.")
    many: bool = Field(False, description="The response is a list of the entity.")
    source: str = ""

    @property
    def key(self) -> str:
        return f"{self.element}:{self.method}:{self.path}"


class Step(Doc):
    from_: Id = Field(alias="from")
    to: Id
    message: str
    kind: Literal["call", "async", "return"] = "call"


class Flow(Doc):
    """A scenario told as an ordered exchange, drawn as a sequence diagram."""

    id: Id
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    steps: list[Step] = Field(default_factory=list)


class View(Doc):
    """A saved diagram: which slice of the model to draw, and where things were dragged to."""

    id: Id
    name: str = Field(min_length=1, max_length=120)
    kind: ViewKind = "container"
    scope: Id | None = None
    include: list[Id] = Field(default_factory=list, description="For a custom view: exactly these elements.")
    exclude_tags: list[str] = Field(default_factory=list)
    direction: Literal["LR", "TB"] | None = Field(None, description="Not set: whichever way fits a screen better.")
    positions: dict[str, tuple[float, float]] = Field(default_factory=dict)


class Decision(Doc):
    id: Id
    title: str = Field(min_length=1, max_length=200)
    status: Literal["proposed", "accepted", "rejected", "deprecated", "superseded"] = "proposed"
    date: str = Field("", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    context: str = ""
    options: list[str] = Field(default_factory=list)
    decision: str = ""
    consequences: str = ""
    elements: list[Id] = Field(default_factory=list)
    source: str = Field("", description="The record it was read from. Empty for a decision made here.")


class Quality(Doc):
    """A quality-attribute scenario with a measure, so a design can be judged against it."""

    id: Id
    attribute: Literal[
        "performance",
        "reliability",
        "security",
        "maintainability",
        "compatibility",
        "interaction",
        "flexibility",
        "safety",
        "cost",
    ]
    scenario: str
    measure: str = ""
    elements: list[Id] = Field(default_factory=list)


class Selector(Doc):
    """Matches an element when every field that is set matches."""

    id: Id | None = None
    kind: Kind | None = None
    type: ElementType | None = None
    tag: str | None = None
    zone: Zone | None = None
    under: Id | None = Field(None, description="Any descendant of this element.")


class Constraint(Doc):
    """A rule of this architecture, checked with the built-in ones."""

    id: Id
    description: str = Field(min_length=1)
    severity: Literal["error", "warning"] = "error"
    source: Selector = Field(default_factory=Selector)
    target: Selector = Field(default_factory=Selector)
    allow: bool = Field(False, description="False: source may not relate to target. True: only to target.")


class Model(Doc):
    schema_: Literal["arch-model/v1"] = Field(SCHEMA_ID, alias="schema")
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    owner: str = ""
    elements: list[Element] = Field(default_factory=list)
    relations: list[Relation] = Field(default_factory=list)
    entities: list[Entity] = Field(default_factory=list)
    operations: list[Operation] = Field(default_factory=list)
    flows: list[Flow] = Field(default_factory=list)
    views: list[View] = Field(default_factory=list)
    decisions: list[Decision] = Field(default_factory=list)
    qualities: list[Quality] = Field(default_factory=list)
    constraints: list[Constraint] = Field(default_factory=list)
    accepted: dict[str, str] = Field(
        default_factory=dict, description="Findings accepted on purpose: finding key to the reason."
    )

    def proposals(self) -> list[Decision]:
        """The decisions that wait for an answer."""
        return [d for d in self.decisions if d.status == "proposed"]

    def document(self) -> dict[str, Any]:
        """The plain document, without the fields that hold their default."""
        body = self.model_dump(by_alias=True, exclude_defaults=True, mode="json")
        return {"schema": SCHEMA_ID, **{k: v for k, v in body.items() if k != "schema"}}


class Problem(BaseModel):
    field: str
    code: str
    message: str


class ModelError(ValueError):
    """The document is not a valid model. Carries every problem found, not just the first."""

    def __init__(self, problems: list[Problem]):
        self.problems = problems
        super().__init__("; ".join(f"{p.field}: {p.message}" for p in problems[:5]))


class Index:
    """Lookups over a model that generators, checks and views all need."""

    def __init__(self, model: Model):
        self.model = model
        self.by_id: dict[str, Element] = {e.id: e for e in model.elements}
        self.children: dict[str | None, list[Element]] = {}
        for e in model.elements:
            self.children.setdefault(e.parent, []).append(e)
        self.entities: dict[str, Entity] = {e.id: e for e in model.entities}

    def ancestors(self, element_id: str) -> Iterator[Element]:
        """Nearest first, without the element itself. Stops at a cycle."""
        seen = {element_id}
        current = self.by_id.get(element_id)
        while current and current.parent and current.parent not in seen:
            seen.add(current.parent)
            current = self.by_id.get(current.parent)
            if current:
                yield current

    def descendants(self, element_id: str) -> Iterator[Element]:
        stack, seen = list(self.children.get(element_id, [])), {element_id}
        while stack:
            e = stack.pop(0)
            if e.id in seen:
                continue
            seen.add(e.id)
            yield e
            stack.extend(self.children.get(e.id, []))

    def zone(self, element_id: str) -> str | None:
        e = self.by_id.get(element_id)
        if e is None:
            return None
        if e.zone:
            return e.zone
        for a in self.ancestors(element_id):
            if a.zone:
                return a.zone
        return next((z for n in e.runs_on if (z := self.zone(n))), None)

    def matches(self, element_id: str, s: Selector) -> bool:
        e = self.by_id[element_id]
        return all(
            (
                s.id is None or e.id == s.id,
                s.kind is None or e.kind == s.kind,
                s.type is None or e.type == s.type,
                s.tag is None or s.tag in e.tags,
                s.zone is None or self.zone(e.id) == s.zone,
                s.under is None or any(a.id == s.under for a in self.ancestors(e.id)),
            )
        )


def find_problems(model: Model) -> list[Problem]:
    """Every broken reference in the model. Shape is pydantic's job; meaning is this one's."""
    out: list[Problem] = []

    def bad(field: str, code: str, message: str) -> None:
        out.append(Problem(field=field, code=code, message=message))

    def unique(section: str, ids: list[str]) -> None:
        seen: set[str] = set()
        for i, value in enumerate(ids):
            if value in seen:
                bad(f"{section}[{i}]", "duplicate", f"'{value}' is used more than once")
            seen.add(value)

    index = Index(model)
    unique("elements", [e.id for e in model.elements])
    unique("relations", [r.key for r in model.relations])
    unique("operations", [o.key for o in model.operations])
    for section in ("entities", "flows", "views", "decisions", "qualities", "constraints"):
        unique(section, [x.id for x in getattr(model, section)])

    def element(field: str, value: str | None) -> None:
        if value is not None and value not in index.by_id:
            bad(field, "unknown_element", f"no element has the id '{value}'")

    for i, e in enumerate(model.elements):
        at = f"elements[{i}]"
        element(f"{at}.parent", e.parent)
        if e.parent and e.parent in index.by_id:
            if e.parent == e.id or any(a.parent == e.id for a in index.ancestors(e.id)):
                bad(f"{at}.parent", "cycle", f"'{e.id}' is inside itself")
            if (e.kind == "node") != (index.by_id[e.parent].kind == "node"):
                bad(f"{at}.parent", "wrong_kind", "a node can only be inside a node; use runs_on to deploy onto one")
        for n in e.runs_on:
            element(f"{at}.runs_on", n)
            if n in index.by_id and index.by_id[n].kind != "node":
                bad(f"{at}.runs_on", "wrong_kind", f"'{n}' is a {index.by_id[n].kind}, not a node")
    for i, r in enumerate(model.relations):
        element(f"relations[{i}].from", r.from_)
        element(f"relations[{i}].to", r.to)
        if r.from_ == r.to:
            bad(f"relations[{i}]", "self", f"'{r.to}' relates to itself")
    for i, entity in enumerate(model.entities):
        element(f"entities[{i}].store", entity.store)
        unique(f"entities[{i}].fields", [f.name for f in entity.fields])
        for j, f in enumerate(entity.fields):
            if f.ref and not _resolves(index, f.ref):
                bad(
                    f"entities[{i}].fields[{j}].ref", "unknown_field", f"'{f.ref}' is not an entity.field in this model"
                )
    for i, o in enumerate(model.operations):
        element(f"operations[{i}].element", o.element)
        for name in ("request", "response"):
            value = getattr(o, name)
            if value and value not in index.entities:
                bad(f"operations[{i}].{name}", "unknown_entity", f"no entity has the id '{value}'")
    for i, flow in enumerate(model.flows):
        for j, step in enumerate(flow.steps):
            element(f"flows[{i}].steps[{j}].from", step.from_)
            element(f"flows[{i}].steps[{j}].to", step.to)
    for i, v in enumerate(model.views):
        element(f"views[{i}].scope", v.scope)
        for x in v.include:
            element(f"views[{i}].include", x)
    for section in ("decisions", "qualities"):
        for i, item in enumerate(getattr(model, section)):
            for x in item.elements:
                element(f"{section}[{i}].elements", x)
    for i, c in enumerate(model.constraints):
        for name in ("source", "target"):
            element(f"constraints[{i}].{name}.id", getattr(c, name).id)
            element(f"constraints[{i}].{name}.under", getattr(c, name).under)
    return out


def _resolves(index: Index, ref: str) -> bool:
    entity_id, _, field = ref.partition(".")
    entity = index.entities.get(entity_id)
    return entity is not None and any(f.name == field for f in entity.fields)


def slug(text: str, fallback: str = "item") -> str:
    """A valid id from any label."""
    s = re.sub(r"[^a-z0-9_]+", "-", text.strip().lower()).strip("-_")
    return s[:80].strip("-_") or fallback


def json_schema() -> dict[str, Any]:
    out = Model.model_json_schema(by_alias=True)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/bamr87/arch/schema/arch-model.schema.json",
        **out,
        "title": "arch-model/v1",
    }


# A setting whose value must never be written in a model, by its name or by its shape.
SECRET_NAME = re.compile(
    r"(pass(word|wd|phrase)?|secret|token|api[_-]?key|private[_-]?key|credential|access[_-]?key|salt|dsn)s?($|[_-])",
    re.I,
)
SECRET_VALUE = re.compile(r"://[^/\s:@]*:[^/\s:@$]+@|-----BEGIN|^(sk-|ghp_|github_pat_|xox[abp]-|AKIA)")


def is_secret(name: str, value: str) -> bool:
    return bool(SECRET_NAME.search(name) or SECRET_VALUE.search(value))
