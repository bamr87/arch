"""Everything about one repository, brought together: for its public site, and for an agent that asks.

The design comes from a file in the repository, from the caller, or from the code itself when nobody has
written one. So every repository has an answer, and it says which of the three it is.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field

from . import checks, graph
from .brief import Brief, brief
from .drift import drift
from .extract import EXTRACTORS, SourceTree, extract
from .generate.site import Files, Setting, public, site
from .model import Element, Index, Model
from .repository import Repository, design_in, designs_in, origin, read_repository
from .store import SUFFIX, Workspace, dumps, loads

INSIDE = [k for k in EXTRACTORS if k != "fleet"]  # a repository with a registry in it is still one system here


@dataclass
class Subject:
    model: Model
    repository: Repository
    differences: int | None = None
    extracted: bool = False
    warnings: list[str] = field(default_factory=list)
    design: str = ""  # the id of the design, when it is a file in the repository


def subject(
    tree: SourceTree,
    model: Model | None = None,
    *,
    name: str = "",
    slug: str = "",
    live: str = "",
    compare: bool = True,
) -> Subject:
    repository = read_repository(tree, name, slug, live)
    found = design_in(tree, name) if model is None else ""
    if found:
        model = loads(tree.read(found, 10_000_000))
    if model is not None:
        d = drift(model, tree, whole=False) if compare else None
        return Subject(model, repository, len(d.differences) if d else None, False, repository.warnings, _id(found))
    several = designs_in(tree)
    unsure = f"none of these designs has the name of the repository, so the code was read instead: {', '.join(several)}"
    x = extract(tree, repository.name, INSIDE)
    readme = next((d for d in repository.documents if d.path == "README.md"), None)
    x.model.description = x.model.description or (readme.summary if readme else "")
    return Subject(x.model, repository, None, True, [*repository.warnings, *([unsure] if several else []), *x.warnings])


def _id(path: str) -> str:
    return path.rsplit("/", 1)[-1].removesuffix(SUFFIX)


def brief_of(s: Subject, landscape: Model | None = None, system: str = "") -> Brief:
    return brief(s.model, s.repository, landscape=landscape, system=system, differences=s.differences)


# --------------------------------------------------------------------------- looking one thing up


class Answer(BaseModel):
    """One thing a repository has, and what it is tied to."""

    id: str = Field(description="Ask for this to get exactly this one.")
    title: str
    says: str = ""
    path: str = ""
    ties: dict[str, list[str]] = Field(default_factory=dict, description="How it is tied, to the ids it is tied to.")
    text: str = Field("", description="Its full text, for the best answer.")


MOST_TEXT = 30_000


def look_up(model: Model, repository: Repository, query: str, most: int = 8) -> list[Answer]:
    """What a repository has about a question. An id gives that one thing. The best answer comes with its text."""
    g = graph.build(model, repository)
    texts = {f"doc:{d.path}": d.body.lower() for d in repository.documents}
    texts |= {f"decision:{d.id}": f"{d.context} {d.decision} {d.consequences}".lower() for d in model.decisions}
    exact = [n for n in g.nodes if n.id == query]
    out = []
    for n in exact or g.find(query, texts, most):
        ties: dict[str, list[str]] = {}
        for says, other, starts in g.around(n.id):
            ties.setdefault(graph.SAYS[says][0 if starts else 1], []).append(other)
        out.append(Answer(id=n.id, title=n.title, says=n.summary, path=n.path, ties=ties))
    if out:
        out[0].text = _full(model, repository, out[0].id)[:MOST_TEXT]
    return out


def _full(model: Model, repository: Repository, id: str) -> str:
    kind, _, key = id.partition(":")
    if kind == "doc":
        return next(d.body for d in repository.documents if d.path == key)
    if kind == "part":
        index = Index(model)
        inside = {key, *(e.id for e in index.descendants(key))}
        found = [f.message for f in checks.run(model) if key in f.elements and f.accepted is None]
        part = Model(
            name=index.by_id[key].name,
            elements=[index.by_id[key]],
            operations=[o for o in model.operations if o.element in inside],
        )
        return dumps(part) + "".join(f"# {m}\n" for m in found)
    items = {"data": model.entities, "flow": model.flows, "decision": model.decisions}.get(kind, [])
    hit = next((x for x in items if x.id == key), None)
    return (
        json.dumps(hit.model_dump(by_alias=True, exclude_defaults=True, mode="json"), indent=1, ensure_ascii=False)
        if hit
        else ""
    )


# --------------------------------------------------------------------------- sites


def previous(folder: Path | None) -> tuple[Model | None, list[dict]]:
    """The design and the list of changes of the site that is published now, from its own data."""
    if folder is None or not (folder / "api/v1/model.json").is_file():
        return None, []
    model = loads((folder / "api/v1/model.json").read_text(encoding="utf-8"))
    log = folder / "api/v1/changes.json"
    try:
        history = json.loads(log.read_text(encoding="utf-8"))["published"] if log.is_file() else []
    except (json.JSONDecodeError, KeyError, TypeError):
        history = []
    return model, [x for x in history if isinstance(x, dict)]


def publish(s: Subject, setting: Setting, before: Path | None = None) -> Files:
    setting.differences, setting.extracted = s.differences, s.extracted
    setting.previous, setting.history = previous(before)
    return site(s.model, s.repository, setting)


@dataclass
class Row:
    """One system of a landscape, for the table of all of them."""

    id: str
    name: str
    says: str = ""
    page: str = ""
    state: str = ""
    counts: dict[str, int] = field(default_factory=dict)
    complete: float | None = None
    broken: int = 0
    waiting: int = 0


@dataclass
class _Job:
    """What it takes to make the site of one system, on its own, in another process."""

    system: Element
    model: Model | None
    folder: Path | None
    landscape: Model
    listed: frozenset[str]
    url: str
    documents: str
    mermaid: bytes
    date: str
    before: Path | None


def _one(job: _Job) -> tuple[Row, Files, list[str]]:
    e = job.system
    slug = _repository(e)
    live = e.url if e.url and "github.com/" not in e.url else ""
    if job.folder:
        s = subject(SourceTree(root=job.folder), job.model, name=e.name, slug=slug, live=live)
    else:
        s = Subject(job.model or Model(name=e.name), Repository(name=e.name, slug=slug))
    setting = Setting(
        url=job.url,
        home="../index.html",
        documents=job.documents,
        landscape=job.landscape,
        system=e.id,
        neighbour=lambda x: f"../{x.id}/index.html" if x.id in job.listed else x.url,
        mermaid=job.mermaid,
        date=job.date,
    )
    made = publish(s, setting, job.before)
    said = json.loads(str(made["api/v1/index.json"]))
    have, of = (sum(x[k] for x in said["complete"]) for k in ("have", "of"))
    row = Row(
        id=e.id,
        name=e.name,
        says=e.description,
        page=f"{e.id}/index.html",
        state=_state(s),
        counts=said["counts"],
        complete=have / of if of and s.repository.documents else None,
        broken=said["governance"]["rules_broken"],
        waiting=said["governance"]["decisions"].get("proposed", 0),
    )
    # A site has one of these, at its top.
    files = {f"{e.id}/{k}": v for k, v in made.items() if k not in ("404.html", "robots.txt", ".nojekyll")}
    return row, files, [f"{e.name}: {w}" for w in s.warnings]


def portfolio(
    landscape: Model, designs: dict[str, Model], folders: dict[str, Path], setting: Setting, before: Path | None = None
) -> tuple[Files, list[str]]:
    """The site of a landscape, with the site of each of its systems inside it.

    `designs` holds a model by its id, and `folders` the code of a system, by the system's id, when it is at hand.
    Only a system with a design gets a site. Nothing in a folder says whether its repository is public, so the
    design is what says that somebody wants it shown.
    """
    base = setting.url.rstrip("/")
    inside = sorted((e for e in landscape.elements if not e.external), key=lambda e: e.name.lower())
    systems = [e for e in inside if e.design in designs]
    listed = frozenset(e.id for e in systems)
    jobs = [
        _Job(
            system=e,
            model=designs[e.design or ""],
            folder=folders.get(e.id),
            landscape=landscape,
            listed=listed,
            url=f"{base}/{e.id}/" if base else "",
            documents=setting.documents,
            mermaid=setting.mermaid,
            date=setting.date,
            before=before / e.id if before else None,
        )
        for e in systems
    ]
    if len(jobs) > 4:
        with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
            made = list(pool.map(_one, jobs))
    else:
        made = [_one(x) for x in jobs]
    files: Files = {}
    warnings = [
        f"{e.name}: left out, as it has no design here" for e in inside if e.id in folders and e.id not in listed
    ]
    for _, some, said in made:
        files |= some
        warnings += said
    setting.systems = [vars(row) for row, _, _ in made]
    setting.landscape = landscape
    setting.neighbour = lambda x: f"{x.id}/index.html" if x.id in listed else ""
    setting.previous, setting.history = previous(before)
    top = site(landscape, None, setting)
    if base:
        maps = "".join(f"  <sitemap><loc>{base}/{e.id}/sitemap.xml</loc></sitemap>\n" for e in systems)
        top["sitemap-all.xml"] = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"  <sitemap><loc>{base}/sitemap.xml</loc></sitemap>\n{maps}</sitemapindex>\n"
        )
    return {**files, **top}, warnings


def system_of(landscape: Model, name: str, slug: str = "") -> str:
    """Which system of a landscape a repository is: by its address on GitHub, or by name when either has none.

    Somebody else's repository can have the same name, so a name never wins from an address.
    """
    own = [(e, _repository(e).lower()) for e in landscape.elements if e.kind == "system" and not e.external]
    if slug and (hit := next((e.id for e, repo in own if repo == slug.lower()), "")):
        return hit
    return next((e.id for e, repo in own if name in (e.id, e.name) and not (slug and repo)), "")


def kept(space: Workspace, tree: SourceTree) -> str:
    """The id of the design that is kept here for a repository without one of its own, through a landscape."""
    for landscape in space.landscapes():
        if system := system_of(landscape, tree.name, origin(tree)):
            design = next(e.design for e in landscape.elements if e.id == system)
            if design in space.ids():
                return design or ""
    return ""


def subject_of(space: Workspace, tree: SourceTree | None, model: Model | None, id: str = "", name: str = "") -> Subject:
    """What is meant by a saved design, a design that is not saved, some code, or both."""
    if tree is None:
        model = model or space.read(id)[0]
        return Subject(model, Repository(name=model.name), design=id)
    if model is None and not id and not design_in(tree, name):
        id = kept(space, tree)
    s = subject(tree, model or (space.read(id)[0] if id else None), name=name)
    s.design = id or s.design
    return s


def _repository(e: Element) -> str:
    return str(e.properties.get("repo", "")) or _slug(e.url)


def _slug(url: str) -> str:
    return "/".join(url.split("github.com/", 1)[1].strip("/").split("/")[:2]) if "github.com/" in url else ""


def _state(s: Subject) -> str:
    if s.extracted:
        return "Read from the code"
    if s.differences is None:
        return "Not compared"
    return "Matches the code" if not s.differences else f"{s.differences} differences"


def folders_of(landscape: Model, root: Path) -> dict[str, Path]:
    """Where the code of each system is, below a folder with the registry that lists them."""
    from .drift import matches

    found = extract(SourceTree(root=root), "", None)
    same = matches(landscape, found.model)
    by_id: dict[str, Element] = {e.id: e for e in landscape.elements}
    out: dict[str, Path] = {}
    for place, key in found.folders.items():
        system, folder = same.get(key) or "", (root / place).resolve()
        if system in by_id and folder.is_relative_to(root.resolve()) and folder.is_dir() and any(folder.iterdir()):
            out[system] = folder
    return out


__all__ = [
    "Answer",
    "Subject",
    "brief_of",
    "folders_of",
    "kept",
    "look_up",
    "portfolio",
    "previous",
    "public",
    "publish",
    "subject",
    "subject_of",
    "system_of",
]
