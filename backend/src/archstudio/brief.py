"""What somebody has to know before they work on a repository, from four sides.

Technical: what it is made of. Functional: what it does and for whom. Contextual: what is written about it and
what is around it. Governance: which rules hold, what was decided, and how to change it. People read it on the
public site and agents get it over MCP, and it is the same answer.
"""

from __future__ import annotations

from collections import Counter

from pydantic import BaseModel, Field

from . import checks
from .graph import own_system
from .model import Model
from .repository import Repository


class Item(BaseModel):
    id: str = ""
    title: str
    says: str = ""
    path: str = Field("", description="A file of the repository, or an address.")


class Technical(BaseModel):
    parts: list[Item] = Field(default_factory=list, description="The systems and containers of its own.")
    outside: list[Item] = Field(default_factory=list, description="What it relies on and does not control.")
    made_with: list[str] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)


class Functional(BaseModel):
    people: list[Item] = Field(default_factory=list)
    features: list[Item] = Field(default_factory=list)
    planned: int = Field(0, description="Features that are not there yet.")
    flows: list[Item] = Field(default_factory=list)
    goals: list[Item] = Field(default_factory=list)


class Contextual(BaseModel):
    facts: dict[str, str] = Field(default_factory=dict)
    read_first: list[Item] = Field(default_factory=list)
    takes_from: list[Item] = Field(default_factory=list)
    gives_to: list[Item] = Field(default_factory=list)


class CheckedRule(BaseModel):
    says: str
    kept: bool


class Governance(BaseModel):
    owner: str = ""
    reviewers: dict[str, str] = Field(default_factory=dict, description="Who reviews what.")
    documents: list[Item] = Field(default_factory=list, description="Its constitution, guides and records.")
    rules: list[CheckedRule] = Field(default_factory=list, description="Checked by a program, on every change.")
    decided: dict[str, int] = Field(default_factory=dict, description="Decisions by status.")
    waiting: list[Item] = Field(default_factory=list, description="Decisions that wait for an answer.")
    open_points: list[str] = Field(default_factory=list)
    differences: int | None = Field(None, description="Between the design and the code. Empty when not compared.")
    to_change: list[str] = Field(default_factory=list)


class Brief(BaseModel):
    name: str
    summary: str
    technical: Technical
    functional: Functional
    contextual: Contextual
    governance: Governance


TO_CHANGE = (
    "Read the decisions about the parts you will touch. A decision that is accepted holds until another one replaces it.",
    "Change the design in the same pull request as the code, so the two still match.",
    "Give a change that is hard to undo a decision with the status `proposed`: a new container or outside system, another "
    "technology, data or an operation that goes away, a rule that is loosened. A person accepts it.",
    "Check it before you ask for a review: `archstudio check`, `archstudio drift` and `archstudio changes`.",
)


