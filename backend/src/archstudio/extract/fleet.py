"""A fleet as one landscape: every repository its registry lists, and what the repositories take from each other.

The registry is in the owner's hub. The code is in the hub's submodules, or in a folder of clones that has
the hub's own clone, `.github`, among them. Relations come from what a repo's files say (a theme, a reusable
workflow, a package, a submodule), never from the prose about them.
"""

from __future__ import annotations

import re
from contextlib import suppress
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from .common import Builder, SourceTree

REGISTRY = "_data/projects.yml"
SETTINGS = "_data/fleet.yml"
HUBS = ("", ".github/")
STATUS = {"archived": "deprecated", "planned": "planned"}


def hub_in(tree: SourceTree) -> str | None:
    """Where the hub is in a folder: at the top, in the clone of `.github` beside the others, or nowhere."""
    for at in HUBS:
        rows = tree.read(at + REGISTRY)
        # Many sites have a list of projects. A hub's list has the submodules, or settings that name the hub.
        if re.search(r"\bsubmodule_path\s*:", rows):
            return at
        with suppress(YAMLError):  # settings that cannot be read name no hub
            if rows and _block(tree, at + SETTINGS, "hub").get("repo"):
                return at
    return None


def fleet(b: Builder) -> None:
    at = hub_in(b.tree) or ""
    registry = at + REGISTRY
    try:
        documents = _registry(b, registry)
        settings, base = _block(b.tree, at + SETTINGS, "hub"), _block(b.tree, at + SETTINGS, "framework")
    except YAMLError as e:
        b.warn(f"{at}_data: not readable as YAML ({type(e).__name__})")
        return
    if not documents:
        return
    address = str(settings.get("repo") or "")
    owner, _, name = address.partition("/")
    owners = {str(x).lower() for x in settings.get("owners") or []}
    hub = b.element(
        "hub",
        kind="system",
        type="system",
        name=name or "hub",
        source=registry,
        description="The hub: the registry of the fleet, and what its repositories share.",
    )
    b.model.name = f"{owner} fleet" if owner else "Fleet"
    b.folders[at.rstrip("/") or "."] = hub
    repos: dict[str, str] = {}
    if address:
        repos[address.lower()] = hub
        b.elements[hub].properties["repo"] = address
    if (framework := str(base.get("repo") or "")) and framework.lower() != address.lower():
        repos[framework.lower()] = id = b.element(
            "framework",
            kind="system",
            type="system",
            name=framework,
            external=True,
            url=f"https://github.com/{framework}",
            description="What this fleet's hub is built with.",
            source=at + SETTINGS,
        )
        b.elements[id].properties["repo"] = framework
        b.relate(hub, id, "depends", label="framework", technology=str(base.get("ref") or ""), source=at + SETTINGS)
    places: dict[str, str] = {}
    for p in documents:
        url = str(p.get("repo_url") or "")
        m = re.search(r"github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", url)
        place = str(p.get("submodule_path") or "") or (m[2] if m and at else "")
        ours = bool(p.get("submodule_path") or (m and m[1].lower() in owners))
        id = b.element(
            str(p.get("slug") or p["name"]),
            kind="system",
            type="system",
            name=str(p["name"]),
            description=re.sub(r"\s+", " ", str(p.get("description") or "")).strip(),
            technology=", ".join(map(str, (p.get("stack") or [])[:4])),
            tags=[str(p["category"])] if p.get("category") else [],
            status=STATUS.get(str(p.get("status")), "live"),
            external=not ours,
            url=str(p.get("live_url") or url),
            source=registry,
        )
        if m:
            repos[f"{m[1]}/{m[2]}".lower()] = id
            b.elements[id].properties["repo"] = f"{m[1]}/{m[2]}"
        if ours:
            places[id] = place
        if place and ours:
            b.folders[place] = id
    for id, place in places.items():
        if place and _checked_out(b, place):
            _references(b, id, place, repos)
        else:
            b.unread.append(id)
    if b.unread:
        b.warn(f"{len(b.unread)} of {len(documents)} repos are not checked out, so what they use is unknown")


def _checked_out(b: Builder, path: str) -> bool:
    if b.tree.root is None:
        return any(p.startswith(f"{path}/") for p in b.tree.paths())
    folder = b.tree.root / path
    return folder.is_dir() and any(folder.iterdir())


def _registry(b: Builder, path: str) -> list[dict[str, Any]]:
    data = YAML(typ="safe", pure=True).load(b.tree.read(path) or "[]")
    rows = data.get("projects") if isinstance(data, dict) else data
    return [p for p in rows or [] if isinstance(p, dict) and p.get("name")]


def _block(tree: SourceTree, path: str, key: str) -> dict[str, Any]:
    """One top-level key of a settings file, without reading the thousands of lines around it."""
    m = re.search(rf"^{key}:.*(?:\n(?:[ \t#].*)?)*", tree.read(path), re.M)
    data = YAML(typ="safe", pure=True).load(m[0]) if m else None
    found = data.get(key) if isinstance(data, dict) else None
    return found if isinstance(found, dict) else {}


def _references(b: Builder, id: str, path: str, repos: dict[str, str]) -> None:
    tree = b.tree
    for name in _names(b, f"{path}/.github/workflows"):
        file = f"{path}/.github/workflows/{name}"
        for repo in re.findall(r"uses:\s*([\w.-]+/[\w.-]+)/\.github/workflows/[\w.-]+@", tree.read(file)):
            if target := repos.get(repo.lower()):
                b.relate(id, target, "uses", label="shared CI", technology="GitHub Actions", source=file)
    for m in re.finditer(r"^remote_theme\s*:\s*[\"']?([\w.-]+/[\w.-]+)", tree.read(f"{path}/_config.yml"), re.M):
        if target := repos.get(m[1].lower()):
            b.relate(id, target, "depends", label="theme", technology="Jekyll", source=f"{path}/_config.yml")
    for name in ("package.json", "pyproject.toml", "requirements.txt", "Gemfile"):
        for m in re.finditer(r"github\.com[/:]([\w.-]+/[\w.-]+?)(?:\.git)?[\"'@#\s]", tree.read(f"{path}/{name}")):
            target = repos.get(m[1].lower())
            if target and target != id and _is_dependency(tree.read(f"{path}/{name}"), m.start()):
                b.relate(id, target, "depends", label="package", source=f"{path}/{name}")
    for m in re.finditer(
        r"url\s*=\s*\S*github\.com[/:]([\w.-]+/[\w.-]+?)(?:\.git)?\s", tree.read(f"{path}/.gitmodules")
    ):
        if target := repos.get(m[1].lower()):
            b.relate(id, target, "depends", label="submodule", source=f"{path}/.gitmodules")


def _is_dependency(text: str, at: int) -> bool:
    """A repository link in package metadata is not a dependency; an install URL is."""
    line = text[text.rfind("\n", 0, at) + 1 : at]
    return bool(re.search(r"git\+|github:|\bgit:|@\s*git", line))


def _names(b: Builder, folder: str) -> list[str]:
    if b.tree.root is None:
        return [p.rsplit("/", 1)[-1] for p in b.tree.paths() if p.rsplit("/", 1)[0] == folder]
    base = b.tree.root / folder
    return sorted(p.name for p in base.iterdir() if p.suffix in (".yml", ".yaml")) if base.is_dir() else []
