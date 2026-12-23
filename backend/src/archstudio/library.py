"""The library: frameworks, patterns, templates and reference architectures, read from files."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from ruamel.yaml import YAML

from .store import SUFFIX, loads

Section = Literal["frameworks", "patterns", "templates", "reference"]
SECTIONS: tuple[Section, ...] = ("frameworks", "patterns", "templates", "reference")


class Entry(BaseModel):
    id: str
    section: Section
    title: str
    summary: str
    tags: list[str] = Field(default_factory=list)
    related: list[str] = Field(default_factory=list)


class Page(Entry):
    body: str = Field(description="Markdown, or the model's YAML for a reference architecture.")


def pages(root: Path) -> list[Page]:
    out: list[Page] = []
    for section in SECTIONS:
        folder = root / section
        for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
            if path.name != "README.md":
                out.append(_markdown(section, path))
        for path in sorted(folder.glob(f"*{SUFFIX}")) if folder.is_dir() else []:
            text = path.read_text(encoding="utf-8")
            model = loads(text)
            tags = sorted({e.type for e in model.elements if e.kind == "container"})
            out.append(
                Page(
                    id=path.name.removesuffix(SUFFIX),
                    section=section,
                    title=model.name,
                    summary=model.description,
                    tags=tags,
                    body=text,
                )
            )
    return out


def _markdown(section: Section, path: Path) -> Page:
    text = path.read_text(encoding="utf-8")
    _, head, body = text.split("---\n", 2)
    meta = YAML(typ="safe", pure=True).load(head)
    return Page(id=path.stem, section=section, body=body.strip() + "\n", **meta)


def search(items: list[Page], query: str) -> list[Page]:
    words = query.lower().split()
    hits = []
    for p in items:
        title, rest = p.title.lower(), f"{p.summary} {' '.join(p.tags)}".lower()
        score = sum(6 * (w in title) + 3 * (w in rest) + (w in p.body.lower()) for w in words)
        if score and all(w in f"{title} {rest} {p.body.lower()}" for w in words):
            hits.append((score, p))
    return [p for _, p in sorted(hits, key=lambda x: (-x[0], x[1].title))]
