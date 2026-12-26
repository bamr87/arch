"""Sites, Go, Rust, Kotlin, Godot and firmware, and what kind of thing a package is."""

import textwrap

import pytest

from archstudio.extract import SourceTree, extract
from archstudio.model import Index


def read(files, name="demo"):
    return extract(SourceTree(files={k: textwrap.dedent(v) for k, v in files.items()}), name)


def links(x):
    return {(r.from_, r.to, r.kind) for r in x.model.relations}


JEKYLL = """
    title: The Shop
    description: >-
      Books,
      and more.
    url: "https://shop.example"
    remote_theme: o/theme@v2  # {{ site.x }} is fine here
    collections: {posts: {output: true}, ideas: {output: true}}
"""


def test_a_jekyll_site_has_its_theme_and_collections():
    x = read({"_config.yml": JEKYLL, "index.md": "", "_posts/a.md": "", "docs/settings/_config.yml": JEKYLL})
    by = Index(x.model).by_id
    assert (by["site"].name, by["site"].type, by["site"].technology) == ("The Shop", "webapp", "Jekyll")
    assert (by["site"].description, by["site"].url) == ("Books, and more.", "https://shop.example")
    assert by["site-posts"].parent == "site" and "site-ideas" not in by
    assert links(x) == {("site", "o-theme", "depends")} and by["o-theme"].external
    assert x.warnings == []


def test_the_container_that_mounts_a_site_is_the_site():
    compose = """
        services:
          jekyll: {image: "ruby:3.4", working_dir: /site, volumes: [".:/site", "gems:/gems"], ports: ["4000:4000"]}
          db: {image: "postgres:18", volumes: ["./db:/docker-entrypoint-initdb.d"]}
    """
    x = read({"_config.yml": JEKYLL, "Gemfile": "", "docker-compose.yml": compose})
    by = Index(x.model).by_id
    assert "site" not in by and (by["jekyll"].type, by["jekyll"].port) == ("webapp", 4000)


def test_mkdocs():
    config = "site_name: Handbook\nsite_url: https://h.example/\nx: !!python/name:material.y\n"
    by = Index(read({"mkdocs.yml": config}).model).by_id
    assert (by["site"].name, by["site"].technology, by["site"].url) == ("Handbook", "MkDocs", "https://h.example/")


def test_go():
    x = read(
        {
            "go.mod": "module github.com/o/id/v2\n",
            "main.go": """\
                // Command id signs people in. It is small.
                package main
                import ("net/http"; "github.com/o/id/v2/internal/store")
                func main() { m.HandleFunc("POST /login", f); m.HandleFunc("/healthz", f); http.ListenAndServe(":80", m) }
            """,
            "internal/store/store.go": 'package store\nimport "github.com/o/id/v2/internal/keys"\n',
            "internal/keys/keys.go": "// Package keys rotates them.\npackage keys\n",
            "main_test.go": 'package main\nfunc x() { m.HandleFunc("/only-in-tests", f) }\n',
        }
    )
    by = Index(x.model).by_id
    assert (by["id"].type, by["id"].description) == ("service", "Command id signs people in")
    assert by["id-keys"].description == "Package keys rotates them."
    assert links(x) == {("id-store", "id-keys", "depends")}
    assert {(o.method, o.path) for o in x.model.operations} == {("POST", "/login"), ("GET", "/healthz")}


def test_rust():
    x = read(
        {
            "cli/Cargo.toml": '[package]\nname = "tool"\ndescription = "Does it."\n[dependencies]\ncore = {path = "../core"}\n',
            "cli/src/main.rs": "fn main() {}",
            "core/Cargo.toml": '[package]\nname = "my-core"\n',
            "core/src/lib.rs": "mod store; mod log;",
            "core/src/store.rs": "//! Keeps things.\nuse crate::log::Entry;",
            "core/src/log.rs": "",
            "api/Cargo.toml": '[package]\nname = "api"\n[dependencies]\naxum = "1"\n',
            "broken/Cargo.toml": "[package",
        }
    )
    by = Index(x.model).by_id
    assert {k: by[k].type for k in ("tool", "my-core", "api")} == {
        "tool": "cli",
        "my-core": "library",
        "api": "service",
    }
    assert by["my-core-store"].description == "Keeps things."
    assert links(x) == {("tool", "my-core", "depends"), ("my-core-store", "my-core-log", "depends")}
    assert x.warnings == ["broken/Cargo.toml: not readable as TOML"]


