"""The HTTP API and the studio's static files.

Work on a model is stateless: the caller sends the document and gets the answer, so unsaved
edits are checked, drawn and generated exactly like saved ones. Only `/models` touches disk.
"""

from __future__ import annotations

import io
import logging
import re
import uuid
import zipfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, checks, library, mcp_server
from .brief import Brief
from .changes import Changes, changes
from .config import NoFolder, Settings, settings
from .drift import Difference, Drift, adopt, drift
from .edit import Edit, EditError, apply
from .extract import EXTRACTORS, Extraction, Extractor, SourceTree, extract
from .generate import GENERATORS, CannotGenerate, File, Generator, generate
from .landscape import Design, populate
from .model import Model, ModelError, View, json_schema
from .publish import Answer, Subject, brief_of, look_up, subject_of
from .repository import read_repository
from .store import Conflict, NotFound, Workspace, dumps, loads, parse, revision
from .views import Picture, default_views, picture

log = logging.getLogger("archstudio")


class Fault(Exception):
    """An error the caller can act on."""

    def __init__(self, status: int, code: str, message: str, details: list[dict[str, str]] | None = None):
        self.status, self.code, self.message, self.details = status, code, message, details or []


# --------------------------------------------------------------------------- shapes


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, str] = Field(default_factory=dict)


class Version(BaseModel):
    name: str
    version: str
    commit: str
    built_at: str
    read_only: bool
    source_roots: list[str] = Field(description="Folders this server may read code from.")


class Summary(BaseModel):
    id: str
    name: str
    description: str = ""
    elements: int = 0
    relations: int = 0
    entities: int = 0
    operations: int = 0
    flows: int = 0
    qualities: int = 0
    constraints: int = 0
    decisions: int = 0
    proposed: int = Field(0, description="Decisions that wait for an answer.")
    findings: dict[str, int] = Field(default_factory=dict)
    error: str | None = Field(None, description="Why the file cannot be read as a model.")


class Summaries(BaseModel):
    items: list[Summary]
    next_cursor: str | None = None


class Stored(BaseModel):
    id: str
    revision: str
    model: Model


class StoredText(BaseModel):
    id: str
    revision: str
    text: str


class Create(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,79}$")
    model: Model


class Text(BaseModel):
    text: str


class Draw(BaseModel):
    model: Model
    view: View


class Checked(BaseModel):
    findings: list[checks.Finding]
    threats: list[checks.Threat]


class Change(BaseModel):
    model: Model
    edits: list[Edit]


class Adopt(BaseModel):
    model: Model
    found: Model = Field(description="What the code says, as the comparison returned it.")
    differences: list[Difference]


class Revision(BaseModel):
    id: str
    revision: str


class Files(BaseModel):
    files: list[File]


class Source(BaseModel):
    """Code to read: files sent with the request, or a folder under one of the server's source roots."""

    name: str = Field("", max_length=120)
    files: dict[str, str] = Field(default_factory=dict)
    path: str | None = None
    only: list[str] | None = Field(None, description="Extractor ids. All that apply when omitted.")


class Compare(Source):
    model: Model


class Generate(BaseModel):
    model: Model
    generator: str
    options: dict[str, str] = Field(default_factory=dict)
    code: Source | None = Field(None, description="The repository, for a generator that reads its documents too.")


class About(BaseModel):
    """A repository: its design, its code, or both. Without a design, it is read from the code."""

    id: str = Field("", description="A saved model. Its landscape, if it has one, says what is around it.")
    model: Model | None = Field(None, description="A model that is not saved, or has unsaved changes.")
    code: Source | None = None


class Question(About):
    query: str = Field(min_length=1, max_length=400, description="Words, or the id of one thing.")


class Answers(BaseModel):
    items: list[Answer]


class Versions(BaseModel):
    before: Model
    after: Model