def brief(
    model: Model,
    repository: Repository | None = None,
    *,
    landscape: Model | None = None,
    system: str = "",
    differences: int | None = None,
    public: bool = False,
) -> Brief:
    """`public` leaves out what says where the system is weak."""
    repo = repository or Repository(name=model.name)
    own = own_system(model)
    findings = [f for f in checks.run(model) if f.accepted is None and f.severity != "info"]
    broken = {f.rule for f in findings}
    if public:
        findings = [f for f in findings if f.rule not in checks.SECURITY]
    mine = [e for e in model.elements if not e.external]
    made = Counter(t.strip() for e in mine if e.kind == "container" for t in e.technology.split(",") if t.strip())
    ready = [f for f in repo.features if f.status not in ("planned", "deprecated", "tbd")]
    pages = {p.id: p for p in repo.pages}

    def neighbours(outgoing: bool) -> list[Item]:
        by_id = {e.id: e for e in landscape.elements} if landscape else {}
        ties = [(r.to if outgoing else r.from_, r.label) for r in (landscape.relations if landscape else [])
                if (r.from_ if outgoing else r.to) == system]  # fmt: skip
        return [
            Item(id=i, title=by_id[i].name, says=label or by_id[i].description, path=by_id[i].url) for i, label in ties
        ]

    def standing(*ids: str) -> list[Item]:
        out: dict[str, Item] = {}
        for id in ids:
            for path in pages[id].links if id in pages else []:
                file = path.partition("#")[0]
                doc = next((d for d in repo.documents if d.path == file), None)
                out.setdefault(
                    file,
                    Item(
                        title=doc.title if doc else pages[id].title,
                        says=doc.summary if doc else pages[id].says,
                        path=path,
                    ),
                )
        return list(out.values())

    return Brief(
        name=repo.name if repository else model.name,
        summary=model.description or (own.description if own else "") or (repo.documents[0].summary if repo.documents else ""),
        technical=Technical(
            parts=[Item(id=e.id, title=e.name, says=_with(e.description, e.technology), path=e.source) for e in mine
                   if e.kind in ("system", "container")],
            outside=[Item(id=e.id, title=e.name, says=e.description, path=e.url) for e in model.elements
                     if e.external and e.kind != "person"],
            made_with=[t for t, _ in made.most_common(12)],
            counts={"parts": len(model.elements), "data": len(model.entities), "operations": len(model.operations),
                    "documents": len(repo.documents)},
        ),
        functional=Functional(
            people=[Item(id=e.id, title=e.name, says=e.description) for e in model.elements if e.kind == "person"],
            features=[Item(id=f.id, title=f.title, says=f.says, path=f.path) for f in ready],
            planned=len(repo.features) - len(ready),
            flows=[Item(id=f.id, title=f.name, says=f.description) for f in model.flows],
            goals=[Item(id=q.id, title=q.attribute.capitalize(), says=_with(q.scenario, q.measure)) for q in model.qualities],
        ),
        contextual=Contextual(
            facts={k: v for k, v in (("repository", repo.url), ("license", repo.license), ("version", repo.version),
                                     ("languages", ", ".join(repo.languages))) if v},
            read_first=standing("identity", "docs", "start", "contributing"),
            takes_from=neighbours(True),
            gives_to=neighbours(False),
        ),
        governance=Governance(
            owner=model.owner or (own.owner if own else ""),
            reviewers=repo.owners,
            documents=standing("mission", "governance", "contributing", "roadmap", "changelog", "security"),
            rules=[CheckedRule(says=c.description, kept=c.id not in broken) for c in model.constraints],
            decided=dict(Counter(d.status for d in model.decisions)),
            waiting=[Item(id=d.id, title=d.title, says=d.context.split("\n")[0], path=d.source) for d in model.proposals()],
            open_points=[f"{f.message}. {f.fix}" for f in findings],
            differences=differences,
            to_change=list(TO_CHANGE),
        ),
    )  # fmt: skip


def _with(text: str, more: str) -> str:
    return f"{text.rstrip('.')}. {more}" if text and more else text or more


def text(b: Brief) -> str:
    """The brief as Markdown."""
    out = [f"# {b.name}", "", f"> {b.summary}", ""]

    def items(title: str, xs: list[Item], most: int = 40) -> None:
        if xs:
            out.extend([f"### {title}", ""])
            for x in xs[:most]:
                name = (
                    f"[{x.title}]({x.path})"
                    if x.path.startswith("http")
                    else f"{x.title} (`{x.path}`)"
                    if x.path
                    else x.title
                )
                out.append(f"- {name}" + (f": {x.says}" if x.says else ""))
            out.extend([f"- and {len(xs) - most} more"] if len(xs) > most else [])
            out.append("")

    t, f, c, g = b.technical, b.functional, b.contextual, b.governance
    out += ["## Technical: what it is made of", ""]
    if t.made_with:
        out += [f"Made with {', '.join(t.made_with)}.", ""]
    items("Its parts", t.parts)
    items("What it relies on", t.outside)
    out += ["## Functional: what it does, and for whom", ""]
    items("Who uses it", f.people)
    items("Features", f.features)
    items("How it works, step by step", f.flows)
    items("What it has to be good at", f.goals)
    out += ["## Contextual: what is written about it, and what is around it", ""]
    out += [*(f"- {k.capitalize()}: {v}" for k, v in c.facts.items()), ""] if c.facts else []
    items("Read first", c.read_first)
    items("It takes from", c.takes_from)
    items("Takes from it", c.gives_to)
    out += ["## Governance: who decides, and how to change it", ""]
    if g.owner:
        out += [f"Owner: {g.owner}.", ""]
    if g.differences is not None:
        out += [
            "The design matches the code."
            if not g.differences
            else f"The design and the code differ in {g.differences} places.",
            "",
        ]
    items("Its rules and records", g.documents)
    if g.rules:
        out += [
            "### Rules that are checked",
            "",
            *(f"- {'Kept' if r.kept else 'Broken'}: {r.says}" for r in g.rules),
            "",
        ]
    if g.decided:
        out += [f"Decisions: {', '.join(f'{n} {s}' for s, n in g.decided.items())}.", ""]
    items("Decisions that wait for an answer", g.waiting)
    if g.open_points:
        out += ["### Open points", "", *(f"- {x}" for x in g.open_points), ""]
    out += ["### To change something", "", *(f"{i}. {x}" for i, x in enumerate(g.to_change, start=1))]
    return "\n".join(out).rstrip() + "\n"