def test_gradle():
    x = read(
        {
            "settings.gradle.kts": 'rootProject.name = "f"\ninclude(":shared", ":android:app")\n',
            "build.gradle.kts": "plugins {}",
            "shared/build.gradle.kts": 'kotlin("multiplatform")',
            "android/app/build.gradle.kts": 'id("com.android.application")\nimplementation(project(":shared"))',
        }
    )
    by = Index(x.model).by_id
    assert (by["shared"].type, by["app"].type) == ("library", "mobile")
    assert links(x) == {("app", "shared", "depends")}


def test_godot_games_share_an_addon():
    game = '[application]\nconfig/name="Leap"\nconfig/features=PackedStringArray("4.7", "Forward Plus")\n'
    x = read(
        {
            "framework/project.godot": 'config/name="Framework"',
            "framework/addons/kit/plugin.cfg": "",
            "games/leap/project.godot": game + 'Save="*res://addons/kit/save.gd"\n',
            "templates/blank/project.godot": game,
        }
    )
    by = Index(x.model).by_id
    assert (by["leap"].name, by["leap"].type, by["leap"].technology) == ("Leap", "desktop", "Godot 4.7")
    assert links(x) == {("leap", "framework", "depends")} and "blank" not in by


def test_firmware():
    by = Index(read({"firmware/platformio.ini": "[env:a]\nboard = esp32dev\nframework = arduino\n"}).model).by_id
    assert by["firmware"].technology == "C++, Arduino, esp32dev"


@pytest.mark.parametrize(
    ("files", "kind"),
    [
        ({"pyproject.toml": '[project]\nname="x"\n[project.scripts]\nx = "x:main"\n'}, "cli"),
        ({"x/__main__.py": ""}, "cli"),
        ({"pyproject.toml": '[project]\nname="x"\ndependencies=["fastapi"]\n[project.scripts]\nx="x:y"\n'}, "service"),
        ({"pyproject.toml": '[project]\nname="x"\n'}, "library"),
    ],
)
def test_what_a_python_package_is(files, kind):
    assert Index(read({"x/__init__.py": "", "x/a.py": "", **files}).model).by_id["x"].type == kind


@pytest.mark.parametrize(
    ("manifest", "kind"),
    [
        ('{"name": "x", "engines": {"vscode": "^1"}, "main": "a.js"}', "desktop"),
        ('{"name": "x", "bin": "a.js"}', "cli"),
        ('{"name": "x", "exports": "./a.js"}', "library"),
        ('{"name": "x", "dependencies": {"astro": "7"}}', "webapp"),
        ('{"name": "x"}', "service"),
    ],
)
def test_what_a_javascript_package_is(manifest, kind):
    assert Index(read({"package.json": manifest, "src/a.ts": ""}).model).by_id["x"].type == kind


def test_a_system_says_what_its_readme_says():
    readme = "# Demo\n\n[![ci](a)](b)\n\n> **Demo** sells [old books](x) to `people`.\n\nMore.\n"
    x = read({"README.md": readme, "go.mod": "module o/d\n", "main.go": "package main\n"})
    assert x.model.elements[0].description == "Demo sells old books to people."


def test_only_a_registry_of_submodules_is_a_landscape():
    x = read({"_data/projects.yml": "- {name: a, url: b}\n", "go.mod": "module o/d\n", "main.go": "package main\n"})
    assert x.used == ["go"]