class Populate(BaseModel):
    """Compare the designs inside a landscape with their code, make the missing ones, or take the code's side."""

    path: str = Field(description="The folder with the registry and the systems' code, under a source root.")
    systems: list[str] = Field(default_factory=list, description="Only these. All of them when empty.")
    take: bool = Field(False, description="Write the code's side of every difference into the designs.")
    dry_run: bool = Field(False, description="Say what would happen, and save nothing.")


class Designs(BaseModel):
    items: list[Design]


class Folders(BaseModel):
    items: list[str]


class Rules(BaseModel):
    items: list[checks.Rule]


class Generators(BaseModel):
    items: list[Generator]


class Extractors(BaseModel):
    items: list[Extractor]


class Entries(BaseModel):
    items: list[library.Entry]


# --------------------------------------------------------------------------- the app


def create_app(config: Settings | None = None) -> FastAPI:
    config = config or settings()
    space = Workspace(config.models_dir)
    shelf = library.pages(config.library_dir)
    agents = mcp_server.build(lambda: config)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with agents.session_manager.run():
            yield

    app = FastAPI(
        lifespan=lifespan,
        title="arch studio",
        version=__version__,
        description="Architecture as code: one model, extracted from code, checked, drawn and generated.",
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
    )
    if config.allowed_origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=config.allowed_origins, allow_methods=["*"], allow_headers=["*"]
        )
    # There is no sign-in, so a page on another site must not reach the API through DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[h.strip("[]") for h in config.allowed_hosts])

    @app.middleware("http")
    async def frame(request: Request, call_next: Any) -> Response:
        sent = request.headers.get("x-request-id", "")
        request.state.id = sent if re.fullmatch(r"[\w.-]{1,64}", sent) else uuid.uuid4().hex
        size = request.headers.get("content-length", "0")
        origin = request.headers.get("origin", "")
        if size.isdigit() and int(size) > config.max_body_mb * 1_000_000:
            response = _envelope(request, 413, "request.too_large", f"The limit is {config.max_body_mb} MB")
        elif request.method not in ("GET", "HEAD", "OPTIONS") and _foreign(request, origin, config):
            response = _envelope(request, 403, "request.cross_origin", "Changes are accepted from the studio only")
        else:
            try:
                response = await call_next(request)
            except Exception:
                log.exception("unhandled error, request %s", request.state.id)
                response = _envelope(request, 500, "internal.error", "Something broke on the server")
        response.headers["X-Request-Id"] = request.state.id
        response.headers["X-App-Version"] = __version__
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(NoFolder)
    async def no_folder(request: Request, e: NoFolder) -> Response:
        return _envelope(request, 404, "extract.no_folder", str(e))

    @app.exception_handler(Fault)
    async def fault(request: Request, e: Fault) -> Response:
        return _envelope(request, e.status, e.code, e.message, e.details)

    @app.exception_handler(ModelError)
    async def invalid_model(request: Request, e: ModelError) -> Response:
        details = [p.model_dump() for p in e.problems]
        return _envelope(request, 422, "model.invalid", f"The model has {len(details)} problem(s)", details)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, e: RequestValidationError) -> Response:
        details = [
            {"field": ".".join(str(x) for x in d["loc"][1:]), "code": d["type"], "message": d["msg"]}
            for d in e.errors()
        ]
        return _envelope(request, 422, "validation.failed", "The request is not valid", details)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, e: StarletteHTTPException) -> Response:
        code = {404: "resource.not_found", 405: "request.method_not_allowed"}.get(e.status_code, "request.failed")
        return _envelope(request, e.status_code, code, str(e.detail))

    @app.exception_handler(NotFound)
    async def not_found(request: Request, e: NotFound) -> Response:
        return _envelope(request, 404, "model.not_found", f"No model has the id '{e}'")

    @app.exception_handler(Conflict)
    async def conflict(request: Request, e: Conflict) -> Response:
        return _envelope(request, 409, "model.conflict", str(e))

    @app.exception_handler(EditError)
    async def cannot_edit(request: Request, e: EditError) -> Response:
        return _envelope(request, 422, "edit.not_possible", str(e))

    @app.exception_handler(CannotGenerate)
    async def cannot(request: Request, e: CannotGenerate) -> Response:
        return _envelope(request, 422, "generate.not_possible", str(e))

    def writable() -> None:
        if config.read_only:
            raise Fault(403, "server.read_only", "This studio is read-only")

    # ---- health

    @app.get("/healthz", tags=["health"])
    def healthz() -> Health:
        return Health(status="ok")

    @app.get("/readyz", tags=["health"], response_model=Health)
    def readyz(response: Response) -> Health:
        found = {
            "models": "ok" if config.models_dir.is_dir() else "missing",
            "library": "ok" if shelf else "missing",
        }
        ok = all(v == "ok" for v in found.values())
        response.status_code = 200 if ok else 503
        return Health(status="ok" if ok else "degraded", checks=found)

    @app.get("/version", tags=["health"])
    def version() -> Version:
        return Version(
            name="arch",
            version=__version__,
            commit=config.commit,
            built_at=config.built_at,
            read_only=config.read_only,
            source_roots=[r.name for r in config.source_roots],
        )

    # ---- models on disk

    @app.get("/api/v1/models", tags=["models"])
    def list_models(limit: Annotated[int, Query(ge=1, le=200)] = 50, cursor: str = "") -> Summaries:
        ids = [i for i in space.ids() if i > cursor]
        rows = []
        for id, m in space.each(ids[:limit]):
            if isinstance(m, ModelError):
                rows.append(Summary(id=id, name=id, error=str(m)))
                continue
            rows.append(
                Summary(
                    id=id,
                    name=m.name,
                    description=m.description,
                    elements=len(m.elements),
                    relations=len(m.relations),
                    entities=len(m.entities),
                    operations=len(m.operations),
                    flows=len(m.flows),
                    qualities=len(m.qualities),
                    constraints=len(m.constraints),
                    decisions=len(m.decisions),
                    proposed=len(m.proposals()),
                    findings=checks.open_counts(m),
                )
            )
        return Summaries(items=rows, next_cursor=ids[limit - 1] if len(ids) > limit else None)

    @app.post("/api/v1/models", tags=["models"], status_code=201)
    def create_model(body: Create) -> Stored:
        writable()
        model = _valid(body.model)
        return Stored(id=body.id, revision=space.create(body.id, model), model=model)

    @app.get("/api/v1/models/{model_id}", tags=["models"])
    def read_model(model_id: str) -> Stored:
        model, rev = space.read(model_id)
        return Stored(id=model_id, revision=rev, model=model)

    @app.put("/api/v1/models/{model_id}", tags=["models"])
    def save_model(model_id: str, model: Model, if_match: Annotated[str, Header()]) -> Stored:
        writable()
        _valid(model)
        return Stored(id=model_id, revision=space.save(model_id, model, if_match.strip('"')), model=model)

    @app.delete("/api/v1/models/{model_id}", tags=["models"], status_code=204)
    def delete_model(model_id: str) -> None:
        writable()
        space.delete(model_id)

    @app.get("/api/v1/models/{model_id}/revision", tags=["models"])
    def read_revision(model_id: str) -> Revision:
        """Enough to notice that somebody else saved."""
        return Revision(id=model_id, revision=revision(space.text(model_id)))

    @app.get("/api/v1/models/{model_id}/text", tags=["models"])
    def read_text(model_id: str) -> StoredText:
        text = space.text(model_id)
        return StoredText(id=model_id, revision=revision(text), text=text)

    @app.put("/api/v1/models/{model_id}/text", tags=["models"])
    def save_text(model_id: str, body: Text, if_match: Annotated[str, Header()]) -> Stored:
        writable()
        rev = space.save_text(model_id, body.text, if_match.strip('"'))
        return Stored(id=model_id, revision=rev, model=loads(body.text))

    # ---- work on a model that is sent along

    @app.post("/api/v1/parse", tags=["model"])
    def parse_text(body: Text) -> Model:
        """YAML to a validated model."""
        return loads(body.text)

    @app.post("/api/v1/format", tags=["model"])
    def format_model(model: Model, like: str = "") -> Text:
        """A model to YAML. With `like`, the comments and order of that saved model are kept."""
        return Text(text=dumps(_valid(model), space.text(like) if like else None))

    @app.post("/api/v1/edits", tags=["model"])
    def edit_model(body: Change) -> Model:
        """The model with these edits applied, every reference still valid."""
        return apply(_valid(body.model), body.edits)

    @app.post("/api/v1/adoptions", tags=["model"])
    def adopt_differences(body: Adopt) -> Model:
        """The model with the code's side of these differences taken over."""
        return adopt(_valid(body.model), body.found, body.differences)

    @app.post("/api/v1/pictures", tags=["model"])
    def draw(body: Draw) -> Picture:
        """Which boxes and lines a view shows, and where they go."""
        return picture(_valid(body.model), body.view)

    @app.post("/api/v1/views", tags=["model"])
    def suggest_views(model: Model) -> list[View]:
        return default_views(_valid(model))

    @app.post("/api/v1/checks", tags=["model"])
    def check(model: Model) -> Checked:
        found = checks.run(_valid(model))
        return Checked(findings=found, threats=checks.threats(model))

    def run_generator(body: Generate) -> list[File]:
        repository = read_repository(tree(body.code), body.code.name) if body.code else None
        return generate(_valid(body.model), body.generator, body.options, repository)

    @app.post("/api/v1/changes", tags=["model"])
    def compare_versions(body: Versions) -> Changes:
        """What changed between two versions of a design, what it breaks, and which change still needs a decision."""
        return changes(_valid(body.before), _valid(body.after))

    # ---- everything about one repository

    def about(body: About) -> Subject:
        code = body.code or (Source(path=path) if (path := config.find(body.id)) else None)
        if not (body.id or body.model or code):
            raise Fault(422, "about.empty", "Name a saved model, or send a model or code")
        files = tree(code) if code else None
        return subject_of(space, files, _valid(body.model) if body.model else None, body.id, code.name if code else "")

    @app.post("/api/v1/briefs", tags=["repository"])
    def brief_repository(body: About) -> Brief:
        """What to know before working on a repository: technical, functional, contextual and governance."""
        s = about(body)
        return brief_of(s, *space.around(s.design))

    @app.post("/api/v1/lookups", tags=["repository"])
    def look_up_entries(body: Question) -> Answers:
        """What a repository has about a question, best first, and what each is tied to."""
        s = about(body)
        return Answers(items=look_up(s.model, s.repository, body.query))

    @app.post("/api/v1/files", tags=["model"])
    def make_files(body: Generate) -> Files:
        """Run a generator."""
        return Files(files=run_generator(body))

    @app.post("/api/v1/archives", tags=["model"], response_class=Response)
    def make_archive(body: Generate) -> Response:
        """Run a generator and return its files as one zip."""
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for f in run_generator(body):
                z.writestr(zipfile.ZipInfo(f.path), f.raw(), zipfile.ZIP_DEFLATED)
        name = f'attachment; filename="{body.generator}.zip"'
        return Response(out.getvalue(), media_type="application/zip", headers={"Content-Disposition": name})

    # ---- reading code

    def tree(source: Source) -> SourceTree:
        if source.only is not None and (unknown := set(source.only) - set(EXTRACTORS)):
            raise Fault(422, "extract.unknown", f"No extractor is called {', '.join(sorted(unknown))}")
        if source.path is None:
            if not source.files:
                raise Fault(422, "extract.empty", "Send files, or the path of a folder")
            return SourceTree(files=source.files)
        return SourceTree(root=config.folder(source.path))

    @app.get("/api/v1/folders", tags=["extract"])
    def folders(path: str = "") -> Folders:
        """Folders the server may read code from: the roots, or what is inside one of them."""
        return Folders(items=config.folders(path))

    @app.post("/api/v1/extractions", tags=["extract"])
    def extract_model(source: Source) -> Extraction:
        """Read a model out of code."""
        return extract(tree(source), source.name, source.only)

    @app.post("/api/v1/drift", tags=["extract"])
    def compare(body: Compare) -> Drift:
        """What the code has that the model does not, and the other way around."""
        return drift(_valid(body.model), tree(body), body.only)

    @app.post("/api/v1/models/{model_id}/designs", tags=["extract"])
    def populate_designs(model_id: str, body: Populate) -> Designs:
        """The design of each system of a landscape, against its code."""
        if not body.dry_run:
            writable()
        root = config.folder(body.path)
        try:
            rows = populate(space, model_id, root, systems=body.systems, take=body.take, dry_run=body.dry_run)
        except ValueError as e:
            raise Fault(422, "designs.unknown", str(e)) from e
        return Designs(items=rows)

    # ---- what the studio can do, and the library

    @app.get("/api/v1/generators", tags=["catalog"])
    def list_generators() -> Generators:
        return Generators(items=[g for g, _ in GENERATORS.values()])

    @app.get("/api/v1/extractors", tags=["catalog"])
    def list_extractors() -> Extractors:
        return Extractors(items=[x for x, _ in EXTRACTORS.values()])

    @app.get("/api/v1/rules", tags=["catalog"])
    def list_rules() -> Rules:
        return Rules(items=[r for r, _ in checks.RULES.values()])

    @app.get("/api/v1/schema", tags=["catalog"])
    def schema() -> dict[str, Any]:
        """The JSON Schema of `arch-model/v1`."""
        return json_schema()

    @app.get("/api/v1/library", tags=["library"])
    def read_library(q: str = "", section: library.Section | None = None) -> Entries:
        found = library.search(shelf, q) if q.strip() else shelf
        return Entries(
            items=[library.Entry(**p.model_dump(exclude={"body"})) for p in found if section in (None, p.section)]
        )

    @app.get("/api/v1/library/{section}/{page_id}", tags=["library"])
    def read_page(section: library.Section, page_id: str) -> library.Page:
        for p in shelf:
            if (p.section, p.id) == (section, page_id):
                return p
        raise Fault(404, "library.not_found", f"The library has no {section} page called '{page_id}'")

    # The agents' door, on the same port. Host names and origins are checked above, for every path alike.
    agent_app = agents.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=True,
        max_request_body_size=config.max_body_mb * 1_000_000,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    app.router.routes.extend(agent_app.routes)

    _mount_studio(app, config.static_dir)
    return app


