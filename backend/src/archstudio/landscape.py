"""A landscape and the designs inside it: make the design each system lacks, and compare the others with their code."""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .drift import drift, matches, settle
from .extract import EXTRACTORS, Extraction, extract_path
from .extract.common import SourceTree
from .model import Element, Model
from .store import Workspace

State = Literal["made", "missing", "current", "differs", "updated", "no code"]


class Design(BaseModel):
    """What happened to the design of one system."""

    id: str
    name: str
    state: State
    differences: int = 0
    folder: str = Field("", description="Where its code is, below the folder of the landscape.")
    warnings: list[str] = Field(default_factory=list)


def places(landscape: Model, found: Extraction, root: Path) -> dict[str, str]:
    """The folder with the code of each system, from `root`, by the system's id. It can be missing, empty or outside.

    The registry says where that is. A system that it does not list, or a landscape without a registry, has its
    code in a folder with the name of its repository.
    """
    same = matches(landscape, found.model)
    known = {e.id for e in landscape.elements}
    out = {id: place for place, key in found.folders.items() if (id := same.get(key) or "") in known}
    for e in landscape.elements:
        name = str(e.properties.get("repo", "")).rpartition("/")[2]
        if e.kind == "system" and not e.external and e.id not in out and name and (root / name).is_dir():
            out[e.id] = name
    return out


def populate(
    space: Workspace,
    landscape: str,
    root: Path,
    *,
    systems: Collection[str] = (),
    take: bool = False,
    dry_run: bool = False,
) -> list[Design]:
    """Go through the systems of a landscape whose code is below `root`.

    A system without a design gets one, read from its code, and is linked to it. A design that is there
    is compared, and changed only with `take`. `dry_run` saves nothing.
    """
    root = root.resolve()
    model, revision = space.read(landscape)
    before = model.model_copy(deep=True)
    found = extract_path(root)
    same = matches(model, found.model)
    by_id = {e.id: e for e in model.elements}
    # `owner/name` of a repository to the design of the system it is.
    own = [e for e in found.model.elements if not e.external]
    repos = {str(e.properties.get("repo", "")).lower(): same.get(e.id) or e.id for e in own}
    if unknown := set(systems) - set(by_id):
        raise ValueError(f"the landscape has no system called {', '.join(sorted(unknown))}")

    out: list[Design] = []
    have = set(space.ids())
    for id, folder in sorted(places(model, found, root).items()):
        if systems and id not in systems:
            continue
        system = by_id[id]
        row = _one(space, model, system, root / folder, repos, have, root, take=take, dry_run=dry_run)
        out.append(row.model_copy(update={"folder": folder}))
        if (id := system.design or system.id) in have:
            system.design = id
    if model != before and not dry_run:
        space.save(landscape, model, revision)
    return out


def _one(
    space: Workspace,
    landscape: Model,
    system: Element,
    folder: Path,
    repos: dict[str, str],
    have: set[str],
    root: Path,
    *,
    take: bool,
    dry_run: bool,
) -> Design:
    id = system.design or system.id
    row = Design(id=id, name=system.name, state="no code")
    # The registry names the folder, and only folders below the one that was asked for are read.
    if not folder.resolve().is_relative_to(root) or not folder.is_dir() or not any(folder.iterdir()):
        return row
    # A repository with a registry of its own is still one system here.
    only = [k for k in EXTRACTORS if k != "fleet"]
    if id not in have:
        row.state = "missing" if dry_run else "made"
        x = extract_path(folder, system.name, only)
        row.warnings = x.warnings
        if not dry_run:
            space.create(id, _first(x, system, landscape.owner, repos))
            have.add(id)
        return row
    design, base = space.read(id)
    row.state = "current"
    d = drift(design, SourceTree(root=folder), only, whole=True)
    if take:
        changed, d = settle(design, d, whole=True)
        if changed != design:
            row.state = "updated"
            if not dry_run:
                space.save(id, changed, base)
    row.differences, row.warnings = len(d.differences), d.warnings
    if row.differences:
        row.state = "differs"
    return row


def _first(x: Extraction, system: Element, owner: str, repos: dict[str, str]) -> Model:
    """The code's model, with what the landscape already knows about the system."""
    m = x.model
    own = next((e for e in m.elements if e.kind == "system" and not e.external), None)
    if own is None:
        own = Element(id=system.id, kind="system", type="system", name=system.name)
        m.elements.insert(0, own)
    own.name = m.name = system.name
    own.description = m.description = system.description or own.description
    own.url, own.status = system.url, system.status
    m.owner = system.owner or owner
    for e in m.elements:
        if e.external and e.name.lower() in repos:
            e.design = repos[e.name.lower()]
    return m
