"""The bamr87 hub as one landscape: every registered repo, and what the repos take from each other.

Relations come from what a repo's files say (a theme, a reusable workflow, a package, a
submodule), never from the prose about them.
"""

from __future__ import annotations

import re
from typing import Any

from ruamel.yaml.error import YAMLError

from ..model import slug
from .common import Builder

REGISTRY = "_data/projects.yml"
STATUS = {"archived": "deprecated", "planned": "planned"}


def fleet(b: Builder) -> None:
    try:
        documents = _registry(b)
    except YAMLError as e:
        b.warn(f"{REGISTRY}: not readable as YAML ({type(e).__name__})")
        return
    if not documents:
        return
    hub = b.element(
        "hub",
        kind="system",
        type="system",
        name="bamr87",
        source=REGISTRY,
        description="The hub: registry, shared standards, control plane and the Harness Console.",
    )
    b.model.name = "bamr87 fleet"
    b.elements[hub].properties["repo"] = "bamr87/bamr87"
    b.folders["."] = hub
    repos: dict[str, str] = {}
    for p in documents:
        url = str(p.get("repo_url") or "")
        m = re.search(r"github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", url)
        id = b.element(
            str(p.get("slug") or p["name"]),
            kind="system",
            type="system",
            name=str(p["name"]),
            description=re.sub(r"\s+", " ", str(p.get("description") or "")).strip(),
            technology=", ".join(map(str, (p.get("stack") or [])[:4])),
            tags=[str(p["category"])] if p.get("category") else [],
            status=STATUS.get(str(p.get("status")), "live"),
            external=not p.get("submodule_path"),
            url=str(p.get("live_url") or url),
            source=REGISTRY,
        )
        if m:
            repos[f"{m[1]}/{m[2]}".lower()] = id
            b.elements[id].properties["repo"] = f"{m[1]}/{m[2]}"
        if p.get("submodule_path"):
            b.folders[str(p["submodule_path"])] = id
    repos["bamr87/bamr87"] = hub
    for p in documents:
        path = str(p.get("submodule_path") or "")
        if not path:
            continue
        id = slug(str(p.get("slug") or p["name"]))
        if _checked_out(b, path):
            _references(b, id, path, repos)
        else:
            b.unread.append(id)
    if b.unread:
        b.warn(f"{len(b.unread)} of {len(documents)} repos are not checked out, so what they use is unknown")


def _checked_out(b: Builder, path: str) -> bool:
    if b.tree.root is None:
        return any(p.startswith(f"{path}/") for p in b.tree.paths())
    folder = b.tree.root / path
    return folder.is_dir() and any(folder.iterdir())


def _registry(b: Builder) -> list[dict[str, Any]]:
    from ruamel.yaml import YAML

    text = b.tree.read(REGISTRY)
    if not text:
        return []
    data = YAML(typ="safe", pure=True).load(text)
    rows = data.get("projects") if isinstance(data, dict) else data
    return [p for p in rows or [] if isinstance(p, dict) and p.get("name")]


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
