import textwrap

import pytest

from archstudio.extract import extract
from archstudio.extract.common import SourceTree, from_image, safe_env
from archstudio.model import Index


def read(only=None, **files):
    clean = {k.replace("__", "/").replace("_dot_", "."): textwrap.dedent(v) for k, v in files.items()}
    return extract(SourceTree(files=clean), "demo", only)


def tree(files, name="demo"):
    return extract(SourceTree(files={k: textwrap.dedent(v) for k, v in files.items()}), name)


COMPOSE = """
    services:
      web:
        build: ./web
        ports: ["127.0.0.1:${WEB_PORT:-3000}:80"]
        depends_on: [api]
      api:
        build: {context: ./api}
        environment:
          DATABASE_URL: postgresql://app:hunter2@db:5432/app
          CACHE: redis://cache:6379
          LOG_LEVEL: info
      db: {image: "postgres:18"}
      cache: {image: "redis:8-alpine"}
      db-init: {image: "postgres:18", depends_on: {db: {condition: service_healthy}}}
      redis-exporter: {image: "oliver006/redis_exporter:latest"}
"""


def test_compose():
    x = tree({"docker-compose.yml": COMPOSE})
    by = Index(x.model).by_id
    assert {k: by[k].type for k in ("web", "api", "db", "cache", "db-init", "redis-exporter")} == {
        "web": "webapp",
        "api": "service",
        "db": "database",
        "cache": "cache",
        "db-init": "job",
        "redis-exporter": "service",
    }
    assert by["web"].port == 80
    assert by["api"].parent == "demo"
    links = {(r.from_, r.to): (r.kind, r.technology) for r in x.model.relations}
    assert links[("web", "api")][0] == "calls"
    assert links[("api", "db")] == ("uses", "SQL")
    assert links[("api", "cache")] == ("uses", "RESP")


def test_a_password_in_a_url_never_reaches_the_model():
    x = tree({"docker-compose.yml": COMPOSE})
    assert "hunter2" not in x.model.model_dump_json()
    env = Index(x.model).by_id["api"].env
    assert env["DATABASE_URL"] == "${DATABASE_URL}"
    assert env["LOG_LEVEL"] == "info"


@pytest.mark.parametrize(
    ("name", "value"),
    [("API_KEY", "abc"), ("DB_PASSWORD", "x"), ("X", "ghp_abcdef"), ("U", "https://u:p@host"), ("GITHUB_TOKEN", "t")],
)
def test_secrets_become_references(name: str, value: str):
    assert safe_env({name: value}) == {name: f"${{{name}}}"}


@pytest.mark.parametrize(
    ("image", "kind"),
    [
        ("postgres:18", "database"),
        ("ghcr.io/x/pgvector:pg18", "database"),
        ("localhost:5000/redis", "cache"),
        ("nginx@sha256:abc", "gateway"),
        ("acme/api:1", None),
    ],
)
def test_known_images(image: str, kind: str | None):
    found = from_image(image)
    assert (found[0] if found else None) == kind


def test_code_belongs_to_the_container_built_from_it():
    x = tree(
        {
            "docker-compose.yml": COMPOSE,
            "api/pyproject.toml": 'dependencies = ["fastapi", "sqlalchemy"]',
            "api/shop/__init__.py": "",
            "api/shop/main.py": '''
                """Routes."""
                from fastapi import APIRouter
                from . import store
                router = APIRouter(prefix="/orders")
                @router.get("/{id}")
                def read_order(id: str):
                    """Read one order."""
            ''',
            "api/shop/store.py": """
                from sqlalchemy.orm import Mapped, mapped_column
                class Customer(Base):
                    __tablename__ = "customers"
                    id: Mapped[int] = mapped_column(primary_key=True)
                class Order(Base):
                    __tablename__ = "orders"
                    id: Mapped[int] = mapped_column(primary_key=True)
                    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"))
                    note: Mapped[str | None] = mapped_column()
            """,
            "web/package.json": '{"name": "web", "dependencies": {"react": "19"}, "devDependencies": {"typescript": "6"}}',
            "web/src/main.tsx": "import { App } from './app/App'\nimport '@/lib/http'",
            "web/src/app/App.tsx": "import { get } from '../lib/http'",
            "web/src/lib/http.ts": "",
        }
    )
    by = Index(x.model).by_id
    assert by["api-main"].parent == "api" and by["api"].technology == "Python, FastAPI"
    assert by["api-main"].description == "Routes."
    assert by["web-lib"].parent == "web" and by["web"].technology == "TypeScript, React"
    links = {(r.from_, r.to) for r in x.model.relations if r.kind == "depends"}
    assert {
        ("api-main", "api-store"),
        ("web-main", "web-app"),
        ("web-app", "web-lib"),
        ("web-main", "web-lib"),
    } <= links
    (route,) = x.model.operations
    assert (route.element, route.method, route.path, route.summary) == ("api", "GET", "/orders/{id}", "Read one order.")
    order = next(e for e in x.model.entities if e.id == "order")
    assert order.store == "db"
    assert {f.name: (f.pk, f.nullable, f.ref) for f in order.fields} == {
        "id": (True, False, None),
        "customer_id": (False, False, "customer.id"),
        "note": (False, True, None),
    }


