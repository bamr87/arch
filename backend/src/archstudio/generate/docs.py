"""Documents from the model: an arc42 architecture description and one file per decision."""

from __future__ import annotations

from ..checks import run, threats
from ..model import Decision, Index, Model
from .diagrams import mermaid_er, mermaid_flow, mermaid_view, views_of


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    cell = lambda x: str(x).replace("|", "\\|").replace("\n", " ") or "–"  # noqa: E731
    return [
        f"| {' | '.join(head)} |",
        f"| {' | '.join('---' for _ in head)} |",
        *(f"| {' | '.join(cell(c) for c in r)} |" for r in rows),
        "",
    ]


def arc42(model: Model) -> str:
    """The twelve arc42 sections, filled from the model. An empty section says what is missing."""
    index = Index(model)
    name = lambda i: index.by_id[i].name  # noqa: E731
    out = [f"# {model.name}: architecture", ""]
    if model.description:
        out += [f"> {model.description}", ""]
    out += ["Generated from the architecture model. Change the model and generate again.", ""]

    def section(n: int, title: str, body: list[str], missing: str) -> None:
        out.extend([f"## {n}. {title}", "", *(body or [f"_{missing}_", ""])])

    people = [e for e in model.elements if e.kind == "person"]
    section(
        1,
        "Introduction and goals",
        ["### Who it is for", "", *_table(["Person", "Needs"], [[p.name, p.description] for p in people])]
        if people
        else [],
        "Add people to the model to say who this is for.",
    )
    section(
        2,
        "Constraints",
        _table(["Constraint", "Severity"], [[c.description, c.severity] for c in model.constraints])
        if model.constraints
        else [],
        "Add constraints to the model. They are also checked on every change.",
    )
    outside = [e for e in model.elements if e.external]
    section(
        3,
        "Context and scope",
        _table(["Outside system", "Purpose"], [[e.name, e.description] for e in outside]) if outside else [],
        "Nothing outside this system is modelled.",
    )
    tech: dict[str, list[str]] = {}
    for e in model.elements:
        if e.kind == "container" and e.technology:
            tech.setdefault(e.technology, []).append(e.name)
    section(
        4,
        "Solution strategy",
        _table(["Technology", "Used by"], [[t, ", ".join(xs)] for t, xs in sorted(tech.items())]) if tech else [],
        "Set `technology` on the containers.",
    )
    blocks: list[str] = []
    runtime = ("deployment",)
    for v in views_of(model, ""):
        if v.kind not in runtime:
            blocks += [f"### {v.name}", "", "```mermaid", mermaid_view(model, v).rstrip(), "```", ""]
    containers = [e for e in model.elements if e.kind == "container"]
    if containers:
        blocks += ["### Containers", ""]
        blocks += _table(
            ["Container", "Technology", "Responsibility", "Owner"],
            [[e.name, e.technology, e.description, e.owner or model.owner] for e in containers],
        )
    if model.entities:
        blocks += ["### Data", "", "```mermaid", mermaid_er(model.entities).rstrip(), "```", ""]
    section(5, "Building blocks", blocks, "The model has no elements yet.")
    flows: list[str] = []
    for f in model.flows:
        flows += [f"### {f.name}", "", *([f.description, ""] if f.description else [])]
        flows += ["```mermaid", mermaid_flow(model, f).rstrip(), "```", ""]
    section(6, "Runtime", flows, "Add flows to the model to show how the parts work together.")
    places: list[str] = []
    for v in views_of(model, ""):
        if v.kind in runtime:
            places += ["```mermaid", mermaid_view(model, v).rstrip(), "```", ""]
    section(7, "Deployment", places, "Set `runs_on` on the containers to show where they run.")
    found = threats(model)
    section(
        8,
        "Crosscutting concepts",
        [
            "### Threats",
            "",
            *_table(
                ["Category", "Threat", "Mitigation", "State"],
                [[t.category, t.threat, t.mitigation, t.status] for t in found],
            ),
        ]
        if found
        else [],
        "No relation crosses a trust boundary in this model.",
    )
    section(
        9,
        "Decisions",
        _table(
            ["Decision", "Status", "Date"],
            [[f"[{d.title}](adr/{adr_name(i, d)})", d.status, d.date] for i, d in _numbered(model)],
        )
        if model.decisions
        else [],
        "No decision is recorded.",
    )
    section(
        10,
        "Quality",
        _table(["Attribute", "Scenario", "Measure"], [[q.attribute, q.scenario, q.measure] for q in model.qualities])
        if model.qualities
        else [],
        "Add quality scenarios with a measure.",
    )
    findings = run(model)
    section(
        11,
        "Risks and technical debt",
        _table(
            ["Severity", "Finding", "What to do"],
            [
                [f.severity, f.message, f"Accepted: {f.accepted}" if f.accepted else f.fix]
                for f in findings
                if f.severity != "info"
            ],
        )
        if any(f.severity != "info" for f in findings)
        else [],
        "The checks found nothing above information level.",
    )
    section(
        12,
        "Glossary",
        _table(
            ["Term", "Meaning"],
            [[name(e.id), e.description] for e in model.elements if e.description and e.kind != "component"],
        ),
        "Describe the elements to fill the glossary.",
    )
    return "\n".join(out).rstrip() + "\n"


def _numbered(model: Model) -> list[tuple[int, Decision]]:
    return list(enumerate(model.decisions, start=1))


def adr_name(number: int, d: Decision) -> str:
    return f"{number:04d}-{d.id}.md"


def adrs(model: Model) -> dict[str, str]:
    index = Index(model)
    out = {}
    for i, d in _numbered(model):
        lines = [f"# {i:04d}. {d.title}", "", f"- **Status:** {d.status}"]
        if d.date:
            lines.append(f"- **Date:** {d.date}")
        if d.elements:
            lines.append(f"- **Affects:** {', '.join(index.by_id[x].name for x in d.elements)}")
        for title, text in (("Context", d.context), ("Decision", d.decision), ("Consequences", d.consequences)):
            if title == "Decision" and d.options:
                lines += ["", "## Options", "", *(f"- {o}" for o in d.options)]
            lines += ["", f"## {title}", "", text.strip() or "_Not written yet._"]
        out[f"adr/{adr_name(i, d)}"] = "\n".join(lines) + "\n"
    return out
