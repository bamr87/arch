"""What a repository has written down: decision records, and the routes of a Django project."""

import textwrap

from archstudio.drift import adopt, compare, drift, settle
from archstudio.extract import SourceTree, extract
from archstudio.model import Decision, Model

RECORD = """
    # ADR 0002 — Keep orders in Postgres

    - **Status**: accepted
    - **Date**: 2026-11-20
    <!-- added by a job -->

    ## Context

    Orders must survive a crash. See [the notes](notes.md).

    ## Decision

    | # | Decision | Enforced by |
    |---|---|---|
    | 1 | **One database for orders** | `db` |

    ## Consequences

    **Positive**

    - `src/orders/` needs no files
      of its own.
      - Not even one.
    - A backup covers it.

    ## Alternatives considered

    - **SQLite** — one writer
      at a time.
    - **Files** — no transactions.
"""
CODE = {
    "docker-compose.yml": "services:\n  web: {build: .}\n  db: {image: 'postgres:18'}\n",
    "docs/adr/0000-template.md": "# ADR NNNN — Title\n",
    "docs/adr/README.md": "# Decisions\n",
    "docs/adr/0002-orders-in-postgres.md": RECORD,
    "docs/other/docs/adr/0009-of-somebody-else.md": RECORD,
    "lineage/decisions/ADR-0001-first.md": "---\nstatus: Draft\n---\n# ADR-0001: First\n",
}


def tree(files):
    return SourceTree(files={k: textwrap.dedent(v) for k, v in files.items()})


def test_decision_records():
    m = extract(tree(CODE), "shop").model
    record, first = m.decisions
    assert (
        record.model_dump()
        == Decision(
            id="orders-in-postgres",
            title="Keep orders in Postgres",
            status="accepted",
            date="2026-11-20",
            context="Orders must survive a crash. See the notes.",
            options=["**SQLite** — one writer at a time.", "**Files** — no transactions."],
            decision="- **One database for orders**",
            consequences="- `src/orders/` needs no files of its own.\n  - Not even one.\n- A backup covers it.",
            elements=["db"],
            source="docs/adr/0002-orders-in-postgres.md",
        ).model_dump()
    )
    assert (first.id, first.title, first.status, first.date) == ("first", "First", "proposed", "")


def test_a_long_record_is_cut_between_its_items():
    items = "\n".join(f"- Item {n} " + "x" * 90 for n in range(20))
    record = f"# Long\n\n## Decision\n\nWe do all of this:\n\n{items}\n\nAnd more.\n\n## Context\n\n{'word ' * 400}"
    decision = extract(tree({"docs/adr/0001-long.md": record}), "shop").model.decisions[0]
    assert decision.decision.startswith("We do all of this:\n\n- Item 0 ")
    assert [x[:7] for x in decision.decision.splitlines()[2:]] == [f"- Item {n}"[:7] for n in range(6)]
    assert "more" not in decision.decision and len(decision.context) <= 700


def test_drift_of_decisions():
    code = tree(CODE)
    design = extract(code, "shop").model
    mine = Decision(id="mine", title="Made here")
    design.decisions.append(mine)
    assert drift(design, code).differences == []

    later = {**CODE, "docs/adr/0003-new.md": "# New\n"} | {
        "docs/adr/0002-orders-in-postgres.md": RECORD.replace("accepted", "superseded")
    }
    del later["lineage/decisions/ADR-0001-first.md"]
    d = drift(design, tree(later))
    assert {(x.what, x.change, x.id, x.field) for x in d.differences} == {
        ("decision", "undocumented", "new", ""),
        ("decision", "changed", "orders-in-postgres", "status"),
        ("decision", "missing", "first", ""),
    }
    taken = adopt(design, d.found, d.differences)
    assert [(x.id, x.status) for x in taken.decisions] == [
        ("orders-in-postgres", "superseded"),
        ("mine", "proposed"),
        ("new", "accepted"),
    ]


def test_a_design_that_says_nothing_about_data_is_not_accused_unless_it_is_whole():
    code = extract(tree({**CODE, "db/a.sql": "CREATE TABLE a (id int PRIMARY KEY);"}), "shop").model
    design = code.model_copy(update={"decisions": [], "entities": []}, deep=True)
    assert compare(design, code) == []
    assert {x.what for x in compare(design, code, whole=True)} == {"decision", "entity"}
    again = drift(design, tree({**CODE, "db/a.sql": "CREATE TABLE a (id int PRIMARY KEY);"}), whole=True)
    whole, left = settle(design, again, whole=True)
    assert left.differences == [] and whole.decisions == code.decisions and whole.entities == code.entities