def test_django_models():
    x = tree(
        {
            "manage.py": "x",
            "blog/__init__.py": "",
            "blog/models.py": """
                from django.db import models
                class Post(models.Model):
                    title = models.CharField(max_length=10)
                    author = models.ForeignKey("Author", on_delete=models.CASCADE, null=True)
                class Author(models.Model):
                    email = models.EmailField(unique=True)
            """,
        }
    )
    post = next(e for e in x.model.entities if e.id == "post")
    assert [(f.name, f.type, f.ref) for f in post.fields] == [
        ("id", "bigint", None),
        ("title", "string", None),
        ("author_id", "bigint", "author.id"),
    ]
    assert Index(x.model).by_id["blog"].technology == "Python, Django"


def test_sql():
    x = tree(
        {
            "schema.sql": """
                CREATE TABLE users (id UUID PRIMARY KEY, email VARCHAR(80) NOT NULL UNIQUE);
                CREATE TABLE posts (
                    id BIGSERIAL PRIMARY KEY, user_id UUID NOT NULL REFERENCES users(id), body TEXT,
                    CONSTRAINT x UNIQUE (body)
                );
            """
        }
    )
    posts = next(e for e in x.model.entities if e.id == "posts")
    assert [(f.name, f.type, f.nullable, f.ref) for f in posts.fields] == [
        ("id", "bigint", False, None),
        ("user_id", "uuid", False, "users.id"),
        ("body", "text", True, None),
    ]


def test_kubernetes():
    x = tree(
        {
            "k8s/all.yaml": """
                apiVersion: apps/v1
                kind: Deployment
                metadata: {name: api, namespace: shop}
                spec:
                  replicas: 3
                  template:
                    metadata: {labels: {app: api}}
                    spec:
                      containers:
                        - name: api
                          image: acme/api:1
                          ports: [{containerPort: 8000}]
                          env:
                            - {name: DB, value: "postgres://pg:5432/x"}
                            - {name: KEY, valueFrom: {secretKeyRef: {name: s, key: k}}}
                ---
                apiVersion: apps/v1
                kind: StatefulSet
                metadata: {name: postgres, namespace: shop}
                spec:
                  template:
                    metadata: {labels: {app: pg}}
                    spec: {containers: [{name: pg, image: "postgres:18"}]}
                ---
                apiVersion: v1
                kind: Service
                metadata: {name: pg}
                spec: {selector: {app: pg}}
                ---
                apiVersion: networking.k8s.io/v1
                kind: Ingress
                metadata: {name: edge}
                spec: {rules: [{http: {paths: [{path: /, backend: {service: {name: api, port: {number: 80}}}}]}}]}
            """
        }
    )
    by = Index(x.model).by_id
    assert by["api"].replicas == 3 and by["api"].runs_on == ["ns-shop"]
    assert by["api"].env["KEY"] == "${KEY}"
    assert {(r.from_, r.to) for r in x.model.relations} == {("api", "postgres"), ("edge", "api")}


def test_terraform():
    x = tree(
        {
            "main.tf": """
                resource "aws_ecs_cluster" "main" { name = "x" }
                resource "aws_ecs_service" "api" {
                  cluster = aws_ecs_cluster.main.id
                  environment = { DB = aws_db_instance.orders.endpoint }
                }
                resource "aws_db_instance" "orders" { engine = "postgres" }
                resource "aws_s3_bucket_public_access_block" "noise" { bucket = "b" }
            """,
            "broken.tf": "resource {{{",
        }
    )
    by = Index(x.model).by_id
    assert by["orders"].type == "database"
    assert by["api"].runs_on == ["ecs_cluster-main"]
    assert [(r.from_, r.to) for r in x.model.relations] == [("api", "orders")]
    assert not any("noise" in e for e in by)
    assert any("broken.tf" in w for w in x.warnings)


def test_openapi():
    x = tree(
        {
            "openapi.json": """{"openapi": "3.1.0", "info": {"title": "Pets"},
              "paths": {"/pets": {"get": {"summary": "List", "responses": {"200": {"content": {"application/json":
                {"schema": {"type": "array", "items": {"$ref": "#/components/schemas/Pet"}}}}}}}}},
              "components": {"schemas": {"Pet": {"type": "object", "required": ["id"],
                "properties": {"id": {"type": "integer"}, "born": {"type": "string", "format": "date"}}}}}}"""
        }
    )
    (o,) = x.model.operations
    assert (o.element, o.response, o.many) == ("pets", "pet", True)
    assert [(f.name, f.type, f.nullable) for f in x.model.entities[0].fields] == [
        ("id", "integer", False),
        ("born", "date", True),
    ]


