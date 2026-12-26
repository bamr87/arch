"""Extractors for source code: Python, JavaScript/TypeScript, SQL and OpenAPI."""

from __future__ import annotations

import ast
import json
import logging
import re
import tomllib
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import PurePosixPath
from typing import Any

import sqlglot
from sqlglot import exp

from ..model import slug
from .common import ASIDE, Builder, fields, from_name, operation_key, shorten, sql_type
from .django import routes
from .infra import yaml_documents

TESTS = re.compile(ASIDE.pattern + r"|\.(test|spec|stories)\.|(^|/)(test_|conftest|tests?\.py$)")
# It logs every statement it does not model. Only CREATE TABLE matters here, and a file that fails is a warning.
logging.getLogger("sqlglot").setLevel(logging.ERROR)


def claim(b: Builder, folder: str, name: str, **extra: Any) -> str:
    """The container that owns a folder: the one Compose builds from it, or a new one."""
    owner = b.folders.get(folder)
    if owner is None:
        id = slug(name)
        if id in b.folders.values() and not _built_from(b, id, folder, extra.get("type")):
            # Another folder is already the code of something with this name.
            here = PurePosixPath(folder)
            other = here.name and slug(here.name) != id
            id = f"{name}-{here.name}" if other else f"{here.parent.name or b.tree.name}-{name}"
            extra = {"name": name, **extra}
        owner = b.element(id, kind="container", **extra)
        b.folders[folder] = owner
    else:
        b.element(owner, **{k: v for k, v in extra.items() if k not in ("type", "name", "source")})
    return owner


def _built_from(b: Builder, id: str, folder: str, type: Any) -> bool:
    """Whether a service's image is built from around this folder, so that both are the same program."""
    around = any(owner == id and PurePosixPath(folder).is_relative_to(f) for f, owner in b.folders.items())
    # What a person installs is not in an image.
    return around and "compose" in b.elements[id].source and type not in ("desktop", "mobile")


# --------------------------------------------------------------------------- Python

FRAMEWORKS = ("fastapi", "django", "flask", "litestar", "starlette", "aiohttp", "typer", "click")
COMMANDS = ("typer", "click")
HTTP = {"get": "GET", "post": "POST", "put": "PUT", "patch": "PATCH", "delete": "DELETE"}


def python(b: Builder) -> None:
    files = [p for p in b.tree.glob("*.py") if not TESTS.search(p)]
    projects: dict[str, dict[str, str]] = defaultdict(dict)
    for root, name in _packages(files).items():
        projects[_project_folder(b, root)][root] = name
    trees: dict[str, ast.Module] = {}
    for project, packages in projects.items():
        for path in files:
            if any(path.startswith(f"{root}/") for root in packages):
                try:
                    trees[path] = ast.parse(b.tree.read(path))
                except (SyntaxError, ValueError, RecursionError):
                    b.warn(f"{path}: not readable as Python")
        owner = _python_project(b, project, packages, files)
        mine = {p: t for p, t in trees.items() if any(p.startswith(f"{root}/") for root in packages)}
        if len(packages) > 1:
            # Django apps side by side, for one: each package is a part, not each of its files.
            _python_parts(b, owner, mine, {root: "" for root in packages})
        else:
            _python_parts(b, owner, mine, dict.fromkeys(packages, next(iter(packages.values()))))
    classes = _classes(trees)
    alone = {
        p: _parse(text)
        for p in files
        # A hidden folder has what helps to work on the system.
        if p not in trees and not re.search(r"(^|/)\.", p) and ALONE.search(text := b.tree.read(p))
    }
    for path, tree in [*trees.items(), *alone.items()]:
        owner = b.owner_of(path) or (_script(b, path, tree) if path in alone else None)
        if owner:
            with b.reading(path):
                _routes(b, tree, owner, path)
                _orm(b, tree, path, classes)
                if "/migrations/" not in path:
                    _tables_in_python(b, tree, path)
    routes(b, trees)


# A program can be one file outside any package.
ALONE = re.compile(r"^@\w+\.(get|post|put|patch|delete|route)\(\s*['\"]/", re.M)