def routes(files) -> set[tuple[str, str, str]]:
    base = {"manage.py": "import django", "shop/__init__.py": "", "shop/settings.py": 'ROOT_URLCONF = "shop.urls"\n'}
    m: Model = extract(tree({**base, **files}), "demo").model
    return {(o.method, o.path, o.summary) for o in m.operations}


def test_django_routes_are_followed_from_the_root():
    assert routes(
        {
            "shop/urls.py": """
                from django.contrib import admin
                from django.urls import include, path, re_path
                from orders.more import extra
                from orders import views
                urlpatterns = [
                    path("admin/", admin.site.urls),
                    path("api/orders", include("orders.urls")),
                    path("api/orders/", include("orders.urls")),
                    path("more/", include(extra)),
                    re_path(r"^old/(?P<year>[0-9]{4})/$", views.old),
                    *extra,
                ]
                urlpatterns += [path("sign/", views.csrf_exempt(views.Sign.as_view()))]
                urlpatterns.append(path("api/", include("orders.router")))
            """,
            "orders/__init__.py": "",
            "orders/urls.py": """
                from django.urls import path
                from . import views
                urlpatterns = [path("", views.orders), path("<int:pk>/lines/", views.Lines.as_view())]
            """,
            "orders/more.py": 'from django.urls import path\nfrom .views import old\nextra = [path("x/", old)]',
            # The same name in a file that comes first, but not the one that is imported.
            "orders/actions.py": "def orders(request):\n    '''Not a view.'''",
            "orders/views.py": '''
                from rest_framework import generics
                from rest_framework.decorators import api_view
                @api_view(["GET", "POST"])
                def orders(request):
                    """Orders of a customer."""
                def old(request, year):
                    """What was."""
                    if request.method == "POST":
                        pass
                class Base(generics.ListCreateAPIView):
                    """Lines of an order."""
                class Lines(Base):
                    http_method_names = ["get"]
                class Sign:
                    def post(self, request):
                        """Sign it."""
            ''',
            "orders/router.py": """
                from rest_framework.routers import DefaultRouter
                from .sets import BookSet, TagSet
                router = DefaultRouter()
                router.register("books", BookSet)
                router.register("", TagSet)
                urlpatterns = router.urls
            """,
            "orders/sets.py": '''
                from rest_framework import mixins, viewsets
                class BookSet(viewsets.ModelViewSet):
                    http_method_names = ["get", "post"]
                    @action(detail=True, methods=["post"], url_path="put-back")
                    def put_back(self, request, pk):
                        """Put a book back."""
                class TagSet(mixins.ListModelMixin, viewsets.GenericViewSet):
                    pass
            ''',
        }
    ) == {
        ("GET", "/api/orders", "Orders of a customer."),
        ("POST", "/api/orders", "Orders of a customer."),
        ("GET", "/api/orders/{pk}/lines/", "Lines"),
        ("GET", "/more/x/", "What was."),
        ("POST", "/more/x/", "What was."),
        ("GET", "/old/{year}/", "What was."),
        ("POST", "/old/{year}/", "What was."),
        ("GET", "/x/", "What was."),
        ("POST", "/x/", "What was."),
        ("POST", "/sign/", "Sign it."),
        ("GET", "/api/books/", "List books"),
        ("POST", "/api/books/", "Create books"),
        ("GET", "/api/books/{id}/", "Read one of books"),
        ("POST", "/api/books/{id}/put-back/", "Put a book back."),
        ("GET", "/api/", "List api"),
    }


def test_a_url_file_that_includes_itself_or_is_not_there():
    urls = """
        from django.urls import include, path
        urlpatterns = [path("a/", include("shop.urls")), path("b/", include("not.there")), path("c/", include(gone))]
    """
    assert routes({"shop/urls.py": urls}) == set()


def test_code_and_its_openapi_file_describe_one_operation():
    api = """
        openapi: 3.1.0
        paths:
          /o/{public_id}/: {get: {summary: One, responses: {200: {content: {application/json: {schema: {$ref: '#/components/schemas/O'}}}}}}}
        components: {schemas: {O: {type: object, properties: {n: {type: integer}}}}}
    """
    urls = 'from django.urls import path\nfrom . import views\nurlpatterns = [path("o/<int:pk>", views.one)]'
    files = {"shop/urls.py": urls, "shop/views.py": 'def one(request):\n    """An order."""', "openapi.yml": api}
    assert routes(files) == {("GET", "/o/{pk}", "An order.")}