def test_mermaid():
    x = tree(
        {
            "sketch.mmd": """
                flowchart LR
                  user([Shopper]) --> web[Web app]
                  subgraph shop [The shop]
                    web -->|orders| api[API]
                    api --> db[(Orders)] & bus{{Events}}
                  end
                  api -.->|placed| bus
            """
        }
    )
    by = Index(x.model).by_id
    assert (by["user"].kind, by["db"].type, by["bus"].type) == ("person", "database", "queue")
    assert by["api"].parent == "shop"
    labels = {(r.from_, r.to, r.kind): r.label for r in x.model.relations}
    assert labels[("web", "api", "calls")] == "orders"
    assert labels[("api", "bus", "publishes")] == "placed"


def test_fleet():
    x = tree(
        {
            "_data/projects.yml": """
                - {name: site, slug: site, submodule_path: projects/site, repo_url: "https://github.com/o/site"}
                - {name: theme, slug: theme, submodule_path: projects/theme, repo_url: "https://github.com/o/theme"}
            """,
            "_data/fleet.yml": "# settings\nhub:\n  repo: bamr87/bamr87\n\n  # whose\n  owners: [o]\nother: [a: {]\n",
            "projects/site/_config.yml": 'remote_theme             : "o/theme"\n',
            "projects/site/.github/workflows/ci.yml": "jobs:\n  a:\n    uses: bamr87/bamr87/.github/workflows/ci.yml@v2\n",
        },
        name="",
    )
    assert {(r.from_, r.to, r.label) for r in x.model.relations} == {
        ("site", "theme", "theme"),
        ("site", "hub", "shared CI"),
    }
    assert x.unread == ["theme"] and "1 of 2 repos" in x.warnings[0]
    assert x.model.name == "bamr87 fleet"
    assert Index(x.model).by_id["hub"].properties == {"repo": "bamr87/bamr87"}


REGISTRY_OF_AN_ORG = {
    "_data/projects.yml": """
        - {name: app, repo_url: "https://github.com/Org/app", live_url: null}
        - {name: theirs, repo_url: "https://github.com/someone/theirs"}
    """,
    "_data/fleet.yml": "hub:\n  repo: org/.github\n  owners: [org]\nframework: {repo: base/hub, ref: v2}\n",
}


@pytest.mark.parametrize("at", ["", ".github/"])
def test_the_registry_of_another_owner(at):
    """An organization keeps its registry in `.github`, and has no submodules: its repositories are beside it."""
    x = tree(
        {
            **{at + path: text for path, text in REGISTRY_OF_AN_ORG.items()},
            "app/.github/workflows/ci.yml": "jobs:\n  a:\n    uses: base/hub/.github/workflows/ci.yml@v2\n",
            "theirs/README.md": "# not ours, and not read",
        },
        name="",
    )
    by = Index(x.model).by_id
    assert x.used == ["fleet"] and x.model.name == "org fleet"
    assert (by["hub"].name, by["hub"].properties["repo"]) == (".github", "org/.github")
    assert (by["app"].external, by["theirs"].external, by["framework"].external) == (False, True, True)
    found = {(r.from_, r.to, r.label) for r in x.model.relations}
    assert ("hub", "framework", "framework") in found
    # Only beside the clones is there code to say what a repository uses.
    assert (("app", "framework", "shared CI") in found) == bool(at)
    assert x.folders == ({".github": "hub", "app": "app"} if at else {".": "hub"})
    assert x.unread == ([] if at else ["app"])


def test_a_list_of_projects_is_not_a_fleet():
    rows = REGISTRY_OF_AN_ORG["_data/projects.yml"]
    for settings in ("", "hub: x", "hub: {owners: [org]}", "hub: ["):
        x = tree({"_data/projects.yml": rows, "_data/fleet.yml": settings, "_config.yml": "title: A site\n"})
        assert "fleet" not in x.used


def test_nothing_to_read_is_an_empty_model():
    x = tree({"README.md": "# hi"})
    assert x.model.elements == [] and x.used == []


def test_a_folder_is_read_without_leaving_it(tmp_path):
    outside = tmp_path / "outside.yml"
    outside.write_text("services: {stolen: {image: x}}")
    root = tmp_path / "root"
    (root / "sub" / ".git").mkdir(parents=True)
    (root / "sub" / "compose.yml").write_text("services: {nested: {image: x}}")
    (root / "docker-compose.yml").symlink_to(outside)
    t = SourceTree(root=root)
    assert t.read("../outside.yml") == ""
    assert t.read("docker-compose.yml") == ""
    assert t.paths() == ["docker-compose.yml"]