def _script(b: Builder, path: str, tree: ast.Module) -> str:
    folder = PurePosixPath(path).parent
    needs = b.tree.read(str(folder / "pyproject.toml")), b.tree.read(str(folder / "requirements.txt"))
    label = {"fastapi": "FastAPI"}.get(framework := _framework(*needs), framework.title())
    return claim(
        b,
        str(folder),
        folder.name or b.tree.name,
        type="service",
        technology=f"Python, {label}" if label else "Python",
        description=_summary(tree),
        source=path,
    )


def _tables_in_python(b: Builder, tree: ast.Module, path: str) -> None:
    """Tables that a program creates itself, as SQLite programs do."""
    made_up = {id(x) for node in _nodes(tree) if isinstance(node, ast.JoinedStr) for x in node.values}
    for node in _nodes(tree):
        if id(node) in made_up:
            continue  # a piece of a statement that is only whole at run time
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and CREATES.match(node.value):
            _tables(b, node.value, f"{path}:{node.lineno}", "sqlite")


def _python_project(b: Builder, project: str, packages: dict[str, str], files: list[str]) -> str:
    """The container that a project's packages are the code of."""
    here = PurePosixPath(project)
    manifest = b.tree.read(str(here / "pyproject.toml"))
    django = bool(b.tree.read(str(here / "manage.py")))
    framework = "django" if django else _framework(manifest, b.tree.read(str(here / "requirements.txt")))
    if framework and framework not in COMMANDS:
        kind = "service"
    elif (
        framework
        or any(f"{root}/__main__.py" in files for root in packages)
        or re.search(r"^\[(project|tool\.poetry)\.scripts\]", manifest, re.M)
    ):
        kind = "cli"
    else:
        # Nothing says how it would start by itself.
        kind = "library"
    if django and not manifest and project not in b.folders and (above := b.owner_of(project)):
        # `src/` with `manage.py` inside an image built from the folder above is that image's code.
        b.folders[project] = above
    root, name = next(iter(packages.items()))
    label = {"fastapi": "FastAPI"}.get(framework, framework.title())
    return claim(
        b,
        project,
        name if len(packages) == 1 else _project_name(manifest) or here.name or b.tree.name,
        type=kind,
        technology=f"Python, {label}" if label else "Python",
        description=_about(manifest)
        or (_summary(_parse(b.tree.read(f"{root}/__init__.py"))) if len(packages) == 1 else ""),
        source=root if len(packages) == 1 else project,
    )


def _framework(manifest: str, requirements: str) -> str:
    try:
        project = tomllib.loads(manifest).get("project")
    except tomllib.TOMLDecodeError:
        project = None
    if isinstance(project, dict):
        extras = project.get("optional-dependencies")
        groups = [project.get("dependencies"), *(extras.values() if isinstance(extras, dict) else [])]
        manifest = "\n".join(str(x) for g in groups if isinstance(g, list) for x in g)
    text = manifest + "\n" + requirements
    return next((f for f in FRAMEWORKS if re.search(rf"(^|[\s\"'\[]){f}\b", text, re.I | re.M)), "")


def _project_name(manifest: str) -> str:
    try:
        project = tomllib.loads(manifest).get("project")
    except tomllib.TOMLDecodeError:
        return ""
    return str(project.get("name") or "") if isinstance(project, dict) else ""


def _about(manifest: str) -> str:
    try:
        project = tomllib.loads(manifest).get("project")
    except tomllib.TOMLDecodeError:
        return ""
    about = project.get("description") if isinstance(project, dict) else ""
    return shorten(about) if isinstance(about, str) else ""


def _packages(files: list[str]) -> dict[str, str]:
    """Top-level packages: a folder with `__init__.py` whose parent has none."""
    folders = {str(PurePosixPath(f).parent) for f in files if f.endswith("__init__.py")}
    return {
        f: PurePosixPath(f).name for f in sorted(folders) if str(PurePosixPath(f).parent) not in folders and f != "."
    }


