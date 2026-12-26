"""Extractors for source code: Python, JavaScript/TypeScript, SQL and OpenAPI."""

from __future__ import annotations

import ast
import json
import logging
import re
from collections import defaultdict
from pathlib import PurePosixPath
from typing import Any

import sqlglot
from sqlglot import exp

from ..model import slug
from .common import ASIDE, Builder, fields, from_name, sql_type
from .infra import yaml_documents

TESTS = re.compile(ASIDE.pattern + r"|\.(test|spec|stories)\.|(^|/)(test_|conftest)")
# It logs every statement it does not model. Only CREATE TABLE matters here, and a file that fails is a warning.
logging.getLogger("sqlglot").setLevel(logging.ERROR)


def claim(b: Builder, folder: str, name: str, **extra: Any) -> str:
    """The container that owns a folder: the one Compose builds from it, or a new one."""
    owner = b.folders.get(folder)
    if owner is None:
        owner = b.element(name, kind="container", **extra)
        b.folders[folder] = owner
    else:
        b.element(owner, **{k: v for k, v in extra.items() if k not in ("type", "name", "source")})
    return owner


# --------------------------------------------------------------------------- Python

FRAMEWORKS = ("fastapi", "django", "flask", "litestar", "starlette", "aiohttp", "typer", "click")
HTTP = {"get": "GET", "post": "POST", "put": "PUT", "patch": "PATCH", "delete": "DELETE"}


def python(b: Builder) -> None:
    files = [p for p in b.tree.glob("*.py") if not TESTS.search(p)]
    packages = _packages(files)
    for root, name in packages.items():
        project = _project_folder(b, root)
        text = b.tree.read(str(PurePosixPath(project) / "pyproject.toml")) + b.tree.read(
            str(PurePosixPath(project) / "requirements.txt")
        )
        framework = next((f for f in FRAMEWORKS if re.search(rf"\b{f}\b", text, re.I)), "")
        if b.tree.read(str(PurePosixPath(project) / "manage.py")):
            framework = "django"
        label = {"fastapi": "FastAPI"}.get(framework, framework.title())
        owner = claim(
            b,
            project,
            name,
            type="cli" if framework in ("typer", "click") else "service",
            technology=f"Python, {label}" if label else "Python",
            source=root,
        )
        _python_package(b, root, name, owner, [f for f in files if f.startswith(f"{root}/")])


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


def _python_package(b: Builder, root: str, package: str, owner: str, files: list[str]) -> None:
    part_of: dict[str, str] = {}
    trees: dict[str, ast.Module] = {}
    for path in files:
        part = path[len(root) + 1 :].split("/")[0].removesuffix(".py")
        if part in ("__init__", "__main__", "migrations"):
            continue
        try:
            trees[path] = ast.parse(b.tree.read(path))
        except (SyntaxError, ValueError, RecursionError):
            b.warn(f"{path}: not readable as Python")
            continue
        if part not in part_of:
            init = f"{root}/{part}/__init__.py"
            whole = path.endswith(f"{root}/{part}.py")
            doc = _summary(trees[path]) if whole else _summary(_parse(b.tree.read(init)))
            part_of[part] = b.element(
                f"{owner}-{part}",
                kind="component",
                type="module",
                name=part,
                technology="Python",
                parent=owner,
                description=doc,
                source=path if whole else f"{root}/{part}",
            )
    for path, tree in trees.items():
        here = part_of.get(path[len(root) + 1 :].split("/")[0].removesuffix(".py"))
        if here is None:
            continue
        module = [package, *path[len(root) + 1 :].removesuffix(".py").split("/")]
        for target in _imports(tree, module):
            if target[0] == package and len(target) > 1 and target[1] in part_of:
                b.relate(here, part_of[target[1]], "depends", source=path)
        with b.reading(path):
            _routes(b, tree, owner, path)
            _orm(b, tree, path)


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
    for node in ast.walk(tree):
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
        for n in ast.walk(tree)
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
        for k in n.value.keywords
        if k.arg == "prefix" and isinstance(k.value, ast.Constant)
        for t in n.targets
        if isinstance(t, ast.Name)
    }
    for node in ast.walk(tree):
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


def _orm(b: Builder, tree: ast.Module, path: str) -> None:
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        bases = {ast.unparse(x) for x in node.bases}
        if bases & {"models.Model", "Model"} and "django" in ast.dump(tree)[:20000]:
            found = _django_fields(node)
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


def _django_fields(node: ast.ClassDef) -> list[Any]:
    out: list[dict[str, Any]] = []
    for x in node.body:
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
    ("hono", "service", "Hono"), ("react", "webapp", "React"),
)  # fmt: skip
IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\(\s*)['"]([^'"]+)['"]""")


def javascript(b: Builder) -> None:
    everything = b.tree.glob("*.ts", "*.tsx", "*.js", "*.jsx", "*.mjs", "*.vue", "*.svelte")
    source = [p for p in everything if not TESTS.search(p) and not p.endswith((".d.ts", ".min.js"))]
    manifests = {str(PurePosixPath(p).parent): p for p in b.tree.glob("package.json")}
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
        if not mine:
            continue
        hit = next((k for k in JS_KINDS if k[0] in needs), None)
        language = (
            "TypeScript" if "typescript" in needs or any(p.endswith((".ts", ".tsx")) for p in mine) else "JavaScript"
        )
        name = str(data.get("name") or PurePosixPath(folder).name or b.tree.name).rsplit("/", 1)[-1]
        owner = claim(
            b,
            folder,
            name,
            type=hit[1] if hit else from_name(name),
            technology=f"{language}, {hit[2]}" if hit else language,
            description=str(data.get("description") or ""),
            source=manifest,
        )
        _js_parts(b, owner, base, mine, language)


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
            for target in IMPORT.findall(b.tree.read(p)):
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
        if "create table" not in text.lower():
            continue
        try:
            statements = sqlglot.parse(text, read="postgres", error_level=sqlglot.ErrorLevel.RAISE)
        except sqlglot.errors.SqlglotError:
            b.warn(f"{path}: not readable as SQL")
            continue
        with b.reading(path):
            for s in statements:
                if isinstance(s, exp.Create) and s.kind == "TABLE" and isinstance(s.this, exp.Schema):
                    b.entity(s.this.this.name, store=b.store_for(path), fields=_columns(s.this), source=path)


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


def openapi(b: Builder) -> None:
    for path in b.sources("*openapi*.json", "*openapi*.y*ml", "*swagger*.json", "*swagger*.y*ml"):
        if path.endswith(".json"):
            try:
                document = json.loads(b.tree.read(path) or "{}")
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
    owner = b.owner_of(path) or b.element(title, kind="container", type="service", name=title, source=path)
    schemas = (d.get("components") or {}).get("schemas") or d.get("definitions") or {}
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
