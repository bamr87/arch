"""Code to model. Each extractor reads one kind of source; together they describe one system."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field

from ..model import Model, find_problems
from ..views import default_views
from . import code, infra
from .common import Builder, SourceTree
from .fleet import fleet
from .mermaid import mermaid


class Extractor(BaseModel):
    id: str
    title: str
    reads: str
    finds: str


# Order matters: what runs is found first, so code can be attached to the container built from it.
EXTRACTORS: dict[str, tuple[Extractor, Callable[[Builder], None]]] = {
    e.id: (e, fn)
    for e, fn in (
        (
            Extractor(
                id="compose",
                title="Docker Compose",
                reads="docker-compose*.yml, compose*.yml",
                finds="containers, ports, settings, and who depends on whom",
            ),
            infra.compose,
        ),
        (
            Extractor(
                id="kubernetes",
                title="Kubernetes",
                reads="manifests with apiVersion and kind",
                finds="workloads, replicas, namespaces and ingress routes",
            ),
            infra.kubernetes,
        ),
        (
            Extractor(
                id="terraform",
                title="OpenTofu / Terraform",
                reads="*.tf",
                finds="AWS, Google Cloud and Azure resources, networks and references",
            ),
            infra.terraform,
        ),
        (
            Extractor(
                id="python",
                title="Python",
                reads="packages",
                finds="modules and imports, FastAPI and Flask routes, Django and SQLAlchemy models",
            ),
            code.python,
        ),
        (
            Extractor(
                id="javascript",
                title="JavaScript / TypeScript",
                reads="package.json and src/",
                finds="apps, their framework, modules and imports",
            ),
            code.javascript,
        ),
        (
            Extractor(id="sql", title="SQL", reads="*.sql with CREATE TABLE", finds="entities, keys and foreign keys"),
            code.sql,
        ),
        (
            Extractor(id="openapi", title="OpenAPI", reads="openapi and swagger files", finds="operations and schemas"),
            code.openapi,
        ),
        (
            Extractor(
                id="workflows",
                title="GitHub Actions",
                reads=".github/workflows/",
                finds="pipelines and the shared workflows they call",
            ),
            infra.workflows,
        ),
        (
            Extractor(id="mermaid", title="Mermaid", reads="*.mmd flowcharts", finds="boxes, groups and arrows"),
            mermaid,
        ),
        (
            Extractor(
                id="fleet",
                title="Fleet registry",
                reads="_data/projects.yml and each repo's manifests",
                finds="every repo, and what it takes from the others",
            ),
            fleet,
        ),
    )
}


class Extraction(BaseModel):
    model: Model
    used: list[str]
    warnings: list[str]
    unread: list[str] = Field(default_factory=list, description="Elements whose own code was not there to read.")


def extract(tree: SourceTree, name: str = "", only: list[str] | None = None) -> Extraction:
    """Read a source tree into a model. A hub registry is a landscape, so it is read on its own."""
    b = Builder(name or tree.name, tree)
    if only is None:
        only = ["fleet"] if tree.read("_data/projects.yml") else [k for k in EXTRACTORS if k != "fleet"]
    used: list[str] = []
    for key, (_, run) in EXTRACTORS.items():
        if key in only:
            before = (len(b.elements), len(b.entities), len(b.operations))
            run(b)
            if (len(b.elements), len(b.entities), len(b.operations)) != before:
                used.append(key)
    if tree.truncated:
        b.warn("The folder is very large, so only the first 20,000 files were read")
    model = b.build()
    if name:
        model.name = name
    _wrap(model)
    model.views = default_views(model) if model.elements else []
    if problems := find_problems(model):
        raise AssertionError(f"extractor produced an invalid model: {problems[:3]}")
    return Extraction(model=model, used=used, warnings=b.warnings, unread=b.unread)


def _wrap(model: Model) -> None:
    """Loose containers belong to the system being read."""
    from ..model import Element, slug

    loose = [e for e in model.elements if e.kind == "container" and e.parent is None]
    if not loose or any(e.kind == "system" and not e.external for e in model.elements):
        return
    taken = {e.id for e in model.elements}
    key = slug(model.name, "system")
    key = key if key not in taken else f"{key[:72]}-system"
    model.elements.insert(0, Element(id=key, kind="system", type="system", name=model.name))
    for e in loose:
        e.parent = key


def extract_path(path: Path, name: str = "", only: list[str] | None = None) -> Extraction:
    return extract(SourceTree(root=path), name, only)