def _project_folder(b: Builder, package: str) -> str:
    for parent in PurePosixPath(package).parents:
        if any(b.tree.read(str(parent / n)) for n in ("pyproject.toml", "setup.py", "requirements.txt", "manage.py")):
            return str(parent)
    return str(PurePosixPath(package).parent)


def _python_parts(b: Builder, owner: str, trees: dict[str, ast.Module], roots: dict[str, str]) -> None:
    """Components of a project, and what they import from each other.

    `roots` maps each package's folder to its name when its files are the parts, or to nothing when it is one part.
    """
    part_of: dict[str, str] = {}
    where: dict[str, tuple[str, list[str]]] = {}
    for path in trees:
        root = next(r for r in roots if path.startswith(f"{r}/"))
        inside = path[len(root) + 1 :]
        module = [PurePosixPath(root).name, *inside.removesuffix(".py").split("/")]
        part = inside.split("/")[0].removesuffix(".py") if roots[root] else module[0]
        if part in ("__init__", "__main__", "migrations"):
            continue
        where[path] = part, module
        if part not in part_of:
            folder = f"{root}/{part}" if roots[root] else root
            whole = path == f"{folder}.py"
            part_of[part] = b.element(
                f"{owner}-{part}",
                kind="component",
                type="module",
                name=part,
                technology="Python",
                parent=owner,
                description=_summary(trees[path] if whole else _parse(b.tree.read(f"{folder}/__init__.py"))),
                source=path if whole else folder,
            )
    for path, (part, module) in where.items():
        for target in _imports(trees[path], module):
            if not (nested := bool(roots[next(r for r in roots if path.startswith(f"{r}/"))])):
                # A script that runs from the top of the repository imports by the whole path.
                target = next((target[r.count("/") :] for r in roots if "/".join(target).startswith(f"{r}/")), target)
            if nested and target[0] != module[0]:
                continue
            other = target[1] if nested and len(target) > 1 else target[0]
            if other in part_of and other != part:
                b.relate(part_of[part], part_of[other], "depends", source=path)


@lru_cache(maxsize=8)
def _nodes(tree: ast.Module) -> tuple[ast.AST, ...]:
    """Every node of a file. Several readers look at one file in turn, and walking it is most of their work."""
    return tuple(ast.walk(tree))


def _parse(text: str) -> ast.Module:
    try:
        return ast.parse(text)
    except (SyntaxError, ValueError):
        return ast.Module(body=[], type_ignores=[])


def _summary(tree: ast.Module) -> str:
    return (ast.get_docstring(tree) or "").strip().split("\n\n")[0].replace("\n", " ")[:240]


