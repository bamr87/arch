"""Model to artifact. Every generator is a pure function from a model to files."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, Field

from .. import graph
from ..model import Model
from ..repository import Repository
from . import diagrams, docs, infra, source
from . import site as pages

Options = dict[str, str]


class File(BaseModel):
    path: str
    content: str = Field(description="Empty for a picture or a font. An archive has those too.")
    data: bytes = Field(b"", exclude=True, repr=False)

    def raw(self) -> bytes:
        return self.data or self.content.encode()


class Option(BaseModel):
    id: str
    title: str
    kind: Literal["choice", "view", "element", "entity", "text"]
    choices: list[str] = Field(default_factory=list)
    default: str = ""


class Generator(BaseModel):
    id: str
    title: str
    group: Literal["Diagrams", "Code", "Infrastructure", "Documents"]
    makes: str
    needs: str = ""
    options: list[Option] = Field(default_factory=list)
    reads: bool = Field(False, description="Takes the documents and facts of a repository too.")


class CannotGenerate(ValueError):
    """The model has nothing for this generator, or an option does not exist."""


GENERATORS: dict[str, tuple[Generator, Callable[..., pages.Files]]] = {}


def _add(generator: Generator, run: Callable[..., pages.Files]) -> None:
    GENERATORS[generator.id] = (generator, run)


VIEW = Option(id="view", title="View", kind="view")
ELEMENT = Option(id="element", title="Service", kind="element")
ENTITY = Option(id="entity", title="Around entity", kind="entity")


def _per_view(render: Callable, suffix: str) -> Callable[[Model, Options], dict[str, str]]:
    return lambda m, o: {f"{v.id}{suffix}": render(m, v) for v in diagrams.views_of(m, o.get("view", ""))}


def _mermaid(model: Model, options: Options) -> dict[str, str]:
    if entity := options.get("entity"):
        return {"entities.mmd": diagrams.mermaid_er(model.entities, entity)}
    out = _per_view(diagrams.mermaid_view, ".mmd")(model, options)
    if not options.get("view"):
        if model.entities:
            out["entities.mmd"] = diagrams.mermaid_er(model.entities)
        out |= {f"flow-{f.id}.mmd": diagrams.mermaid_flow(model, f) for f in model.flows if f.steps}
    return out


def _per_element(render: Callable[[Model, str], dict[str, str]]) -> Callable[[Model, Options], dict[str, str]]:
    def run(model: Model, options: Options) -> dict[str, str]:
        serving = list(dict.fromkeys(o.element for o in model.operations))
        chosen = options.get("element", "")
        if chosen and chosen not in serving:
            raise CannotGenerate(f"'{chosen}' has no operations")
        out: dict[str, str] = {}
        for id in [chosen] if chosen else serving:
            out |= render(model, id)
        return out

    return run


_add(
    Generator(
        id="svg",
        title="SVG",
        group="Diagrams",
        makes="Standalone pictures that follow the reader's light or dark theme",
        options=[VIEW],
    ),
    _per_view(diagrams.svg_view, ".svg"),
)
_add(
    Generator(
        id="mermaid",
        title="Mermaid",
        group="Diagrams",
        makes="Views, the entity diagram and the flows, ready for GitHub Markdown",
        options=[VIEW, ENTITY],
    ),
    _mermaid,
)
_add(
    Generator(
        id="plantuml", title="PlantUML C4", group="Diagrams", makes="C4-PlantUML, one file per view", options=[VIEW]
    ),
    _per_view(diagrams.plantuml_view, ".puml"),
)
_add(
    Generator(id="structurizr", title="Structurizr DSL", group="Diagrams", makes="One workspace with every C4 level"),
    lambda m, o: {"workspace.dsl": diagrams.structurizr(m)},
)
_add(
    Generator(id="d2", title="D2", group="Diagrams", makes="D2 source, one file per view", options=[VIEW]),
    _per_view(diagrams.d2_view, ".d2"),
)


def _sql(model: Model, options: Options) -> dict[str, str]:
    from ..model import Index

    index = Index(model)
    groups: dict[str, list] = {}
    for e in model.entities:
        if e.store and index.by_id[e.store].type != "database":
            continue
        groups.setdefault(e.store or "schema", []).append(e)
    dialect = options.get("dialect") or "postgres"
    return {f"{store}.sql": source.sql(entities, dialect) for store, entities in groups.items()}


_add(
    Generator(
        id="sql",
        title="SQL schema",
        group="Code",
        makes="CREATE TABLE statements in dependency order, one file per database",
        needs="entities",
        options=[
            Option(
                id="dialect",
                title="Dialect",
                kind="choice",
                choices=["postgres", "mysql", "sqlite", "tsql"],
                default="postgres",
            )
        ],
    ),
    _sql,
)
_add(
    Generator(
        id="openapi",
        title="OpenAPI",
        group="Code",
        makes="An OpenAPI 3.1 document per service",
        needs="operations",
        options=[ELEMENT],
    ),
    _per_element(
        lambda m, id: {f"{id}.openapi.json": json.dumps(source.openapi(m, id), indent=2, ensure_ascii=False) + "\n"}
    ),
)
_add(
    Generator(
        id="fastapi",
        title="FastAPI service",
        group="Code",
        makes="A service that runs: models, routes, tests and a Dockerfile",
        needs="operations",
        options=[ELEMENT],
    ),
    _per_element(source.fastapi),
)
_add(
    Generator(
        id="typescript",
        title="TypeScript client",
        group="Code",
        makes="Types and a typed fetch client per service",
        needs="operations",
        options=[ELEMENT],
    ),
    _per_element(lambda m, id: {f"{id}.client.ts": source.typescript(m, id)}),
)
_add(
    Generator(
        id="compose",
        title="Docker Compose",
        group="Infrastructure",
        makes="A stack for one machine, on loopback ports",
        needs="containers",
    ),
    lambda m, o: infra.compose(m) if infra.deployable(m) else {},
)
_add(
    Generator(
        id="kubernetes",
        title="Kubernetes",
        group="Infrastructure",
        makes="Workloads, services, volumes and an ingress",
        needs="containers",
    ),
    lambda m, o: infra.kubernetes(m) if infra.deployable(m) else {},
)
_add(
    Generator(
        id="tofu",
        title="OpenTofu",
        group="Infrastructure",
        makes="Managed services on AWS, Google Cloud or Azure behind the same variables",
        needs="containers",
        options=[
            Option(id="cloud", title="Cloud", kind="choice", choices=["all", "aws", "gcp", "azure"], default="all")
        ],
    ),
    lambda m, o: infra.tofu(m, o.get("cloud") or "all") if infra.deployable(m) else {},
)
_add(
    Generator(
        id="arc42",
        title="arc42 document",
        group="Documents",
        makes="The twelve sections, with diagrams, threats and risks filled in",
    ),
    lambda m, o: {"ARCHITECTURE.md": docs.arc42(m), **docs.adrs(m)},
)
_add(
    Generator(
        id="adr",
        title="Decision records",
        group="Documents",
        makes="One Markdown file per decision",
        needs="decisions",
    ),
    lambda m, o: docs.adrs(m),
)


def _site(model: Model, options: Options, repository: Repository | None) -> pages.Files:
    if not model.elements and repository is None:
        return {}
    address = options.get("url", "")
    if address and not address.startswith(("https://", "http://")):
        raise CannotGenerate("the address of a site starts with https://")
    return pages.site(model, repository, pages.Setting(url=address, documents=options.get("documents") or "pages"))


_add(
    Generator(
        id="site",
        title="Public site",
        group="Documents",
        makes="A read-only site for GitHub Pages: drawings, documents, decisions, governance, the graph and data for agents",
        options=[
            Option(id="url", title="Address it will have", kind="text"),
            Option(id="documents", title="Documents", kind="choice", choices=["pages", "links"], default="pages"),
        ],
        reads=True,
    ),
    _site,
)
_add(
    Generator(
        id="graph",
        title="Knowledge graph",
        group="Documents",
        makes="Parts, data, flows, features, decisions and documents, and what ties them, as JSON",
        reads=True,
    ),
    lambda m, o, r: {"graph.json": graph.export(graph.build(m, r), r)} if m.elements or r else {},
)


def generate(
    model: Model, generator_id: str, options: Options | None = None, repository: Repository | None = None
) -> list[File]:
    if generator_id not in GENERATORS:
        raise CannotGenerate(f"no generator has the id '{generator_id}'")
    generator, run = GENERATORS[generator_id]
    options = {k: v for k, v in (options or {}).items() if v}
    known = {o.id: o for o in generator.options}
    for name, value in options.items():
        if name not in known:
            raise CannotGenerate(f"'{generator_id}' has no option '{name}'")
        if known[name].kind == "choice" and value not in known[name].choices:
            raise CannotGenerate(f"{name} is one of {', '.join(known[name].choices)}")
    try:
        files = run(model, options, repository) if generator.reads else run(model, options)
    except CannotGenerate:
        raise
    except ValueError as e:
        raise CannotGenerate(str(e)) from e
    if not files:
        raise CannotGenerate(f"{generator.title} needs {generator.needs or 'elements'}, and this model has none")
    return [
        File(path=p, content="", data=c) if isinstance(c, bytes) else File(path=p, content=c) for p, c in files.items()
    ]
