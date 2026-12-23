"""Source code from the model: SQL, OpenAPI, a FastAPI service and a TypeScript client."""

from __future__ import annotations

import json
import re
from typing import Any

import sqlglot

from ..model import Entity, EntityField, Index, Model, Operation, slug

SQL = {
    "string": "VARCHAR(255)", "text": "TEXT", "integer": "INTEGER", "bigint": "BIGINT", "float": "DOUBLE PRECISION",
    "decimal": "NUMERIC(18, 4)", "boolean": "BOOLEAN", "date": "DATE", "datetime": "TIMESTAMPTZ", "uuid": "UUID",
    "json": "JSONB", "bytes": "BYTEA",
}  # fmt: skip
PY = {
    "string": "str", "text": "str", "integer": "int", "bigint": "int", "float": "float", "decimal": "Decimal",
    "boolean": "bool", "date": "date", "datetime": "datetime", "uuid": "UUID", "json": "Any", "bytes": "bytes",
}  # fmt: skip
TS = {"integer": "number", "bigint": "number", "float": "number", "boolean": "boolean", "json": "unknown"}
JSON: dict[str, dict[str, str]] = {
    "integer": {"type": "integer"}, "bigint": {"type": "integer", "format": "int64"}, "float": {"type": "number"},
    "decimal": {"type": "string", "format": "decimal"}, "boolean": {"type": "boolean"},
    "date": {"type": "string", "format": "date"}, "datetime": {"type": "string", "format": "date-time"},
    "uuid": {"type": "string", "format": "uuid"}, "json": {}, "bytes": {"type": "string", "format": "byte"},
}  # fmt: skip


def class_name(text: str) -> str:
    out = "".join(w[:1].upper() + w[1:] for w in re.split(r"[^A-Za-z0-9]+", text) if w)
    return out if out and not out[0].isdigit() else f"E{out}"


def ident(text: str) -> str:
    import keyword

    out = re.sub(r"\W+", "_", text).strip("_") or "value"
    return f"{out}_" if keyword.iskeyword(out) or out[0].isdigit() else out


# --------------------------------------------------------------------------- SQL


def sql(entities: list[Entity], dialect: str) -> str:
    """Tables in dependency order. A foreign key that would close a cycle is added afterwards."""
    ids = {e.id: e for e in entities}
    done: list[Entity] = []
    placed: set[str] = set()
    waiting = sorted(entities, key=lambda e: e.id)
    while waiting:
        ready = [e for e in waiting if _needs(e) & set(ids) <= placed | {e.id}] or waiting[:1]
        for e in ready:
            done.append(e)
            placed.add(e.id)
            waiting.remove(e)
    created: set[str] = set()
    statements, later = [], []
    for e in done:
        created.add(e.id)
        rows, keys = [], [f for f in e.fields if f.pk]
        for f in e.fields:
            parts = [f'"{f.name}"', SQL[f.type]]
            if f.pk and len(keys) == 1:
                parts.append("PRIMARY KEY")
            elif not f.nullable:
                parts.append("NOT NULL")
            if f.unique and not f.pk:
                parts.append("UNIQUE")
            rows.append(" ".join(parts))
        if len(keys) > 1:
            rows.append(f"PRIMARY KEY ({', '.join(_quoted(k.name) for k in keys)})")
        for f in e.fields:
            target, _, field = (f.ref or "").partition(".")
            if target not in ids:
                continue
            rule = f'FOREIGN KEY ("{f.name}") REFERENCES "{_table(ids[target])}" ("{field}")'
            if target in created:
                rows.append(rule)
            else:
                later.append(f'ALTER TABLE "{_table(e)}" ADD {rule}')
        statements.append(f'CREATE TABLE "{_table(e)}" (\n  ' + ",\n  ".join(rows) + "\n)")
    out = [
        sqlglot.transpile(s, read="postgres", write=dialect, pretty=True)[0] if dialect != "postgres" else s
        for s in [*statements, *later]
    ]
    return ";\n\n".join(out) + ";\n"


def _quoted(name: str) -> str:
    return f'"{name}"'


def _table(e: Entity) -> str:
    return e.id.replace("-", "_")


def _needs(e: Entity) -> set[str]:
    return {f.ref.split(".")[0] for f in e.fields if f.ref}


# --------------------------------------------------------------------------- OpenAPI