def _valid(model: Model) -> Model:
    """A request body has passed the shape check. This adds the references."""
    return parse(model.document())


def _foreign(request: Request, origin: str, config: Settings) -> bool:
    if not origin:
        return False
    return origin.split("://", 1)[-1] != request.headers.get("host") and origin not in config.allowed_origins


def _envelope(
    request: Request, status: int, code: str, message: str, details: list[dict[str, str]] | None = None
) -> JSONResponse:
    error = {
        "code": code,
        "message": message,
        "status": status,
        "details": details or [],
        "request_id": getattr(request.state, "id", ""),
        "retry_after": None,
    }
    return JSONResponse({"error": error}, status_code=status)


CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "font-src 'self' data:; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
)


def _mount_studio(app: FastAPI, folder: Path) -> None:
    root = folder.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def studio(path: str) -> Response:
        if path.startswith(("api/", "healthz", "readyz", "version")):
            raise StarletteHTTPException(404, "Not found")
        index = root / "index.html"
        if not index.is_file():
            return PlainTextResponse("The studio is not built. Run `npm run build` in frontend/.", status_code=404)
        file = (root / path).resolve()
        headers = {"Content-Security-Policy": CSP, "Referrer-Policy": "same-origin"}
        if path and file.is_file() and file.is_relative_to(root):
            if path.startswith("assets/"):
                headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return FileResponse(file, headers=headers)
        return FileResponse(index, headers={**headers, "Cache-Control": "no-cache"})
