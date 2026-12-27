import ast
import json
import sqlite3
import subprocess
import sys
from xml.etree import ElementTree

import pytest
from conftest import REFERENCE, REPO
from jsonschema import Draft202012Validator
from ruamel.yaml import YAML

from archstudio.extract import extract
from archstudio.extract.common import SourceTree
from archstudio.generate import GENERATORS, CannotGenerate, diagrams, generate
from archstudio.model import Model, Relation, json_schema
from archstudio.store import loads

MODELS = sorted(REFERENCE.glob("*.arch.yml"))


def files(model: Model, id: str, **options) -> dict[str, str]:
    return {f.path: f.content for f in generate(model, id, options)}


@pytest.mark.parametrize("id", GENERATORS)
@pytest.mark.parametrize("path", MODELS, ids=lambda p: p.name.split(".")[0])
def test_every_generator_on_every_reference(path, id):
    model = loads(path.read_text())
    try:
        first = files(model, id)
    except CannotGenerate as e:
        assert "needs" in str(e)
        return
    assert first and first == files(model, id), "the same model gives the same files"
    for f in generate(model, id):
        assert not f.path.startswith(("/", ".."))
        assert f.content.endswith("\n") or f.data or f.path == ".nojekyll", f.path


def test_unknown_options_are_refused(shop: Model):
    for id, options in (("sql", {"dialect": "oracle"}), ("svg", {"view": "nope"}), ("d2", {"x": "y"}), ("nope", {})):
        with pytest.raises(CannotGenerate):
            generate(shop, id, options)


def test_svg_is_well_formed_and_escapes(shop: Model):
    shop.elements[2].name = "<script>&"
    for content in files(shop, "svg").values():
        ElementTree.fromstring(content)
        assert "<script" not in content


def test_svg_uses_the_colours_of_the_studio():
    css = (REPO / "frontend" / "src" / "theme.css").read_text()
    light, dark = css.split("data-theme='dark'", 1)[0], css.split("data-theme='dark'", 1)[1].split("@media", 1)[0]
    names = {
        "bg": "fleet-color-bg",
        "panel": "fleet-color-bg-elevated",
        "ink": "fleet-color-ink",
        "dim": "fleet-color-ink-muted",
    }
    names |= {"line": "fleet-color-secondary", "group": "arch-tone-place"}
    for palette, text in ((diagrams.LIGHT, light), (diagrams.DARK, dark)):
        for key, value in palette.items():
            assert f"--{names.get(key, f'arch-tone-{key}')}: {value};" in text, key


def test_sql_runs(shop: Model):
    db = sqlite3.connect(":memory:")
    db.executescript(files(shop, "sql", dialect="sqlite")["db.sql"])
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert names == {"customers", "products", "orders", "order_lines"}


def test_sql_with_a_foreign_key_cycle(shop: Model):
    shop.entities[0].fields[1].ref = "orders.id"
    text = files(shop, "sql")["db.sql"]
    assert text.count("CREATE TABLE") == 4 and "ALTER TABLE" in text


def test_the_generated_service_passes_its_own_tests(shop: Model, tmp_path):
    for path, content in files(shop, "fastapi").items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        if path.endswith(".py"):
            ast.parse(content)
    run = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=tmp_path / "api", capture_output=True, text=True)
    assert run.returncode == 0, run.stdout


def test_openapi_round_trip(shop: Model):
    document = files(shop, "openapi")["api.openapi.json"]
    x = extract(SourceTree(files={"openapi.json": document}), "back")
    want = {(o.method, o.path, o.many) for o in shop.operations}
    assert {(o.method, o.path, o.many) for o in x.model.operations} == want


def test_compose_round_trip(shop: Model):
    out = files(shop, "compose")
    x = extract(SourceTree(files={"docker-compose.yml": out["docker-compose.yml"]}), "back")
    kinds = {e.id: e.type for e in x.model.elements if e.kind == "container"}
    assert kinds == {"web": "webapp", "api": "service", "worker": "worker", "db": "database", "jobs": "queue"}
    text = YAML(typ="safe").load(out["docker-compose.yml"])
    assert all(p.startswith("127.0.0.1:") for s in text["services"].values() for p in s.get("ports", []))
    assert "ports" not in text["services"]["db"]
    assert "DB_PASSWORD=" in out[".env.example"]