def test_a_service_in_another_folder_is_another_service():
    x = read(
        {
            "docker-compose.yml": "services:\n  web: {build: ., depends_on: [db]}\n  db: {image: 'postgres:18'}\n",
            "docker-compose.dev.yml": "services:\n  web: {ports: ['8000:8000']}\n",
            "tools/stats/docker-compose.yml": "services:\n  web: {image: acme/stats, depends_on: [db]}\n"
            "  db: {image: 'clickhouse:25'}\n",
            ".devcontainer/docker-compose.yml": "services:\n  shell: {image: 'debian:13'}\n",
        }
    )
    by = Index(x.model).by_id
    assert {(e.id, e.image, e.port) for e in by.values() if e.kind == "container"} == {
        ("web", "", 8000),
        ("db", "postgres:18", None),
        ("stats-web", "acme/stats", None),
        ("stats-db", "clickhouse:25", None),
    }
    assert {(a, b) for a, b, _ in links(x)} == {("web", "db"), ("stats-web", "stats-db")}


def test_the_plain_compose_file_says_more_than_those_over_it():
    x = read(
        {
            "docker-compose.inbound.yml": "services:\n  mail: {image: acme/mail, ports: ['25:2525']}\n",
            "docker-compose.yml": "services:\n  mail: {image: acme/mail, ports: ['8025:8025']}\n",
        }
    )
    assert Index(x.model).by_id["mail"].port == 8025


def test_podman_units():
    x = read(
        {
            "infra/api.container": """
                [Unit]
                Description=The API
                Requires=store.service
                [Container]
                Image=ghcr.io/acme/api:1@sha256:00
                PublishPort=127.0.0.1:8080:80/tcp
                Environment=API_TOKEN=abc123
            """,
            "infra/store.container": "[Container]\nImage=docker.io/library/redis:8\n",
        }
    )
    by = Index(x.model).by_id
    assert (by["api"].description, by["api"].image, by["api"].port) == ("The API", "ghcr.io/acme/api:1", 80)
    assert by["store"].type == "cache" and links(x) == {("api", "store", "uses")}
    assert "abc123" not in str(x.model.document())


def test_cloudflare_workers():
    x = read(
        {
            "relay/wrangler.toml": """
                name = "relay"
                [vars]
                LEVEL = "info"
                [[d1_databases]]
                binding = "DB"
                database_name = "events"
                [[kv_namespaces]]
                binding = "SEEN"
                id = "1"
            """,
            "relay/package.json": '{"name": "relay", "description": "Passes events on."}',
            "relay/src/index.js": "import {x} from './hooks.js'",
            "relay/src/hooks.js": "",
            "bad/wrangler.toml": "name =",
        }
    )
    by = Index(x.model).by_id
    assert (by["relay"].type, by["relay"].description) == ("function", "Passes events on.")
    assert (by["events"].type, by["seen"].type) == ("database", "cache")
    assert {("relay", "events", "uses"), ("relay", "seen", "uses")} <= links(x)
    assert x.warnings == ["bad/wrangler.toml: not readable as TOML"]


def test_prometheus_reads_what_it_watches():
    x = read(
        {
            "docker-compose.yml": "services:\n  api: {image: acme/api}\n  prometheus: {image: 'prom/prometheus:v3'}\n",
            "ops/prometheus.yml": "scrape_configs:\n- job_name: a\n  static_configs: [{targets: ['api:80', 'gone:1']}]\n",
        }
    )
    assert links(x) == {("prometheus", "api", "reads")}


def test_a_template_is_not_the_system():
    pod = "apiVersion: apps/v1\nkind: Deployment\nmetadata: {name: a}\nspec: {template: {spec: {containers: [{name: a, image: acme/a}]}}}\n"
    chart = {"chart/Chart.yaml": "name: shop\n", "chart/templates/a.yaml": pod}
    x = read({"skills/deploy/templates/docker-compose.yml": "services:\n  app: {image: acme/app}\n", **chart})
    assert "app" not in Index(x.model).by_id and "a" in Index(x.model).by_id


