"""`archstudio`: the same work as the studio, for a terminal, a pipeline or an agent.

The command is not called `arch`, because macOS and Linux both ship one that prints the CPU type.
Exit codes: 0 fine, 1 the answer is no (findings, drift), 2 the request made no sense.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import TypeAdapter, ValidationError

from . import __version__, checks
from .config import settings
from .edit import Edit, EditError, apply
from .extract import EXTRACTORS, SourceTree, extract_path
from .generate import GENERATORS, CannotGenerate, File, generate
from .model import Model, ModelError, json_schema
from .store import SUFFIX, Workspace, dumps, loads

app = typer.Typer(help=__doc__, no_args_is_help=True, add_completion=False, pretty_exceptions_enable=False)
Json = Annotated[bool, typer.Option("--json", help="Print JSON.")]
ModelFile = Annotated[Path, typer.Argument(help="A *.arch.yml file, or - for standard input.")]


def _fail(message: str) -> typer.Exit:
    typer.echo(message, err=True)
    return typer.Exit(2)


def _read(path: Path) -> Model:
    try:
        return loads(sys.stdin.read() if str(path) == "-" else path.read_text(encoding="utf-8"))
    except OSError as e:
        raise _fail(f"{path}: {e.strerror}") from e
    except ModelError as e:
        raise _fail("\n".join(f"{path}: {p.field}: {p.message}" for p in e.problems)) from e


def _print(data: Any) -> None:
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False))


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(__version__)


@app.command()
def extract(
    folder: Annotated[Path, typer.Argument(help="The code to read.")] = Path("."),
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Write the model here.")] = None,
    name: Annotated[str, typer.Option(help="Name of the system.")] = "",
    only: Annotated[list[str] | None, typer.Option(help=f"One of {', '.join(EXTRACTORS)}. Repeatable.")] = None,
    force: Annotated[bool, typer.Option(help="Replace the output file.")] = False,
) -> None:
    """Read a model out of code."""
    if not folder.is_dir():
        raise _fail(f"{folder} is not a folder")
    if only and (unknown := set(only) - set(EXTRACTORS)):
        raise _fail(f"no extractor is called {', '.join(sorted(unknown))}")
    x = extract_path(folder, name, only)
    for w in x.warnings:
        typer.echo(f"warning: {w}", err=True)
    if output is None:
        typer.echo(dumps(x.model), nl=False)
        return
    if output.exists() and not force:
        raise _fail(f"{output} exists; use --force to replace it, or `drift` to compare")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(dumps(x.model), encoding="utf-8")
    found = f"{len(x.model.elements)} elements, {len(x.model.relations)} relations, {len(x.model.entities)} entities"
    typer.echo(f"{output}: {found} from {', '.join(x.used) or 'nothing'}", err=True)


@app.command(name="generate")
def generate_files(
    model: ModelFile,
    generator: Annotated[str, typer.Argument(help=f"One of {', '.join(GENERATORS)}.")],
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Folder to write to.")] = None,
    option: Annotated[list[str] | None, typer.Option("--set", help="An option, as name=value. Repeatable.")] = None,
    check: Annotated[bool, typer.Option(help="Write nothing; exit 1 when a file would change.")] = False,
) -> None:
    """Turn a model into diagrams, code, infrastructure or documents."""
    pairs = dict(x.split("=", 1) if "=" in x else (x, "") for x in option or [])
    try:
        files = generate(_read(model), generator, pairs)
    except CannotGenerate as e:
        raise _fail(str(e)) from e
    if output is None:
        if check:
            raise _fail("--check needs --output")
        typer.echo(files[0].content if len(files) == 1 else _joined(files), nl=False)
        return
    changed = [f for f in files if not (output / f.path).is_file() or (output / f.path).read_text() != f.content]
    if check:
        for f in changed:
            typer.echo(f"{output / f.path} is out of date")
        raise typer.Exit(1 if changed else 0)
    for f in files:
        target = output / f.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f.content, encoding="utf-8")
        typer.echo(str(target))


def _joined(files: list[File]) -> str:
    return "\n".join(f"==> {f.path} <==\n{f.content}" for f in files)


@app.command()
def check(
    models: Annotated[list[Path], typer.Argument(help="Model files.")],
    strict: Annotated[bool, typer.Option(help="Fail on warnings too.")] = False,
    as_json: Json = False,
) -> None:
    """Judge models. Exits 1 on an error that nobody accepted."""
    found = {path: checks.run(_read(path)) for path in models}
    if as_json:
        plain = {str(path): [f.model_dump() for f in xs] for path, xs in found.items()}
        _print(plain if len(plain) > 1 else next(iter(plain.values())))
    failed = False
    for path, xs in found.items():
        active = [f.severity for f in xs if f.accepted is None]
        failed = failed or "error" in active or (strict and "warning" in active)
        if as_json:
            continue
        for f in xs:
            if f.accepted:
                typer.echo(f"accepted  {f.message} ({f.accepted})")
            elif f.severity != "info":
                typer.echo(f"{f.severity:<9} {f.message}\n          {f.fix}  [{f.key}]")
        counts = ", ".join(f"{active.count(s)} {s}" for s in ("error", "warning", "info"))
        typer.echo(f"{path}: {counts}" if len(models) > 1 else counts)
    raise typer.Exit(1 if failed else 0)


@app.command()
def proposals(
    models: Annotated[list[Path], typer.Argument(help="Model files.")],
    as_json: Json = False,
) -> None:
    """List the decisions that wait for an answer, in all of these models."""
    found = {path: _read(path).proposals() for path in models}
    if as_json:
        _print({str(path): [d.model_dump(mode="json") for d in xs] for path, xs in found.items() if xs})
        return
    for path, xs in found.items():
        for d in xs:
            typer.echo(f"{path.name.removesuffix(SUFFIX)}/{d.id}\n  {d.title}")
    typer.echo(f"{sum(map(len, found.values()))} proposed decisions")


@app.command()
def edit(
    model: ModelFile,
    edits: Annotated[Path, typer.Argument(help="A JSON list of edits, or - for standard input.")] = Path("-"),
    dry_run: Annotated[bool, typer.Option(help="Print the result and leave the file alone.")] = False,
) -> None:
    """Change parts of a model from a list of edits, keeping its references valid and its comments."""
    before = _read(model)
    try:
        text = sys.stdin.read() if str(edits) == "-" else edits.read_text(encoding="utf-8")
        after = apply(before, TypeAdapter(list[Edit]).validate_json(text))
    except OSError as e:
        raise _fail(f"{edits}: {e.strerror}") from e
    except ValidationError as e:
        raise _fail("\n".join(f"{'.'.join(map(str, p['loc']))}: {p['msg']}" for p in e.errors())) from e
    except EditError as e:
        raise _fail(str(e)) from e
    except ModelError as e:
        raise _fail("\n".join(f"{p.field}: {p.message}" for p in e.problems)) from e
    out = dumps(after, model.read_text(encoding="utf-8"))
    if dry_run:
        typer.echo(out, nl=False)
    else:
        model.write_text(out, encoding="utf-8")
        typer.echo(str(model), err=True)


@app.command()
def threats(model: ModelFile, as_json: Json = False) -> None:
    """List the STRIDE threats on every trust boundary."""
    found = checks.threats(_read(model))
    if as_json:
        _print([t.model_dump() for t in found])
        return
    for t in found:
        typer.echo(f"{t.status:<9} {t.category:<11} {t.threat}\n{'':<21} {t.mitigation}")


@app.command()
def drift(
    model: ModelFile,
    folder: Annotated[Path, typer.Argument(help="The code to compare with.")] = Path("."),
    only: Annotated[list[str] | None, typer.Option(help="Extractor to use. Repeatable.")] = None,
    take: Annotated[bool, typer.Option(help="Write the code's side of every difference into the model.")] = False,
    as_json: Json = False,
) -> None:
    """Compare a model with the code it describes. Exits 1 when they disagree."""
    from .drift import drift as run
    from .drift import settle

    if not folder.is_dir():
        raise _fail(f"{folder} is not a folder")
    if only and (unknown := set(only) - set(EXTRACTORS)):
        raise _fail(f"no extractor is called {', '.join(sorted(unknown))}")
    design, code = _read(model), SourceTree(root=folder)
    if not take:
        d = run(design, code, only)
    else:
        design, d = settle(design, code, only)
        model.write_text(dumps(design, model.read_text(encoding="utf-8")), encoding="utf-8")
    for w in d.warnings:
        typer.echo(f"warning: {w}", err=True)
    if as_json:
        _print([x.model_dump() for x in d.differences])
    else:
        for x in d.differences:
            typer.echo(f"{x.change:<13} {x.message}" + (f"  ({x.source})" if x.source else ""))
        typer.echo(f"{len(d.differences)} differences" if d.differences else "The model matches the code")
    raise typer.Exit(1 if d.differences else 0)


@app.command()
def populate(
    landscape: ModelFile,
    folder: Annotated[Path, typer.Argument(help="Where the systems' code is, with the registry that lists them.")],
    system: Annotated[list[str] | None, typer.Option(help="Only this system. Repeatable.")] = None,
    take: Annotated[bool, typer.Option(help="Write the code's side of every difference into the designs.")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Say what would happen, and save nothing.")] = False,
    as_json: Json = False,
) -> None:
    """Make the design that each system of a landscape lacks, and compare the others. Exits 1 when some differ."""
    from .landscape import populate as run

    if not folder.is_dir():
        raise _fail(f"{folder} is not a folder")
    _read(landscape)
    if not landscape.name.endswith(SUFFIX):
        raise _fail(f"the landscape's file has to be called <id>{SUFFIX}, because the designs are saved beside it")
    space = Workspace(landscape.resolve().parent)
    try:
        rows = run(space, landscape.name.removesuffix(SUFFIX), folder, systems=system or (), take=take, dry_run=dry_run)
    except ValueError as e:
        raise _fail(str(e)) from e
    if as_json:
        _print([r.model_dump() for r in rows])
    else:
        for r in rows:
            typer.echo(f"{r.state:<9} {r.id}" + (f"  {r.differences} differences" if r.differences else ""))
            for w in r.warnings:
                typer.echo(f"  warning: {w}", err=True)
    raise typer.Exit(1 if any(r.state in ("differs", "missing") for r in rows) else 0)


@app.command(name="format")
def format_file(
    files: Annotated[list[Path], typer.Argument(help="Model files.")],
    check: Annotated[bool, typer.Option("--check", help="Write nothing; exit 1 when a file would change.")] = False,
) -> None:
    """Rewrite model files in the standard layout, keeping comments."""
    changed = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        tidy = dumps(_read(path), text)
        if tidy != text:
            changed.append(path)
            if not check:
                path.write_text(tidy, encoding="utf-8")
    for path in changed:
        typer.echo(f"{path}: {'would be reformatted' if check else 'reformatted'}")
    if check and changed:
        raise typer.Exit(1)


@app.command()
def schema() -> None:
    """Print the JSON Schema of arch-model/v1."""
    _print(json_schema())


@app.command()
def reference() -> None:
    """Print the reference: the model's words, extractors, generators, rules, MCP tools and commands."""
    typer.echo(_reference(), nl=False)