def test_compose_leaves_out_the_edge_that_closes_a_cycle(shop: Model):
    shop.relations.append(Relation.model_validate({"from": "api", "to": "web", "kind": "calls"}))
    services = YAML(typ="safe").load(files(shop, "compose")["docker-compose.yml"])["services"]
    assert not ("api" in services["web"].get("depends_on", []) and "web" in services["api"].get("depends_on", []))


def test_no_secret_value_is_ever_written(shop: Model):
    for id in ("compose", "kubernetes", "tofu"):
        text = "".join(files(shop, id).values())
        assert "DATABASE_PASSWORD" in text
        assert 'password = "' not in text


def test_kubernetes_round_trip(shop: Model):
    out = {f"k8s/{k}": v for k, v in files(shop, "kubernetes").items()}
    x = extract(SourceTree(files=out), "back")
    assert {e.id: e.replicas for e in x.model.elements if e.kind == "container"} == {
        "web": 2,
        "api": 2,
        "worker": 2,
        "db": 1,
        "jobs": 1,
    }


@pytest.mark.parametrize("cloud", ["aws", "gcp", "azure"])
def test_tofu_has_the_same_variables_everywhere(shop: Model, cloud: str):
    out = files(shop, "tofu", cloud=cloud)
    assert set(out) == {f"infra/{cloud}/{n}" for n in ("versions.tf", "variables.tf", "main.tf", "README.md")}
    names = [w.split('"')[1] for w in out[f"infra/{cloud}/variables.tf"].splitlines() if w.startswith("variable ")]
    assert names == ["project", "env", "source_repo", "region", "images"]
    x = extract(SourceTree(files=out), "back")
    assert {"database", "queue"} <= {e.type for e in x.model.elements}


def test_mermaid_round_trip(shop: Model):
    x = extract(SourceTree(files={"a.mmd": files(shop, "mermaid", view="containers")["containers.mmd"]}), "back")
    assert len(x.model.relations) == len({(r.from_, r.to) for r in shop.relations})


def test_arc42_has_all_twelve_sections(shop: Model):
    out = files(shop, "arc42")
    text = out["ARCHITECTURE.md"]
    assert [line for line in text.splitlines() if line.startswith("## ")][-1] == "## 12. Glossary"
    assert text.count("\n## ") == 12
    assert "adr/0001-one-service.md" in out


@pytest.mark.parametrize("path", MODELS, ids=lambda p: p.name.split(".")[0])
def test_the_schema_accepts_the_references(path):
    schema = json_schema()
    Draft202012Validator.check_schema(schema)
    document = YAML(typ="safe").load(path.read_text())
    assert list(Draft202012Validator(schema).iter_errors(json.loads(json.dumps(document)))) == []


def test_the_entity_diagram_can_be_drawn_around_one(shop: Model):
    whole = files(shop, "mermaid")["entities.mmd"]
    ids = [e.id for e in shop.entities]
    assert all(f"n_{id}" in whole for id in ids)
    lonely = shop.model_copy(deep=True)
    lonely.entities.append(lonely.entities[0].model_copy(update={"id": "alone", "name": "Alone"}, deep=True))
    assert files(lonely, "mermaid", entity="alone")["entities.mmd"].count("{\n") == 1
    child = next(e for e in shop.entities if any(f.ref for f in e.fields))
    parent = next(f.ref for f in child.fields if f.ref).split(".")[0]
    for around in (child.id, parent):
        near = files(lonely, "mermaid", entity=around)["entities.mmd"]
        assert f"n_{child.id}" in near and f"n_{parent}" in near and "n_alone" not in near
    with pytest.raises(CannotGenerate, match="no entity"):
        files(shop, "mermaid", entity="gone")