def test_django_apps_are_the_parts_of_a_project():
    x = read(
        {
            "docker-compose.yml": "services:\n  web: {build: .}\n",
            "src/manage.py": "import django",
            "src/base/__init__.py": "",
            "src/base/models.py": """
                from django.db import models
                class Dated(models.Model):
                    created = models.DateTimeField()
                    class Meta:
                        abstract = True
            """,
            "src/orders/__init__.py": '"""Orders and their lines."""',
            "src/orders/models.py": """
                from typing import TYPE_CHECKING
                from django.db import models
                from base.models import Dated
                if TYPE_CHECKING:
                    from mail import send
                class Order(Dated):
                    total = models.DecimalField()
            """,
            "src/mail/__init__.py": "",
            "src/mail/send.py": "import orders.models",
        }
    )
    parts = {e.name: e for e in x.model.elements if e.kind == "component"}
    assert set(parts) == {"base", "orders", "mail"} and {e.parent for e in parts.values()} == {"web"}
    assert parts["orders"].description == "Orders and their lines."
    named = {(a.split("-")[-1], b.split("-")[-1]) for a, b, _ in links(x)}
    assert named == {("orders", "base"), ("mail", "orders")}
    # The mixin is no table, and its field is in the table that takes it.
    assert [(e.id, [f.name for f in e.fields]) for e in x.model.entities] == [("order", ["id", "total", "created"])]


def test_only_what_a_project_needs_is_its_framework():
    manifest = """
        [project]
        name = "pipeline"
        description = "Feeds the Django app."
        dependencies = ["httpx"]
    """
    x = read({"pyproject.toml": manifest, "pipeline/__init__.py": "", "pipeline/a.py": ""})
    assert (Index(x.model).by_id["pipeline"].type, Index(x.model).by_id["pipeline"].technology) == ("library", "Python")


def test_folders_with_one_name_are_two_programs():
    x = read(
        {
            "tools/__init__.py": "",
            "tools/a.py": "",
            "apps/shop/tools/__init__.py": "",
            "apps/shop/tools/b.py": "",
        }
    )
    assert {e.id: e.source for e in x.model.elements if e.kind == "container"} == {
        "tools": "apps/shop/tools",
        "upload-tools": "tools",
    }


def test_a_package_in_the_image_of_the_same_name_is_that_program():
    x = read(
        {
            "docker-compose.yml": "services:\n  shop: {build: .}\n",
            "backend/pyproject.toml": '[project]\nname = "shop"\ndependencies = ["fastapi"]\n',
            "backend/shop/__init__.py": "",
            "backend/shop/app.py": "",
            "editor/package.json": '{"name": "shop", "engines": {"vscode": "*"}}',
            "editor/src/a/index.ts": "",
        }
    )
    found = {e.id: (e.type, e.technology) for e in x.model.elements if e.kind == "container"}
    assert found == {
        "shop": ("service", "Python, FastAPI"),
        "shop-editor": ("desktop", "TypeScript, VS Code extension"),
    }


def test_packages_of_one_repository():
    x = read(
        {
            "package.json": '{"name": "shop", "scripts": {"dev": "npm run dev --prefix app"}}',
            "app/package.json": '{"name": "shop", "dependencies": {"@shop/ui": "*", "react": "19"}}',
            "app/src/a/index.ts": "import type { B } from '../b'",
            "app/src/b/index.ts": "import { a } from '../a'",
            "ui/package.json": '{"name": "@shop/ui"}',
            "ui/src/button/index.ts": "",
        }
    )
    assert {e.id for e in x.model.elements if e.kind == "container"} == {"shop", "ui"}
    assert links(x) == {("shop", "ui", "depends"), ("shop-b", "shop-a", "depends")}


def test_the_code_says_what_is_stored_and_not_the_answers_of_an_api():
    api = "openapi: 3.1.0\npaths: {}\ncomponents: {schemas: {OrderPage: {type: object, properties: {n: {type: integer}}}}}\n"
    tables = {"db/schema.sql": "CREATE TABLE orders (id int PRIMARY KEY);"}
    assert [e.id for e in read({"openapi.yml": api}).model.entities] == ["orderpage"]
    assert [e.id for e in read({"openapi.yml": api, **tables}).model.entities] == ["orders"]