K8S = "apiVersion: apps/v1\nkind: Deployment\nmetadata: {name: api}\nspec:\n  "
AWKWARD = {
    "a port that is a placeholder": {
        "a.yaml": K8S + "template: {spec: {containers: [{image: x, ports: [{containerPort: <port>}]}]}}\n"
    },
    "ports that are numbers": {"a.yaml": K8S + "template: {spec: {containers: [{image: x, ports: [80]}]}}\n"},
    "replicas from a variable": {"a.yaml": K8S + "replicas: ${N}\n"},
    "a workload without a spec": {"a.yaml": K8S.replace("spec:\n  ", "spec: todo\n")},
    "a very long name": {"a.yaml": K8S.replace("name: api", f"name: {'a' * 200}") + "replicas: 1\n"},
    "a service called by a number": {"a/compose.yml": "services: {1984: {image: x, depends_on: b}, b: {image: y}}"},
    "too many replicas": {"a/compose.yml": "services: {a: {image: x, deploy: {replicas: 5000}}}"},
    "a port that cannot be": {"a/compose.yml": "services: {a: {image: x, ports: ['99999:99999']}}"},
    "openapi paths in a list": {"openapi.json": '{"paths": [1]}'},
    "openapi with a text for info": {"openapi.json": '{"info": "x", "paths": {"/a": {"get": {}}}}'},
    "dependencies in a list": {"package.json": '{"dependencies": ["react"]}', "src/a.ts": "", "src/b.ts": ""},
    "two targets at once": {
        "p/__init__.py": "",
        "p/a.py": "from django.db import models\nclass A(models.Model):\n  a.b = models.TextField()\n",
    },
    "a trigger that is a number": {".github/workflows/a.yml": "on: 1\njobs: {}\n"},
    "a registry that is not YAML": {"_data/projects.yml": "{{{ submodule_path: x"},
}


@pytest.mark.parametrize("files", AWKWARD.values(), ids=AWKWARD.keys())
def test_one_odd_file_does_not_lose_the_rest(files):
    x = extract(SourceTree(files={**files, "docker-compose.yml": "services: {fine: {image: x}}"}), "demo")
    if "_data/projects.yml" in files:
        assert "not readable as YAML" in x.warnings[0]
    else:
        assert "fine" in Index(x.model).by_id


def test_a_file_that_is_read_in_part_is_named():
    x = tree({"openapi.json": '{"paths": [1]}'})
    assert x.warnings == ["openapi.json: read only in part, something in it has an unexpected shape (AttributeError)"]


def test_a_default_in_a_variable_is_the_value():
    x = tree({"compose.yml": "services: {a: {image: x, deploy: {replicas: '${N:-2}'}}}"})
    assert Index(x.model).by_id["a"].replicas == 2


def test_code_belongs_to_the_service_that_serves_it():
    x = tree(
        {
            "compose.yml": """
                services:
                  migrate: {build: ., command: migrate}
                  worker: {build: .}
                  admin: {build: ., profiles: [tools], ports: ["9000:9000"]}
                  shell: {build: .}
                  app: {build: ., ports: ["8000:8000"]}
            """,
            "requirements.txt": "django",
            "shop/__init__.py": "",
            "shop/orders.py": "",
        }
    )
    by = Index(x.model).by_id
    assert by["app-orders"].parent == "app" and by["app"].technology == "Python, Django"


def test_fixtures_and_examples_are_not_the_system():
    other = "services: {%s: {image: x}}"
    x = tree(
        {
            "compose.yml": other % "ours",
            "src/test/fixtures/site/compose.yml": other % "fixture",
            "examples/compose.yml": other % "example",
            "examples/main.tf": 'resource "aws_db_instance" "example_db" {}',
        }
    )
    assert {e.id for e in x.model.elements} == {"demo", "ours"}


def test_a_graph_database_next_to_the_sql_one_does_not_hide_it():
    x = tree(
        {
            "compose.yml": """
                services:
                  api: {build: ., ports: ["1:1"], depends_on: [graph, db]}
                  graph: {image: "neo4j:5"}
                  db: {image: "postgres:18"}
            """,
            "schema.sql": "CREATE TABLE users (id int PRIMARY KEY);",
        }
    )
    assert x.model.entities[0].store == "db"


def test_a_place_and_a_service_can_share_a_name():
    x = tree(
        {
            "compose.yml": "services: {app: {image: x}}",
            "main.tf": 'resource "aws_vpc" "app" {}\nresource "aws_ecs_service" "web" { network = aws_vpc.app.id }',
        }
    )
    by = Index(x.model).by_id
    assert (by["app"].kind, by["app-node"].kind, by["web"].runs_on) == ("container", "node", ["app-node"])