def _reference() -> str:
    from typing import get_args

    from typer.main import get_command

    from . import model as m
    from .mcp_server import server

    def table(head: list[str], rows: list[list[str]]) -> list[str]:
        line = "| {} |".format
        cells = [[" ".join(c.split()).replace("|", "\\|") for c in row] for row in rows]
        return ["", *(line(" | ".join(r)) for r in [head, ["---"] * len(head), *cells])]

    def words(of: Any) -> str:
        return ", ".join(f"`{w}`" for w in get_args(of))

    tools = [[f"`{t.name}`", t.description or ""] for t in asyncio.run(server.list_tools())]
    commands = get_command(app).commands
    out = [
        "# Reference",
        "",
        "> What the model can say, and everything that reads, judges and writes it. Printed by `archstudio reference`.",
        "",
        "## The model",
        "",
        "A model is one YAML file, `<name>.arch.yml`, that starts with `schema: arch-model/v1`. "
        "[`schema/arch-model.schema.json`](../schema/arch-model.schema.json) is the full contract. These are its words:",
        *table(
            ["Where", "Words"],
            [
                ["Element `kind`: its level", words(m.Kind)],
                ["Element `type`: its role", words(m.ElementType)],
                ["Relation `kind`", words(m.RelationKind)],
                ["Trust `zone`, from outside to inside", words(m.Zone)],
                ["`data` class", words(m.DataClass)],
                ["Field `type`", words(m.FieldType)],
                ["View `kind`", words(m.ViewKind)],
            ],
        ),
        "",
        "## Extractors: code to model",
        *table(["Id", "Reads", "Finds"], [[f"`{x.id}`", x.reads, x.finds] for x, _ in EXTRACTORS.values()]),
        "",
        "## Generators: model to files",
        *table(
            ["Id", "Group", "Makes", "Needs", "Options"],
            [
                [f"`{g.id}`", g.group, g.makes, g.needs, ", ".join(f"`{o.id}`" for o in g.options)]
                for g, _ in GENERATORS.values()
            ],
        ),
        "",
        "## Rules",
        "",
        "`archstudio check` runs these and the model's own `constraints`. A finding you accept goes into `accepted` with a reason.",
        *table(
            ["Rule", "Severity", "Finds", "Why"],
            [[f"`{r.id}`", r.severity, r.title, r.why] for r, _ in checks.RULES.values()],
        ),
        "",
        "## MCP tools",
        "",
        "All of them read. None saves a file.",
        *table(["Tool", "What it does"], tools),
        "",
        "## Commands",
        "",
        "`archstudio <command> --help` has the options. Exit codes: 0 fine, 1 the answer is no, 2 the request made no sense.",
        *table(["Command", "What it does"], [[f"`{name}`", c.help or ""] for name, c in commands.items()]),
        "",
    ]
    return "\n".join(out)


