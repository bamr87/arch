"""The knowledge graph of one repository: its parts, data, flows, decisions and documents, and what ties them.

`export` writes it the way the fleet's README engine writes its own graph (`context/vault/graph.json`), so a
program that reads one reads the other. Each link also says what kind it is.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from pathlib import PurePosixPath
from typing import Any, Literal

from pydantic import BaseModel, Field

from .model import Element, Model
from .repository import Repository

NodeKind = Literal["part", "data", "flow", "decision", "feature", "doc", "topic"]


# How a link in the graph reads from its start, and from its end.
SAYS = {
    "is part of": ("Part of", "Contains"),
    "runs on": ("Runs on", "Runs here"),
    "depends on": ("Depends on", "Needed by"),
    "calls": ("Calls", "Called by"),
    "reads": ("Reads", "Read by"),
    "writes": ("Writes", "Written by"),
    "publishes": ("Publishes to", "Fed by"),
    "subscribes": ("Subscribes to", "Subscribers"),
    "uses": ("Uses", "Used by"),
    "is stored in": ("Stored in", "Holds"),
    "points at": ("Points at", "Pointed at by"),
    "goes through": ("Goes through", "Takes part in"),
    "is about": ("About", "Decided in"),
    "is done by": ("Done by", "Does"),
    "explains": ("Explains", "Explained in"),
    "is tagged": ("Topics", "Documents"),
    "records": ("Records", "Recorded in"),
    "links to": ("Links to", "Linked from"),
    "mentions": ("Mentions", "Mentioned in"),
    "describes": ("Describes", "Described in"),
}


class Node(BaseModel):
    id: str
    kind: NodeKind
    title: str
    summary: str = ""
    path: str = Field("", description="The file it is, or was found in.")
    tags: list[str] = Field(default_factory=list)
    words: int = 0


class Link(BaseModel):
    source: str
    target: str
    says: str = Field(description="What the source does to the target, as a verb.")


class Graph(BaseModel):
    nodes: list[Node]
    links: list[Link]

    def find(self, query: str, texts: dict[str, str] | None = None, most: int = 10) -> list[Node]:
        """The nodes a question is about, best first. A word in the title counts most, one in the text least."""
        texts = texts or {}
        words = [w for w in re.findall(r"[\w./-]+", query.lower()) if len(w) > 1]
        hits = []
        for n in self.nodes:
            title, rest = n.title.lower(), f"{n.id} {n.summary} {n.path} {' '.join(n.tags)}".lower()
            body = texts.get(n.id, "")
            score = sum(6 * (w in title) + 3 * (w in rest) + (w in body) for w in words) + 8 * (
                query.lower() in (title, n.id.lower())
            )
            if score:
                hits.append((-score, len(title), n.id, n))
        return [n for *_, n in sorted(hits, key=lambda x: x[:3])[:most]]

    def around(self, id: str) -> list[tuple[str, str, bool]]:
        """What a node is tied to: how, to which node, and whether the link starts here."""
        out = [(x.says, x.target, True) for x in self.links if x.source == id]
        return out + [(x.says, x.source, False) for x in self.links if x.target == id]


def build(model: Model, repository: Repository | None = None) -> Graph:
    nodes: dict[str, Node] = {}
    links: dict[tuple[str, str], Link] = {}

    def node(kind: NodeKind, id: str, title: str, summary: str = "", path: str = "", **more: Any) -> str:
        key = f"{kind}:{id}"
        nodes[key] = Node(id=key, kind=kind, title=title, summary=summary, path=path.partition(":")[0], **more)
        return key

    def link(source: str, target: str, says: str) -> None:
        if source != target and source in nodes and target in nodes:
            links.setdefault((source, target), Link(source=source, target=target, says=says))

    for e in model.elements:
        node("part", e.id, e.name, e.description, e.source, tags=e.tags)
    for x in model.entities:
        node("data", x.id, x.name, x.description, x.source)
    for f in model.flows:
        node("flow", f.id, f.name, f.description)
    for d in model.decisions:
        node("decision", d.id, d.title, d.decision.split("\n")[0], d.source, tags=[d.status])
    documents = repository.documents if repository else []
    features = repository.features if repository else []
    for x in features:
        node("feature", x.id, x.title, x.says, x.path, tags=[x.status] if x.status else [])
    for doc in documents:
        node("doc", doc.path, doc.title, doc.summary, doc.path, tags=doc.tags, words=doc.words)

    for e in model.elements:
        if e.parent:
            link(f"part:{e.id}", f"part:{e.parent}", "is part of")
        for n in e.runs_on:
            link(f"part:{e.id}", f"part:{n}", "runs on")
    for r in model.relations:
        link(f"part:{r.from_}", f"part:{r.to}", "depends on" if r.kind == "depends" else r.kind)
    for x in model.entities:
        if x.store:
            link(f"data:{x.id}", f"part:{x.store}", "is stored in")
        for field in x.fields:
            link(f"data:{x.id}", f"data:{(field.ref or '').partition('.')[0]}", "points at")
    for f in model.flows:
        for s in f.steps:
            link(f"flow:{f.id}", f"part:{s.from_}", "goes through")
            link(f"flow:{f.id}", f"part:{s.to}", "goes through")
    for d in model.decisions:
        for id in d.elements:
            link(f"decision:{d.id}", f"part:{id}", "is about")
        written = [
            p.path for p in documents if re.search(rf"(^|/)(adrs?|decisions)/\d+-{re.escape(d.id)}\.md$", p.path)
        ]
        for path in [d.source.partition(":")[0], *written]:
            link(f"doc:{path}", f"decision:{d.id}", "records")

    owner = _owners(model.elements)
    for doc in documents:
        for path in doc.links:
            link(f"doc:{doc.path}", f"doc:{path}", "links to")
            if (id := owner(path)) and f"doc:{path}" not in nodes:
                link(f"doc:{doc.path}", f"part:{id}", "mentions")
        folder = str(PurePosixPath(doc.path).parent)
        if folder != "." and (id := owner(folder)):
            link(f"doc:{doc.path}", f"part:{id}", "describes")
    for x in features:
        link(f"feature:{x.id}", f"part:{owner(x.path) if x.path else ''}", "is done by")
        link(f"doc:{x.document}", f"feature:{x.id}", "explains")
    shared = Counter(t.lower() for doc in documents for t in {t.lower() for t in doc.tags})
    for topic, n in shared.items():
        if n > 1:
            node("topic", topic, topic, f"{n} documents")
    for doc in documents:
        for t in doc.tags:
            link(f"doc:{doc.path}", f"topic:{t.lower()}", "is tagged")

    # What nothing else ties down still belongs to the system.
    if own := own_system(model):
        tied = {i for x in links.values() for i in (x.source, x.target)}
        for key in [k for k in nodes if k not in tied]:
            link(key, f"part:{own.id}", "is part of")
    return Graph(nodes=list(nodes.values()), links=list(links.values()))


def own_system(model: Model) -> Element | None:
    """The system the model is about: the one with the most inside it that is not somebody else's."""
    inside = Counter(e.parent for e in model.elements if e.parent)
    systems = [e for e in model.elements if e.kind == "system" and not e.external]
    return max(systems, key=lambda e: inside[e.id], default=None)


