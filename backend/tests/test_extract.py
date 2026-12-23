import textwrap

import pytest

from archstudio.extract import extract
from archstudio.extract.common import SourceTree, from_image, safe_env
from archstudio.model import Index


def read(only=None, **files):
    clean = {k.replace("__", "/").replace("_dot_", "."): textwrap.dedent(v) for k, v in files.items()}
    return extract(SourceTree(files=clean), "demo", only)


def tree(files):
    return extract(SourceTree(files={k: textwrap.dedent(v) for k, v in files.items()}), "demo")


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
            "projects/site/_config.yml": 'remote_theme             : "o/theme"\n',
            "projects/site/.github/workflows/ci.yml": "jobs:\n  a:\n    uses: bamr87/bamr87/.github/workflows/ci.yml@v2\n",
        }
    )
    assert {(r.from_, r.to, r.label) for r in x.model.relations} == {
        ("site", "theme", "theme"),
        ("site", "hub", "shared CI"),
    }
    assert x.unread == ["theme"] and "1 of 2 repos" in x.warnings[0]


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