@app.command()
def openapi() -> None:
    """Print the OpenAPI document of the studio's API."""
    from .app import create_app

    _print(create_app().openapi())


@app.command()
def serve(
    host: Annotated[
        str, typer.Option(help="Address to listen on. There is no sign-in, so keep it on loopback.")
    ] = "127.0.0.1",
    port: Annotated[int, typer.Option(envvar="ARCH_PORT")] = 8121,
    reload: Annotated[bool, typer.Option(help="Restart when the code changes.")] = False,
) -> None:
    """Run the studio."""
    import uvicorn

    # The server makes its own settings, maybe in another process. This is how they learn the address.
    os.environ.setdefault("ARCH_PUBLIC_URL", f"http://127.0.0.1:{port}")
    settings.cache_clear()
    typer.echo(f"arch studio on http://{host}:{port}, models in {settings().models_dir}", err=True)
    uvicorn.run("archstudio.app:create_app", factory=True, host=host, port=port, reload=reload, log_level="warning")


@app.command()
def mcp(
    read_only: Annotated[bool, typer.Option("--read-only", help="Agents can look, and save nothing.")] = False,
) -> None:
    """Run the MCP server on standard input and output, for AI agents. A running studio also has it at /mcp."""
    from .mcp_server import server

    if read_only:
        os.environ["ARCH_READ_ONLY"] = "true"
        settings.cache_clear()

    server.run()


def main() -> None:
    app()


__all__ = ["SUFFIX", "app", "main"]