def _imports(tree: ast.Module, module: list[str]) -> list[list[str]]:
    out: list[list[str]] = []
    package = module[:-1]
    # What only a type checker imports is not needed to run.
    checked = {
        id(x)
        for node in _nodes(tree)
        if isinstance(node, ast.If) and ast.unparse(node.test).endswith("TYPE_CHECKING")
        for line in node.body
        for x in ast.walk(line)
    }
    for node in _nodes(tree):
        if id(node) in checked:
            continue
        if isinstance(node, ast.Import):
            out += [a.name.split(".") for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            prefix = [*base, *(node.module.split(".") if node.module else [])]
            # `from . import checks` names the module in the import list, not in the path.
            out += [[*prefix, a.name] for a in node.names]
    return out


def _routes(b: Builder, tree: ast.Module, owner: str, path: str) -> None:
    prefixes = {
        t.id: str(k.value.value)
        for n in _nodes(tree)
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
        for k in n.value.keywords
        if k.arg == "prefix" and isinstance(k.value, ast.Constant)
        for t in n.targets
        if isinstance(t, ast.Name)
    }
    for node in _nodes(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for d in node.decorator_list:
            if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.args):
                continue
            first = d.args[0]
            if not (isinstance(first, ast.Constant) and isinstance(first.value, str)):
                continue
            prefix = prefixes.get(d.func.value.id, "") if isinstance(d.func.value, ast.Name) else ""
            route = (prefix + first.value) or "/"
            if not route.startswith("/"):
                continue
            methods = [HTTP[d.func.attr]] if d.func.attr in HTTP else []
            if d.func.attr == "route":
                listed = next((k.value for k in d.keywords if k.arg == "methods"), None)
                items = listed.elts if isinstance(listed, ast.List | ast.Tuple) else []
                methods = [str(x.value).upper() for x in items if isinstance(x, ast.Constant)] or ["GET"]
            for m in methods:
                if m in HTTP.values():
                    summary = (ast.get_docstring(node) or node.name.replace("_", " ").capitalize()).split("\n")[0]
                    b.operation(element=owner, method=m, path=route, summary=summary, source=f"{path}:{node.lineno}")


DJANGO = {
    "AutoField": "integer", "BigAutoField": "bigint", "IntegerField": "integer", "BigIntegerField": "bigint",
    "PositiveIntegerField": "integer", "SmallIntegerField": "integer", "FloatField": "float",
    "DecimalField": "decimal", "BooleanField": "boolean", "DateField": "date", "DateTimeField": "datetime",
    "UUIDField": "uuid", "JSONField": "json", "BinaryField": "bytes", "TextField": "text",
}  # fmt: skip
PYTHON_TYPES = {
    "int": "integer", "float": "float", "Decimal": "decimal", "bool": "boolean", "date": "date",
    "datetime": "datetime", "UUID": "uuid", "dict": "json", "bytes": "bytes", "str": "string",
}  # fmt: skip


Classes = dict[str, tuple[set[str], ast.ClassDef]]


def _classes(trees: dict[str, ast.Module]) -> Classes:
    """Every class by name, with the names it inherits from. A model often gets there through a mixin elsewhere."""
    return {
        n.name: ({ast.unparse(x).rsplit(".", 1)[-1] for x in n.bases} | {ast.unparse(x) for x in n.bases}, n)
        for t in trees.values()
        for n in _nodes(t)
        if isinstance(n, ast.ClassDef)
    }


def _django_line(name: str, classes: Classes, seen: frozenset[str] = frozenset()) -> list[ast.ClassDef] | None:
    """The class and the abstract ones it takes fields from, or None when it is not a Django model."""
    if name not in classes or name in seen:
        return None
    bases, node = classes[name]
    if "models.Model" in bases:
        return [node]
    for base in sorted(bases):
        if base != name and (above := _django_line(base, classes, seen | {name})) is not None:
            return [node, *(x for x in above if _abstract(x))]
    return None


def _abstract(node: ast.ClassDef) -> bool:
    meta = next((x for x in node.body if isinstance(x, ast.ClassDef) and x.name == "Meta"), None)
    return bool(meta) and any(
        isinstance(x, ast.Assign) and _names(x) == ["abstract"] and ast.unparse(x.value) == "True" for x in meta.body
    )


def _orm(b: Builder, tree: ast.Module, path: str, classes: Classes) -> None:
    django = "django" in b.tree.read(path)
    for node in _nodes(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        line = _django_line(node.name, {**classes, node.name: _classes({path: ast.Module([node], [])})[node.name]})
        if line and (django or len(line) > 1):
            if _abstract(node):
                continue
            found = _django_fields(node, [x for c in line[1:] for x in c.body])
        elif any(isinstance(x, ast.Assign) and _names(x) == ["__tablename__"] for x in node.body):
            found = _sqlalchemy_fields(node)
        else:
            continue
        name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", node.name).lower()
        b.entity(
            name,
            name=node.name,
            store=b.store_for(path),
            description=(ast.get_docstring(node) or "").split("\n")[0],
            fields=found,
            source=f"{path}:{node.lineno}",
        )


def _names(node: ast.Assign) -> list[str]:
    return [t.id for t in node.targets if isinstance(t, ast.Name)]


def _flag(call: ast.Call, name: str) -> bool:
    return any(k.arg == name and isinstance(k.value, ast.Constant) and k.value.value is True for k in call.keywords)


def _django_fields(node: ast.ClassDef, inherited: list[ast.stmt] | None = None) -> list[Any]:
    out: list[dict[str, Any]] = []
    for x in [*node.body, *(inherited or [])]:
        if not (
            isinstance(x, ast.Assign)
            and _names(x)
            and isinstance(x.value, ast.Call)
            and isinstance(x.value.func, ast.Attribute)
        ):
            continue
        kind, call = x.value.func.attr, x.value
        if not kind.endswith(("Field", "Key")) or kind == "ManyToManyField":
            continue
        row: dict[str, Any] = {
            "name": _names(x)[0],
            "type": DJANGO.get(kind, "string"),
            "pk": _flag(call, "primary_key"),
            "nullable": _flag(call, "null"),
            "unique": _flag(call, "unique") or kind == "OneToOneField",
        }
        if kind in ("ForeignKey", "OneToOneField") and call.args:
            target = ast.unparse(call.args[0]).strip("'\"").rsplit(".", 1)[-1]
            row |= {"name": f"{row['name']}_id", "type": "bigint"}
            row["ref"] = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", target).lower()
        out.append(row)
    if not any(r["pk"] for r in out):
        out.insert(0, {"name": "id", "type": "bigint", "pk": True})
    return fields(out)


def _sqlalchemy_fields(node: ast.ClassDef) -> list[Any]:
    out: list[dict[str, Any]] = []
    for x in node.body:
        if isinstance(x, ast.AnnAssign) and isinstance(x.target, ast.Name):
            name, call, note = x.target.id, x.value, ast.unparse(x.annotation)
        elif isinstance(x, ast.Assign) and _names(x):
            name, call, note = _names(x)[0], x.value, ""
        else:
            continue
        if not isinstance(call, ast.Call) or ast.unparse(call.func).rsplit(".", 1)[-1] not in (
            "mapped_column",
            "Column",
        ):
            continue
        text = ast.unparse(call)
        inner = re.search(r"Mapped\[(?:Optional\[)?([\w.]+)", note)
        column = next(
            (sql_type(ast.unparse(a)) for a in call.args if not re.search("ForeignKey|^'", ast.unparse(a))), ""
        )
        ref = re.search(r"ForeignKey\(['\"]([\w.]+)['\"]", text)
        guessed = PYTHON_TYPES.get(inner[1].rsplit(".", 1)[-1], "string") if inner else "string"
        out.append(
            {
                "name": name,
                "type": column or guessed,
                "pk": _flag(call, "primary_key"),
                "nullable": _flag(call, "nullable") or "None" in note or "Optional" in note,
                "unique": _flag(call, "unique"),
                "ref": ref[1] if ref else None,
            }
        )
    return fields(out)


# --------------------------------------------------------------------------- JavaScript / TypeScript

JS_KINDS: tuple[tuple[str, str, str], ...] = (
    ("next", "webapp", "Next.js"), ("@angular/core", "webapp", "Angular"), ("nuxt", "webapp", "Nuxt"),
    ("svelte", "webapp", "Svelte"), ("vue", "webapp", "Vue"), ("react-native", "mobile", "React Native"),
    ("@nestjs/core", "service", "NestJS"), ("express", "service", "Express"), ("fastify", "service", "Fastify"),
    ("hono", "service", "Hono"), ("@azure/functions", "function", "Azure Functions"), ("astro", "webapp", "Astro"), ("@docusaurus/core", "webapp", "Docusaurus"),
    ("@11ty/eleventy", "webapp", "Eleventy"), ("electron", "desktop", "Electron"), ("react", "webapp", "React"),
)  # fmt: skip
IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\(\s*)['"]([^'"]+)['"]""")
# These are gone once it is compiled.
TYPE_IMPORT = re.compile(r"""\b(?:import|export)\s+type\b[^;'"]*\bfrom\s*['"][^'"]+['"]""")


def javascript(b: Builder) -> None:
    everything = b.tree.glob("*.ts", "*.tsx", "*.js", "*.jsx", "*.mjs", "*.vue", "*.svelte")
    source = [p for p in everything if not TESTS.search(p) and not p.endswith((".d.ts", ".min.js"))]
    manifests = {str(PurePosixPath(p).parent): p for p in b.tree.glob("package.json")}
    packages: dict[str, str] = {}
    wants: dict[str, set[str]] = {}
    for folder, manifest in manifests.items():
        try:
            data = json.loads(b.tree.read(manifest) or "{}")
        except ValueError:
            b.warn(f"{manifest}: not readable as JSON")
            continue
        if not isinstance(data, dict):
            continue
        listed = [data.get("dependencies"), data.get("devDependencies")]
        needs = {name for group in listed if isinstance(group, dict) for name in group}
        home = "" if folder == "." else f"{folder}/"
        own = [p for p in source if p.startswith(home) and _nearest(p, manifests) == folder]
        base = f"{home}src/" if any(p.startswith(f"{home}src/") for p in own) else home
        # Without a src/ folder, loose files next to the manifest are configuration, not the app.
        mine = [p for p in own if p.startswith(base) and (base != home or "/" in p.removeprefix(home))]
        scripts = data.get("scripts")
        if not mine or (
            not needs and isinstance(scripts, dict) and scripts and all("--prefix" in str(x) for x in scripts.values())
        ):
            # Without needs of its own, and with every command handed to a folder below, it is only a way in.
            continue
        engines = data.get("engines")
        hit = next((k for k in JS_KINDS if k[0] in needs), None)
        if isinstance(engines, dict) and "vscode" in engines:
            hit = ("vscode", "desktop", "VS Code extension")
        language = (
            "TypeScript" if "typescript" in needs or any(p.endswith((".ts", ".tsx")) for p in mine) else "JavaScript"
        )
        name = str(data.get("name") or PurePosixPath(folder).name or b.tree.name).rsplit("/", 1)[-1]
        owner = claim(
            b,
            folder,
            name,
            type=hit[1] if hit else _js_kind(data, name),
            technology=f"{language}, {hit[2]}" if hit else language,
            description=str(data.get("description") or ""),
            source=manifest,
        )
        _js_parts(b, owner, base, mine, language)
        _js_routes(b, owner, folder, mine)
        packages[str(data.get("name") or "")] = owner
        wants[owner] = needs
    for owner, needs in wants.items():
        for name in sorted(needs & set(packages)):
            b.relate(owner, packages[name], "depends", label="package", source=b.elements[owner].source)


def _js_routes(b: Builder, owner: str, folder: str, files: list[str]) -> None:
    """Endpoints that a file or a declaration names in full: Next.js route handlers and Azure Functions."""
    try:
        host = json.loads(b.tree.read(str(PurePosixPath(folder) / "host.json")) or "{}")
        prefix = str(host["extensions"]["http"]["routePrefix"]).strip("/")
    except (ValueError, KeyError, TypeError):
        prefix = "api"
    for path in files:
        text = b.tree.read(path)
        if at := re.search(r"(?:^|/)app/(.*?)/?route\.[jt]s$", path):
            steps = [re.sub(r"^\[+(?:\.{3})?(\w+)\]+$", r"{\1}", x) for x in at[1].split("/")]
            route = "/".join(x for x in steps if x and not re.match(r"[(@]", x))
            for m in re.findall(r"^export\s+(?:async\s+)?(?:function|const)\s+([A-Z]+)\b", text, re.M):
                if m in HTTP.values():
                    b.operation(element=owner, method=m, path=f"/{route}", source=path)
        for hit in re.finditer(r"\bapp\.http\(\s*['\"]([^'\"]+)['\"]\s*,\s*\{", text):
            says = text[hit.end() : hit.end() + 600].split("app.http(")[0]
            route = found[1] if (found := re.search(r"\broute:\s*['\"]([^'\"]+)", says)) else hit[1]
            listed = re.search(r"\bmethods:\s*\[([^\]]*)\]", says)
            name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", hit[1]).lower().capitalize()
            for m in re.findall(r"\w+", listed[1]) if listed else ["GET", "POST"]:
                if m.upper() in HTTP.values():
                    at_line = f"{path}:{text.count(chr(10), 0, hit.start()) + 1}"
                    full = "/".join(x for x in (prefix, route) if x)
                    b.operation(element=owner, method=m.upper(), path=f"/{full}", summary=name, source=at_line)


def _js_kind(data: dict[str, Any], name: str) -> str:
    if data.get("bin"):
        return "cli"
    guess = from_name(name)
    return "library" if guess == "service" and (data.get("main") or data.get("exports")) else guess


def _nearest(path: str, manifests: dict[str, str]) -> str:
    return next((str(p) for p in PurePosixPath(path).parents if str(p) in manifests), ".")


def _js_parts(b: Builder, owner: str, base: str, files: list[str], language: str) -> None:
    def part(path: str) -> str:
        head, _, rest = path.removeprefix(base).partition("/")
        return head if rest else re.sub(r"\.\w+$", "", head)

    groups: dict[str, list[str]] = defaultdict(list)
    for p in files:
        groups[part(p)].append(p)
    if len(groups) < 2:
        return
    ids = {
        g: b.element(
            f"{owner}-{g}",
            kind="component",
            type="module",
            name=g,
            technology=language,
            parent=owner,
            source=paths[0] if len(paths) == 1 else base + g,
        )
        for g, paths in groups.items()
    }
    for g, paths in groups.items():
        for p in paths:
            for target in IMPORT.findall(TYPE_IMPORT.sub("", b.tree.read(p))):
                if target.startswith("@/"):
                    resolved = base + target[2:]
                elif target.startswith("."):
                    resolved = _normal(str(PurePosixPath(p).parent / target))
                else:
                    continue
                other = part(resolved) if resolved.startswith(base) else ""
                if other in ids and other != g:
                    b.relate(ids[g], ids[other], "depends", source=p)


def _normal(path: str) -> str:
    out: list[str] = []
    for x in path.split("/"):
        if x == "..":
            if out:
                out.pop()
        elif x not in (".", ""):
            out.append(x)
    return "/".join(out)


# --------------------------------------------------------------------------- SQL


def sql(b: Builder) -> None:
    for path in b.sources("*.sql"):
        text = b.tree.read(path)
        if "create table" in text.lower():
            with b.reading(path):
                _tables(b, text, path, "postgres")


CREATES = re.compile(r"(\s|--[^\n]*\n)*(PRAGMA\b[^;]*;\s*)*CREATE\s+TABLE\s+[\w\"`]", re.I)


def _tables(b: Builder, text: str, source: str, dialect: str) -> None:
    try:
        statements = sqlglot.parse(text, read=dialect, error_level=sqlglot.ErrorLevel.RAISE)
    except sqlglot.errors.SqlglotError:
        b.warn(f"{source}: not readable as SQL")
        return
    store = b.store_for(source)
    if store and dialect == "sqlite" and "sqlite" not in b.elements[store].technology.lower():
        store = None
    for s in statements:
        if isinstance(s, exp.Create) and s.kind == "TABLE" and isinstance(s.this, exp.Schema):
            b.entity(s.this.this.name, store=store, fields=_columns(s.this), source=source)


def _columns(schema: exp.Schema) -> list[Any]:
    rows: dict[str, dict[str, Any]] = {}
    for c in schema.expressions:
        if not isinstance(c, exp.ColumnDef):
            continue
        rules = [x.kind for x in c.args.get("constraints") or []]
        pk = any(isinstance(x, exp.PrimaryKeyColumnConstraint) for x in rules)
        required = any(isinstance(x, exp.NotNullColumnConstraint) and not x.args.get("allow_null") for x in rules)
        row = {
            "name": c.name,
            "type": sql_type(c.args["kind"].sql() if c.args.get("kind") else ""),
            "pk": pk,
            "nullable": not (pk or required),
            "unique": any(isinstance(x, exp.UniqueColumnConstraint) for x in rules),
        }
        for x in rules:
            if isinstance(x, exp.Reference):
                row["ref"] = _reference(x)
        rows[c.name] = row
    for c in schema.expressions:
        parts = c.expressions if isinstance(c, exp.Constraint) else [c]
        for x in parts:
            if isinstance(x, exp.PrimaryKey):
                for column in x.expressions:
                    if column.name in rows:
                        rows[column.name] |= {"pk": True, "nullable": False}
            elif isinstance(x, exp.ForeignKey) and x.args.get("reference"):
                for column in x.expressions:
                    if column.name in rows:
                        rows[column.name]["ref"] = _reference(x.args["reference"])
    return fields(rows.values())


def _reference(ref: exp.Expression) -> str:
    target = ref.this
    if isinstance(target, exp.Schema):
        return f"{target.this.name}.{target.expressions[0].name if target.expressions else ''}"
    return f"{target.name}."


# --------------------------------------------------------------------------- OpenAPI

JSON_TYPES = {"integer": "integer", "number": "float", "boolean": "boolean", "object": "json", "array": "json"}
FORMATS = {
    "date-time": "datetime",
    "date": "date",
    "uuid": "uuid",
    "int64": "bigint",
    "binary": "bytes",
    "decimal": "decimal",
}


API_FILE = re.compile(r"(openapi|swagger)[^/]*$")


def openapi(b: Builder) -> None:
    for path in b.sources("*openapi*.json", "*openapi*.y*ml", "*swagger*.json", "*swagger*.y*ml"):
        if path.endswith(".json"):
            try:
                document = json.loads(b.tree.read(path, 8_000_000) or "{}")
            except ValueError:
                b.warn(f"{path}: not readable as JSON")
                continue
        else:
            document = next(iter(yaml_documents(b, path)), {})
        if isinstance(document, dict) and "paths" in document:
            with b.reading(path):
                _openapi_file(b, path, document)


def _openapi_file(b: Builder, path: str, d: dict[str, Any]) -> None:
    title = str((d.get("info") or {}).get("title") or "API")
    # The program that already answers these requests is the one described, wherever the file is.
    said = {
        operation_key(HTTP[m], str(r)) for r, item in (d.get("paths") or {}).items() for m in item or {} if m in HTTP
    }
    answers = Counter(o.element for o in b.operations.values() if operation_key(o.method, o.path) in said)
    owner = answers.most_common(1)[0][0] if answers else b.owner_of(path)
    owner = owner or b.element(title, kind="container", type="service", name=title, source=path)
    schemas = (d.get("components") or {}).get("schemas") or d.get("definitions") or {}
    if any(not e.source or not API_FILE.search(e.source) for e in b.entities.values()):
        # The code says what is stored. The shapes an API answers with are views of that.
        schemas = {}
    for name, s in schemas.items():
        if isinstance(s, dict) and s.get("properties"):
            required = set(s.get("required") or [])
            b.entity(name, name=name, source=path, description=str(s.get("description") or "").split("\n")[0], fields=fields(
                {
                    "name": k,
                    "type": _json_type(v),
                    "pk": k == "id",
                    "nullable": k not in required,
                    "ref": None,
                }
                for k, v in s["properties"].items()
                if isinstance(v, dict)
            ))  # fmt: skip
    for route, item in (d.get("paths") or {}).items():
        for method, o in (item or {}).items():
            if method not in HTTP or not isinstance(o, dict):
                continue
            body = json.dumps(o.get("requestBody") or {})
            ok = next((v for k, v in (o.get("responses") or {}).items() if str(k).startswith("2")), {})
            b.operation(
                element=owner,
                method=HTTP[method],
                path=f"/{str(route).lstrip('/')}",
                summary=str(o.get("summary") or o.get("operationId") or ""),
                request=_schema(b, body),
                response=_schema(b, json.dumps(ok)),
                many='"type": "array"' in json.dumps(ok),
                source=path,
            )


def _json_type(s: dict[str, Any]) -> str:
    options = [x for x in s.get("anyOf") or s.get("oneOf") or [] if isinstance(x, dict) and x.get("type") != "null"]
    s = options[0] if options else s
    kind = s.get("type")
    if isinstance(kind, list):
        kind = next((k for k in kind if k != "null"), "string")
    if "$ref" in s:
        return "json"
    return FORMATS.get(str(s.get("format")), JSON_TYPES.get(str(kind), "string"))


def _schema(b: Builder, text: str) -> str | None:
    name = re.search(r'"#/(?:components/schemas|definitions)/([^"]+)"', text)
    return slug(name[1]) if name and slug(name[1]) in b.entities else None
