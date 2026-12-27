from archstudio.drift import adopt, compare, drift, matches
from archstudio.extract import extract
from archstudio.extract.common import SourceTree
from archstudio.model import Element, Model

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


CODE = {
    "docker-compose.yml": """
services:
  api: {build: ./api, ports: ["9000:9000"], depends_on: [db]}
  cache: {image: "redis:8"}
  db: {image: "postgres:18"}
""",
    "api/requirements.txt": "fastapi",
    "api/app/__init__.py": "",
    "api/app/main.py": "from . import store\n@app.get('/things')\ndef things(): ...\n",
    "api/app/store.py": "class Thing(Base):\n    __tablename__ = 'x'\n    id: Mapped[int] = mapped_column(primary_key=True)\n",
}


def settle(design: Model, files: dict[str, str], pick=lambda d: True) -> Model:
    for _ in range(4):
        d = drift(design, SourceTree(files=files))
        if not (chosen := [x for x in d.differences if pick(x)]):
            break
        design = adopt(design, d.found, chosen)
    return design


def test_every_difference_can_be_taken_from_the_code():
    design = extract(SourceTree(files=CODE), "demo").model
    whole = design.model_copy(deep=True)
    # The design knows the service under a nicer name, and is behind in every way that drift reports.
    api = next(e for e in design.elements if e.id == "api")
    api.port, api.technology = 80, "Go"
    design.elements = [e for e in design.elements if e.id != "cache"]
    design.relations = [r for r in design.relations if (r.from_, r.to) != ("api", "db")]
    design.entities[0].id = design.entities[0].name = "old"
    design.operations[0].path = "/old"
    d = drift(design, SourceTree(files=CODE))
    assert {(x.what, x.change) for x in d.differences} == {
        ("element", "undocumented"), ("element", "changed"), ("relation", "undocumented"),
        ("entity", "undocumented"), ("entity", "missing"), ("operation", "undocumented"), ("operation", "missing"),
    }  # fmt: skip
    after = settle(design, CODE)
    assert drift(after, SourceTree(files=CODE)).differences == []
    assert {e.id for e in after.elements} == {e.id for e in whole.elements}


def test_taking_one_difference_leaves_the_others():
    design = extract(SourceTree(files=CODE), "demo").model
    api = next(e for e in design.elements if e.id == "api")
    api.port, api.technology = 80, "Go"
    after = settle(design, CODE, lambda d: d.field == "port")
    api = next(e for e in after.elements if e.id == "api")
    assert (api.port, api.technology) == (9000, "Go")


def test_what_is_taken_lands_on_the_renamed_element():
    design = extract(SourceTree(files=CODE), "demo").model
    for e in design.elements:
        e.id = "orders" if e.id == "api" else e.id
        e.parent = "orders" if e.parent == "api" else e.parent
        e.name = "API" if e.id == "orders" else e.name
    design.relations, design.operations, design.views = [], [], []
    after = settle(design, CODE)
    assert ("orders", "db") in {(r.from_, r.to) for r in after.relations}


def test_a_relation_that_left_the_code_leaves_the_design():
    design = extract(SourceTree(files=CODE), "demo").model
    less = {**CODE, "docker-compose.yml": CODE["docker-compose.yml"].replace(", depends_on: [db]", "")}
    after = settle(design, less)
    assert ("api", "db") not in {(r.from_, r.to) for r in after.relations}


def test_a_name_counts_only_where_it_belongs():
    kernel = Element(id="kernel", kind="container", type="service", name="kernel", source="k")
    shell = Element(id="shell", kind="container", type="service", name="shell", source="s")
    config = Element(id="config", kind="component", type="module", name="config", technology="Go", parent="kernel")
    design = Model(name="demo", elements=[kernel, shell, config])
    theirs = config.model_copy(update={"id": "shell-config", "parent": "shell", "technology": "Rust"})
    code = Model(name="demo", elements=[kernel, shell, config, theirs])
    assert matches(design, code) == {"kernel": "kernel", "shell": "shell", "config": "config", "shell-config": None}


def test_a_database_with_the_name_of_the_system_is_not_the_system():
    system = Element(id="shop", kind="system", type="system", name="shop")
    store = Element(
        id="shop", kind="container", type="database", name="shop", source="wrangler.toml", parent="shop-system"
    )
    code = Model(name="shop", elements=[system.model_copy(update={"id": "shop-system"}), store])
    design = Model(name="shop", elements=[system])
    assert matches(design, code) == {"shop-system": "shop", "shop": None}
    taken = adopt(design, code, compare(design, code))
    assert [(e.id, e.type, e.parent) for e in taken.elements] == [
        ("shop", "system", None),
        ("shop-database", "database", "shop"),
    ]
    # And it stays the same one after a person calls it something nicer.
    taken.elements[1].name = "Orders"
    assert compare(taken, code) == []


def test_the_role_of_a_program_is_for_a_person_to_say():
    m = extract(SourceTree(files=FILES), "demo").model
    by = {e.id: e for e in m.elements}
    by["api"].type = "gateway"
    assert drift(m, SourceTree(files=FILES)).differences == []
    by["db"].type = "cache"
    assert [d.field for d in drift(m, SourceTree(files=FILES)).differences] == ["type"]