def openapi(model: Model, element_id: str) -> dict[str, Any]:
    index = Index(model)
    e = index.by_id[element_id]
    operations = [o for o in model.operations if o.element == element_id]
    used = {x for o in operations for x in (o.request, o.response) if x}
    paths: dict[str, dict[str, Any]] = {}
    for o in operations:
        ok: dict[str, Any] = {"description": "OK"}
        if o.response:
            ref = {"$ref": f"#/components/schemas/{class_name(index.entities[o.response].name)}"}
            schema = {"type": "array", "items": ref} if o.many else ref
            ok["content"] = {"application/json": {"schema": schema}}
        code = "201" if o.method == "POST" else "204" if o.method == "DELETE" and not o.response else "200"
        item: dict[str, Any] = {"operationId": operation_name(o), "responses": {code: ok}}
        if o.summary:
            item["summary"] = o.summary
        if params := path_params(o.path):
            item["parameters"] = [
                {"name": p, "in": "path", "required": True, "schema": {"type": "string"}} for p in params
            ]
        if o.request:
            ref = {"$ref": f"#/components/schemas/{class_name(index.entities[o.request].name)}"}
            item["requestBody"] = {"required": True, "content": {"application/json": {"schema": ref}}}
        paths.setdefault(openapi_path(o.path), {})[o.method.lower()] = item
    return {
        "openapi": "3.1.0",
        "info": {"title": e.name, "version": "0.1.0", **({"description": e.description} if e.description else {})},
        "paths": paths,
        "components": {
            "schemas": {class_name(index.entities[i].name): _schema(index.entities[i]) for i in sorted(used)}
        },
    }


def openapi_path(path: str) -> str:
    """`/users/:id`, `/users/<int:id>` and `/users/{id:path}` all mean `/users/{id}`."""
    path = re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", path)
    path = re.sub(r"\{(\w+):\w+\}", r"{\1}", path)
    return re.sub(r":(\w+)", r"{\1}", path)


def path_params(path: str) -> list[str]:
    return re.findall(r"\{(\w+)\}", openapi_path(path))


def operation_name(o: Operation) -> str:
    words = [w for w in re.split(r"[^A-Za-z0-9]+", openapi_path(o.path)) if w]
    return ident("_".join([o.method.lower(), *words]).lower())


def _schema(e: Entity) -> dict[str, Any]:
    properties = {}
    for f in e.fields:
        base = dict(JSON.get(f.type, {"type": "string"}))
        if f.nullable and "type" in base:
            base["type"] = [base["type"], "null"]  # type is a list only when null is allowed
        if f.description:
            base["description"] = f.description
        properties[f.name] = base
    out: dict[str, Any] = {"type": "object", "properties": properties}
    if required := [f.name for f in e.fields if not f.nullable]:
        out["required"] = required
    return {**out, **({"description": e.description} if e.description else {})}


# --------------------------------------------------------------------------- FastAPI


def fastapi(model: Model, element_id: str) -> dict[str, str]:
    """A service that starts, answers its health checks and serves conventional CRUD from memory.

    An operation whose meaning cannot be read off the model answers 501, so nothing pretends to work.
    """
    index = Index(model)
    e = index.by_id[element_id]
    package = ident(slug(e.id).replace("-", "_"))
    operations = [o for o in model.operations if o.element == element_id]
    entities = _reachable(index, operations)
    port = e.port or 8000
    return {
        f"{e.id}/pyproject.toml": _PYPROJECT.format(name=e.id, package=package),
        f"{e.id}/Dockerfile": _DOCKERFILE.format(package=package, port=port),
        f"{e.id}/src/{package}/__init__.py": f'"""{_doc(e.description or e.name)}"""\n',
        f"{e.id}/src/{package}/models.py": _py_models(entities),
        f"{e.id}/src/{package}/main.py": _py_main(e.name, e.description, operations, index),
        f"{e.id}/tests/test_{package}.py": _py_tests(package, operations, index),
    }


def _reachable(index: Index, operations: list[Operation]) -> list[Entity]:
    ids = {x for o in operations for x in (o.request, o.response) if x}
    return [index.entities[i] for i in sorted(ids)]


