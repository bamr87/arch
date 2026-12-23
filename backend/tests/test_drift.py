from archstudio.drift import compare, drift
from archstudio.extract import extract
from archstudio.extract.common import SourceTree
from archstudio.model import Model

FILES = {"docker-compose.yml": "services:\n  api: {image: acme/api, depends_on: [db]}\n  db: {image: 'postgres:18'}\n"}


def test_an_extracted_model_has_no_drift():
    m = extract(SourceTree(files=FILES), "demo").model
    assert drift(m, SourceTree(files=FILES)).differences == []


def test_what_drift_reports():
    m = extract(SourceTree(files=FILES), "demo").model
    later = {
        "docker-compose.yml": FILES["docker-compose.yml"]
        .replace("db: {image: 'postgres:18'}", "cache: {image: 'redis:8'}")
        .replace("[db]", "[cache]")
    }
    found = {(d.what, d.change, d.id) for d in drift(m, SourceTree(files=later)).differences}
    assert found == {("element", "undocumented", "cache"), ("element", "missing", "db")}


def test_hand_written_parts_are_not_drift(shop: Model):
    code = Model(name="empty")
    assert compare(shop, code) == []


def test_a_renamed_element_is_the_same_element():
    m = extract(SourceTree(files=FILES), "demo").model
    api = next(e for e in m.elements if e.id == "api")
    api.id, api.name = "orders-service", "API"
    for r in m.relations:
        r.from_ = "orders-service"
    assert drift(m, SourceTree(files=FILES)).differences == []


def test_planned_work_is_not_missing():
    m = extract(SourceTree(files=FILES), "demo").model
    m.elements.append(m.elements[1].model_copy(update={"id": "next", "name": "Next", "status": "planned"}))
    assert drift(m, SourceTree(files=FILES)).differences == []


def test_a_fleet_without_its_submodules_says_so_and_accuses_nobody():
    row = '- {name: %s, slug: %s, submodule_path: projects/%s, repo_url: "https://github.com/o/%s"}\n'
    names = ("site", "theme")
    registry = "".join(row.replace("%s", n) for n in names)
    config = {"projects/site/_config.yml": "remote_theme: o/theme\n", "projects/theme/README.md": "x"}
    design = extract(SourceTree(files={"_data/projects.yml": registry, **config})).model
    assert drift(design, SourceTree(files={"_data/projects.yml": registry, **config})).differences == []

    bare = drift(design, SourceTree(files={"_data/projects.yml": registry}))
    assert bare.differences == [] and "2 of 2 repos" in bare.warnings[0]

    retired = drift(design, SourceTree(files={"_data/projects.yml": row.replace("%s", "site"), **config}))
    assert {(d.change, d.id) for d in retired.differences} == {("missing", "theme")}