def test_a_log_of_decisions_in_one_file():
    log = """
        # Decisions

        ## 2026-10-27 — ADR-042: Check what is sent
        Only the number crosses.

        ### Why
        Text can lie.

        ## 2026-10-03 — ADR-041: Agents never merge
        **Status:** superseded

        A person does.
    """
    made = extract(tree({"docs/DECISIONS.md": log, "docs/adr.md": "# None\n"}), "shop").model.decisions
    assert [(d.id, d.title, d.status, d.date, d.decision.splitlines()[0]) for d in made if "42" in d.id] == [
        ("adr-42-check-what-is-sent", "Check what is sent", "accepted", "2026-10-27", "Only the number crosses.")
    ]
    assert [(d.status, d.source) for d in made if "41" in d.id] == [("superseded", "docs/DECISIONS.md:10")]


def operations(files) -> set[tuple[str, str, str]]:
    return {(o.element, o.method, o.path) for o in extract(tree(files), "demo").model.operations}


def test_a_program_that_is_one_file():
    app = """
        '''Answers questions.'''
        from fastapi import FastAPI
        app = FastAPI()
        @app.get("/healthz")
        def health(): ...
        SCHEMA = '''
        CREATE TABLE IF NOT EXISTS notes (  -- what was asked
          id INTEGER PRIMARY KEY, text TEXT NOT NULL
        );
        '''
        OTHER = "please CREATE TABLE by hand"
        def more(name): return f"CREATE TABLE {name} (id int)"
    """
    files = {
        "tools/ask/app.py": app,
        "tools/ask/requirements.txt": "fastapi\n",
        "tools/ask/helper.py": "x = 1",
        ".kit/app.py": app,
    }
    m = extract(tree(files), "demo").model
    ask = next(e for e in m.elements if e.kind == "container")
    assert (ask.id, ask.type, ask.technology) == ("ask", "service", "Python, FastAPI")
    assert ask.description == "Answers questions."
    assert [e.id for e in m.elements if e.kind == "container"] == ["ask"]
    assert [(o.element, o.path) for o in m.operations] == [("ask", "/healthz")]
    assert [(e.id, [(f.name, f.pk) for f in e.fields]) for e in m.entities] == [
        ("notes", [("id", True), ("text", False)])
    ]


def test_routes_that_a_file_or_a_declaration_names():
    functions = """
        app.http('sendNote', { methods: ['POST', 'OPTIONS'], route: 'notes/{id}', handler: send });
        app.http('ping', { handler: async () => {} });
    """
    files = {
        "api/package.json": '{"name": "api", "dependencies": {"@azure/functions": "^4"}}',
        "api/src/functions/notes.js": functions,
        "web/package.json": '{"name": "web", "dependencies": {"next": "16"}}',
        "web/app/(site)/api/notes/[...path]/route.ts": "export async function GET() {}\nexport const DELETE = x;",
    }
    assert operations(files) == {
        ("api", "POST", "/api/notes/{id}"),
        ("api", "GET", "/api/ping"),
        ("api", "POST", "/api/ping"),
        ("web", "GET", "/api/notes/{path}"),
        ("web", "DELETE", "/api/notes/{path}"),
    }
    bare = operations({**files, "api/host.json": '{"extensions": {"http": {"routePrefix": ""}}}'})
    assert ("api", "GET", "/ping") in bare


def test_an_openapi_file_belongs_to_the_program_that_answers():
    api = "openapi: 3.1.0\npaths:\n  /notes/{note_id}: {get: {}}\n  /later: {post: {}}\n"
    files = {
        "package.json": '{"name": "editor", "engines": {"vscode": "1"}}',
        "src/main.ts": "",
        "server/requirements.txt": "fastapi",
        "server/notes/__init__.py": "",
        "server/notes/app.py": '@app.get("/notes/{id}")\ndef one(id): ...',
        "schemas/openapi.yml": api,
    }
    assert operations(files) == {("notes", "GET", "/notes/{id}"), ("notes", "POST", "/later")}


def test_scripts_import_from_the_top_and_tests_are_not_parts():
    files = {
        "tools/core/__init__.py": "",
        "tools/core/a.py": "from tools.weekly import plan",
        "tools/weekly/__init__.py": "",
        "tools/weekly/plan.py": "",
        "tools/weekly/tests.py": "from tools.core import a",
        "tools/requirements.txt": "",
    }
    m = extract(tree(files), "demo").model
    assert [(r.from_.split("-")[-1], r.to.split("-")[-1]) for r in m.relations] == [("core", "weekly")]


def test_a_whole_design_has_the_parts_of_every_container():
    code = extract(tree({"a/__init__.py": "", "a/x.py": "from a import y", "a/y.py": ""}), "demo").model
    design = code.model_copy(
        update={"elements": [e for e in code.elements if e.kind != "component"], "relations": [], "views": []}
    )
    assert compare(design, code) == []
    assert {x.id for x in compare(design, code, whole=True)} >= {"a-x", "a-y"}