def _doc(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"""', "'''").strip()


def _py_models(entities: list[Entity]) -> str:
    used = {f.type for e in entities for f in e.fields}
    dates = sorted({"date", "datetime"} & used)
    lines = ['"""The shapes this service exchanges, generated from the architecture model."""', ""]
    if dates:
        lines.append(f"from datetime import {', '.join(dates)}")
    if "decimal" in used:
        lines.append("from decimal import Decimal")
    if "json" in used:
        lines.append("from typing import Any")
    if "uuid" in used:
        lines.append("from uuid import UUID")
    lines += [
        "",
        "from pydantic import BaseModel" + (", Field" if any(_alias(f) for e in entities for f in e.fields) else ""),
    ]
    for e in entities:
        lines += ["", "", f"class {class_name(e.name)}(BaseModel):"]
        if e.description:
            lines += [f'    """{_doc(e.description)}"""', ""]
        for f in e.fields:
            kind = PY[f.type] + (" | None" if f.nullable and f.type != "json" else "")
            default = ""
            if _alias(f):
                default = f' = Field({"None, " if f.nullable else ""}alias="{f.name}")'
            elif f.nullable:
                default = " = None"
            lines.append(f"    {ident(f.name)}: {kind}{default}")
        if not e.fields:
            lines.append("    pass")
    return "\n".join(lines) + "\n"


def _alias(f: EntityField) -> bool:
    return ident(f.name) != f.name


def _py_main(name: str, description: str, operations: list[Operation], index: Index) -> str:
    models = sorted({class_name(index.entities[x].name) for o in operations for x in (o.request, o.response) if x})
    bodies = [_py_route(o, index) for o in sorted(operations, key=lambda o: ("{" in openapi_path(o.path), o.path))]
    raises = any("HTTPException" in b for b in bodies)
    stores = sorted({m[1] for b in bodies for m in re.finditer(r"\b(_[a-z0-9_]+_rows)\b", b)})
    lines = [f'"""{_doc(description or name)}"""', ""]
    lines += [f"from fastapi import FastAPI{', HTTPException' if raises else ''}", ""]
    if models:
        lines += [f"from .models import {', '.join(models)}", ""]
    lines.append(f"app = FastAPI(title={json.dumps(name, ensure_ascii=False)})")
    if stores:
        lines += ["", "# Rows live in memory until this service gets its real datastore."]
        lines += [f"{s}: dict[str, {_model_of(s, operations, index)}] = {{}}" for s in stores]
    lines += ["", "", '@app.get("/healthz")', "def healthz() -> dict[str, str]:", '    return {"status": "ok"}']
    for b in bodies:
        lines += ["", "", b]
    return "\n".join(lines) + "\n"


def _rows(entity_id: str) -> str:
    return f"_{ident(entity_id.replace('-', '_')).lower()}_rows"


def _model_of(rows: str, operations: list[Operation], index: Index) -> str:
    return next(
        class_name(index.entities[x].name)
        for o in operations
        for x in (o.request, o.response)
        if x and _rows(x) == rows
    )


def _py_route(o: Operation, index: Index) -> str:
    params = path_params(o.path)
    entity = index.entities.get(o.response or o.request or "")
    keys = [f for f in entity.fields if f.pk] if entity else []
    one = entity is not None and len(params) == 1 and len(keys) == 1
    key = ident(keys[0].name) if len(keys) == 1 else ""
    returns = class_name(index.entities[o.response].name) if o.response else ""
    if o.many and returns:
        returns = f"list[{returns}]"
    args = [f"{ident(p)}: str" for p in params]
    if o.request:
        args.append(f"body: {class_name(index.entities[o.request].name)}")
    rows = _rows(entity.id) if entity else ""
    p = ident(params[0]) if params else ""
    missing = [f"    if {p} not in {rows}:", '        raise HTTPException(404, "not found")']
    same = o.request is not None and o.request == (o.response or o.request)
    status, body = "", []
    if o.method == "GET" and o.many and entity and not params:
        body = [f"    return list({rows}.values())"]
    elif o.method == "GET" and one and o.response and not o.many:
        body = [*missing, f"    return {rows}[{p}]"]
    elif o.method == "POST" and same and key and not params:
        status, body = "201", [f"    {rows}[str(body.{key})] = body", "    return body"]
        returns = returns or class_name(index.entities[o.request or ""].name)
    elif o.method == "PUT" and same and one:
        body = [*missing, f"    {rows}[{p}] = body", "    return body"]
        returns = returns or class_name(index.entities[o.request or ""].name)
    if not body:
        body = [f'    raise HTTPException(501, "{o.method} {o.path} is designed but not built")']
    decorator = f'@app.{o.method.lower()}("{openapi_path(o.path)}"{f", status_code={status}" if status else ""})'
    doc = [f'    """{_doc(o.summary)}"""'] if o.summary else []
    signature = f"def {operation_name(o)}({', '.join(args)}) -> {returns or 'None'}:"
    return "\n".join([decorator, signature, *doc, *body])


def _py_tests(package: str, operations: list[Operation], index: Index) -> str:
    lists = [o for o in operations if o.method == "GET" and o.many and o.response and not path_params(o.path)]
    out = [
        "from fastapi.testclient import TestClient",
        "",
        f"from {package}.main import app",
        "",
        "client = TestClient(app)",
        "",
        "",
        "def test_it_is_alive():",
        '    assert client.get("/healthz").json() == {"status": "ok"}',
    ]
    for o in lists:
        out += [
            "",
            "",
            f"def test_{operation_name(o)}_starts_empty():",
            f'    assert client.get("{o.path}").json() == []',
        ]
    return "\n".join(out) + "\n"


_PYPROJECT = """[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "{name}"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["fastapi", "uvicorn"]

[project.optional-dependencies]
dev = ["pytest", "httpx"]

[tool.hatch.build.targets.wheel]
packages = ["src/{package}"]

[tool.pytest.ini_options]
pythonpath = ["src"]
"""
_DOCKERFILE = """FROM python:3.14-slim AS build
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN python -m venv /venv && /venv/bin/pip install --no-cache-dir .

FROM python:3.14-slim
RUN useradd --system --uid 10001 app
COPY --from=build /venv /venv
USER app
EXPOSE {port}
HEALTHCHECK CMD ["/venv/bin/python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:{port}/healthz')"]
CMD ["/venv/bin/uvicorn", "{package}.main:app", "--host", "0.0.0.0", "--port", "{port}"]
"""


# --------------------------------------------------------------------------- TypeScript


def typescript(model: Model, element_id: str) -> str:
    index = Index(model)
    operations = [o for o in model.operations if o.element == element_id]
    out = [f"// Generated from the architecture model of {model.name}. Change the model, not this file.", ""]
    for e in _reachable(index, operations):
        if e.description:
            out.append(f"/** {e.description.replace('*/', '* /')} */")
        out.append(f"export interface {class_name(e.name)} {{")
        for f in e.fields:
            key = f.name if re.fullmatch(r"[A-Za-z_$][\w$]*", f.name) else json.dumps(f.name)
            kind = TS.get(f.type, "string") + (" | null" if f.nullable and f.type != "json" else "")
            out.append(f"  {key}{'?' if f.nullable else ''}: {kind};")
        out += ["}", ""]
    out.append(_TS_CLIENT)
    out.append(f"export function {_camel(element_id)}Client(options: ClientOptions) {{")
    out.append("  const send = sender(options);")
    out.append("  return {")
    for o in operations:
        args = [f"{_camel(p)}: string" for p in path_params(o.path)]
        if o.request:
            args.append(f"body: {class_name(index.entities[o.request].name)}")
        returns = class_name(index.entities[o.response].name) + ("[]" if o.many else "") if o.response else "void"
        path = re.sub(r"\{(\w+)\}", lambda m: f"${{encodeURIComponent({_camel(m[1])})}}", openapi_path(o.path))
        if o.summary:
            out.append(f"    /** {o.summary.replace('*/', '* /')} */")
        body = ", body" if o.request else ""
        out.append(f"    {_camel(operation_name(o))}: ({', '.join(args)}) =>")
        out.append(f'      send<{returns}>("{o.method}", `{path}`{body}),')
    out += ["  };", "}"]
    return "\n".join(out) + "\n"


def _camel(text: str) -> str:
    head, *rest = [w for w in re.split(r"[^A-Za-z0-9]+", text) if w] or ["value"]
    out = head[:1].lower() + head[1:] + "".join(w[:1].upper() + w[1:] for w in rest)
    return f"_{out}" if out[0].isdigit() or out in ("delete", "new", "default", "class", "function") else out


_TS_CLIENT = """export interface ClientOptions {
  baseUrl: string;
  headers?: Record<string, string>;
  timeoutMs?: number;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly body: string,
  ) {
    super(`HTTP ${status}`);
  }
}

function sender({ baseUrl, headers, timeoutMs = 30_000 }: ClientOptions) {
  return async function send<T>(method: string, path: string, body?: unknown): Promise<T> {
    const response = await fetch(baseUrl.replace(/\\/$/, "") + path, {
      method,
      headers: { "Content-Type": "application/json", ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
    const text = await response.text();
    if (!response.ok) throw new ApiError(response.status, text);
    return (text ? JSON.parse(text) : undefined) as T;
  };
}
"""