def _owners(elements: list[Element]) -> Callable[[str], str]:
    """Which part a path belongs to: the one with the longest folder that holds it."""
    places: dict[str, str] = {}
    for e in elements:
        path = e.source.partition(":")[0]
        if not path or e.kind not in ("container", "component"):
            continue
        # A container is found by its manifest, and is the folder around it.
        folder = str(PurePosixPath(path).parent) if e.kind == "container" and "." in PurePosixPath(path).name else path
        if folder != ".":
            places.setdefault(folder, e.id)

    def owner(path: str) -> str:
        here = PurePosixPath(path)
        return next((places[str(p)] for p in (here, *here.parents) if str(p) in places), "")

    return owner


def export(graph: Graph, repository: Repository | None = None, addresses: dict[str, str] | None = None) -> str:
    """The graph as JSON. `addresses` says which page of the site shows a node."""
    at = {n.id: i for i, n in enumerate(graph.nodes)}
    degree = Counter(i for x in graph.links for i in (x.source, x.target))
    project = repository.name if repository else ""
    nodes = [
        {
            "id": n.id,
            "kind": n.kind,
            "title": n.title,
            "summary": n.summary,
            "path": n.path,
            "project": project,
            "source_url": repository.at(n.path) if repository else "",
            "permalink": (addresses or {}).get(n.id, ""),
            "aliases": [],
            "tags": n.tags,
            "words": n.words,
            "degree": degree[n.id],
        }
        for n in graph.nodes
    ]
    edges = [[at[x.source], at[x.target]] for x in graph.links]
    kinds = [x.says for x in graph.links]
    print_ = hashlib.sha256(json.dumps([nodes, edges, kinds], sort_keys=True).encode()).hexdigest()[:16]
    counts = {"notes": len(nodes), "edges": len(edges), **Counter(n.kind for n in graph.nodes)}
    out = {"schema_version": "1.0", "fingerprint": print_, "counts": counts, "nodes": nodes}
    return json.dumps({**out, "edges": edges, "edge_kinds": kinds}, ensure_ascii=False, separators=(",", ":")) + "\n"
