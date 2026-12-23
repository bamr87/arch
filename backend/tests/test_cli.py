import json

import pytest
from conftest import REFERENCE, REPO
from typer.testing import CliRunner

from archstudio.cli import app
from archstudio.store import loads

SHOP = str(REFERENCE / "web-app.arch.yml")


def run(*args: str, input: str | None = None):
    return CliRunner().invoke(app, list(args), input=input)


def test_extract_generate_check_drift(tmp_path):
    code = tmp_path / "code"
    code.mkdir()
    (code / "compose.yml").write_text("services: {api: {image: x}, db: {image: 'postgres:18'}}")
    model = tmp_path / "m.arch.yml"
    assert run("extract", str(code), "-o", str(model), "--name", "Demo").exit_code == 0
    assert run("extract", str(code), "-o", str(model)).exit_code == 2
    assert run("drift", str(model), str(code)).exit_code == 0
    (code / "compose.yml").write_text("services: {api: {image: x}, cache: {image: 'redis:8'}}")
    r = run("drift", str(model), str(code), "--json")
    assert r.exit_code == 1 and {d["id"] for d in json.loads(r.stdout)} == {"cache", "db"}


def test_generate_check_mode(tmp_path):
    out = str(tmp_path / "out")
    assert run("generate", SHOP, "svg", "-o", out, "--check").exit_code == 1
    assert run("generate", SHOP, "svg", "-o", out).exit_code == 0
    assert run("generate", SHOP, "svg", "-o", out, "--check").exit_code == 0


def test_exit_codes(tmp_path):
    assert run("check", SHOP, "--strict").exit_code == 0
    leaky = "schema: arch-model/v1\nname: T\nelements: [{id: a, kind: container, name: A, env: {API_KEY: abc}}]\n"
    assert run("check", "-", input=leaky).exit_code == 1
    r = run("check", "-", input="name: 3")
    assert r.exit_code == 2 and "schema" not in r.stdout
    assert run("generate", SHOP, "nope").exit_code == 2
    assert run("check", str(tmp_path / "gone.yml")).exit_code == 2


def test_format_is_stable(tmp_path):
    f = tmp_path / "a.arch.yml"
    f.write_text("# note\n" + (REFERENCE / "web-app.arch.yml").read_text())
    before = loads(f.read_text())
    assert run("format", "--check", str(f)).exit_code == 1
    assert run("format", str(f)).exit_code == 0
    assert run("format", "--check", str(f)).exit_code == 0
    once = f.read_text()
    run("format", str(f))
    assert f.read_text() == once and once.startswith("# note") and loads(once) == before


@pytest.mark.parametrize("path", sorted((REPO / "models").glob("*.arch.yml")), ids=lambda p: p.name.split(".")[0])
def test_committed_models_are_valid(path):
    loads(path.read_text())
