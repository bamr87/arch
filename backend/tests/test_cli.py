import json

import pytest
from conftest import REFERENCE, REPO
from typer.testing import CliRunner

from archstudio.cli import app
from archstudio.store import dumps, loads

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


def test_edit_changes_a_file_and_keeps_its_comments(tmp_path):
    f = tmp_path / "a.arch.yml"
    f.write_text("# note\n" + (REFERENCE / "web-app.arch.yml").read_text())
    before = f.read_text()
    edits = json.dumps([{"op": "rename", "section": "elements", "id": "api", "to": "orders-api"}])
    r = run("edit", str(f), "--dry-run", input=edits)
    assert r.exit_code == 0 and "orders-api" in r.stdout and f.read_text() == before
    assert run("edit", str(f), input=edits).exit_code == 0
    assert f.read_text().startswith("# note") and "orders-api" in f.read_text()
    assert run("edit", str(f), input=edits).exit_code == 2, "there is no api any more"
    assert run("edit", str(f), input='[{"op": "explode"}]').exit_code == 2
    assert run("edit", str(f), str(tmp_path / "gone.json")).exit_code == 2


def test_drift_can_take_the_codes_side(tmp_path):
    code = tmp_path / "code"
    code.mkdir()
    (code / "compose.yml").write_text("services: {api: {image: x}}")
    model = tmp_path / "m.arch.yml"
    run("extract", str(code), "-o", str(model))
    (code / "compose.yml").write_text(
        "services: {api: {image: y, depends_on: [cache]}, cache: {image: 'redis:8'}, db: {image: 'postgres:18'}}"
    )
    assert run("drift", str(model), str(code)).exit_code == 1
    assert run("drift", str(model), str(code), "--take").exit_code == 0
    assert run("drift", str(model), str(code)).exit_code == 0
    after = loads(model.read_text())
    assert {(r.from_, r.to) for r in after.relations} == {("api", "cache")}


def test_many_models_at_once(tmp_path):
    waiting = tmp_path / "a.arch.yml"
    waiting.write_text("schema: arch-model/v1\nname: A\ndecisions:\n  - {id: move, title: Move it}\n")
    bad = tmp_path / "b.arch.yml"
    bad.write_text(
        "schema: arch-model/v1\nname: B\nelements:\n"
        "  - {id: db, kind: container, type: database, name: db, zone: public, description: Holds it.}\n"
    )
    r = run("check", str(waiting), str(bad))
    assert r.exit_code == 1 and "a.arch.yml: 0 error" in r.output and "b.arch.yml: 1 error" in r.output
    assert set(json.loads(run("check", str(waiting), str(bad), "--json").stdout)) == {str(waiting), str(bad)}
    assert "a/move\n  Move it\n1 proposed" in run("proposals", str(waiting), str(bad)).output


def test_populate_makes_and_compares_designs(tmp_path):
    hub = tmp_path / "hub"
    (hub / "_data").mkdir(parents=True)
    (hub / "_data/projects.yml").write_text(
        "- {name: a, submodule_path: projects/a, repo_url: 'https://github.com/o/a'}\n"
    )
    (hub / "projects/a").mkdir(parents=True)
    (hub / "projects/a/compose.yml").write_text("services: {api: {image: x}}")
    fleet = tmp_path / "models" / "fleet.arch.yml"
    fleet.parent.mkdir()
    assert run("extract", str(hub), "-o", str(fleet)).exit_code == 0
    assert run("populate", str(fleet), str(hub), "--dry-run").exit_code == 1
    assert "made      a" in run("populate", str(fleet), str(hub)).output
    assert run("populate", str(fleet), str(hub), "--system", "a").exit_code == 0
    assert run("populate", str(fleet), str(hub), "--system", "zz").exit_code == 2


def test_a_site_a_brief_and_an_answer_from_a_folder(tmp_path):
    code = tmp_path / "till"
    (code / "docs").mkdir(parents=True)
    (code / "README.md").write_text("# Till\n\nTakes money.\n")
    (code / "docs" / "shop.arch.yml").write_text((REFERENCE / "web-app.arch.yml").read_text())
    out = tmp_path / "site"
    r = run(
        "site",
        str(code),
        "-o",
        str(out),
        "--url",
        "https://acme.test/till/",
        "--repo",
        "acme/till",
        "--date",
        "2026-01-01",
    )
    assert r.exit_code == 0 and "pages" in r.stderr, r.output
    assert (out / "assets" / "plex-sans.woff2").read_bytes().startswith(b"wOF2")
    assert "https://github.com/acme/till" in (out / "index.html").read_text()
    again = run("site", str(code), "-o", str(tmp_path / "b"), "--before", str(out))
    assert again.exit_code == 0
    assert json.loads((tmp_path / "b/api/v1/changes.json").read_text())["published"] == []
    assert run("site", str(tmp_path / "nope")).exit_code == 2
    assert "## Governance" in run("brief", str(code)).stdout
    assert json.loads(run("brief", str(code), "--json").stdout)["technical"]
    assert run("look-up", "doc:README.md", str(code)).stdout.endswith("Takes money.\n\n")
    assert run("look-up", "zebra", str(code)).exit_code == 1


def test_a_pipeline_stops_a_change_that_nothing_explains(tmp_path):
    before, after = tmp_path / "a.arch.yml", tmp_path / "b.arch.yml"
    text = (REFERENCE / "web-app.arch.yml").read_text()
    model = loads(text)
    model.operations.pop(0)
    before.write_text(text)
    after.write_text(dumps(model))
    assert run("changes", str(before), str(after)).exit_code == 0
    assert run("changes", str(before), str(after), "--require-decisions").exit_code == 1
    assert run("changes", str(before), str(before), "--require-decisions").exit_code == 0
    assert json.loads(run("changes", "-", str(after), "--json", input=text).stdout)["unexplained"]


def test_two_versions_of_a_repository_are_compared_whatever_their_folders_are_called(tmp_path, monkeypatch):
    text = (REFERENCE / "web-app.arch.yml").read_text()
    model = loads(text)
    model.operations.pop(0)
    for folder, content in (("base", text), ("head", dumps(model))):
        (tmp_path / folder / "docs").mkdir(parents=True)
        (tmp_path / folder / "docs" / "till.arch.yml").write_text(content)
        (tmp_path / folder / "docs" / "other.arch.yml").write_text(text)
    old, new = str(tmp_path / "base"), str(tmp_path / "head")
    r = run("changes", old, new)
    assert r.exit_code == 0 and "docs/till.arch.yml" in r.stdout and "docs/other.arch.yml" not in r.stdout
    assert run("changes", old, old).stdout == "No design changes.\n"
    # Two designs, and neither has the name of the folder: a check that cannot tell must not pass.
    assert run("changes", old, new, "--require-decisions").exit_code == 2
    monkeypatch.setenv("GITHUB_REPOSITORY", "acme/till")
    assert run("changes", old, new, "--require-decisions").exit_code == 1
    monkeypatch.setenv("GITHUB_REPOSITORY", "acme/other")
    assert run("changes", old, new, "--require-decisions").exit_code == 0
    (tmp_path / "base" / "docs" / "till.arch.yml").unlink()
    assert "docs/till.arch.yml is new" in run("changes", old, new).stdout
