"""A landscape and the designs of its systems."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from archstudio.app import create_app
from archstudio.config import REPO, Settings
from archstudio.landscape import populate
from archstudio.model import Index
from archstudio.publish import folders_of
from archstudio.store import Workspace, loads

REGISTRY = """
projects:
  - {name: shop, slug: shop, submodule_path: projects/shop, repo_url: "https://github.com/bamr87/shop", description: Sells.}
  - {name: Theme, slug: theme, submodule_path: projects/theme, repo_url: "https://github.com/bamr87/Theme"}
  - {name: gone, slug: gone, submodule_path: projects/gone, repo_url: "https://github.com/bamr87/gone"}
  - {name: sly, slug: sly, submodule_path: ../outside, repo_url: "https://github.com/bamr87/sly"}
"""
LANDSCAPE = """
schema: arch-model/v1
name: Fleet
owner: Platform
elements:
  - {id: shop, kind: system, type: system, name: shop, description: Sells books.}
  - {id: look, kind: system, type: system, name: Theme}
  - {id: gone, kind: system, type: system, name: gone}
  - {id: sly, kind: system, type: system, name: sly}
"""


@pytest.fixture
def fleet(tmp_path):
    root = tmp_path / "hub"
    for path, text in {
        "_data/projects.yml": REGISTRY,
        "projects/shop/_config.yml": "title: Shop\nremote_theme: bamr87/theme\n",
        "projects/shop/index.md": "# hi",
        "projects/shop/_data/projects.yml": "- {name: a page, submodule_path: x}",
        "projects/theme/go.mod": "module github.com/bamr87/theme\n",
        "projects/theme/main.go": "// Command theme paints.\npackage main\n",
    }.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    (root / "projects/gone").mkdir()
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "go.mod").write_text("module secret\n")
    space = Workspace(tmp_path / "models")
    space.create("fleet", loads(LANDSCAPE))
    return space, root


def states(rows):
    return {r.id: r.state for r in rows}


def test_each_system_gets_a_design_and_a_link_to_it(fleet):
    space, root = fleet
    assert states(populate(space, "fleet", root, dry_run=True))["shop"] == "missing"
    assert space.ids() == ["fleet"]
    # An empty folder and one outside the hub have nothing to read.
    assert states(populate(space, "fleet", root)) == {
        "shop": "made",
        "look": "made",
        "gone": "no code",
        "sly": "no code",
    }
    links = {e.id: e.design for e in space.read("fleet")[0].elements}
    assert links == {"shop": "shop", "look": "look", "gone": None, "sly": None}
    shop = space.read("shop")[0]
    by = Index(shop).by_id
    assert (shop.owner, shop.description, by["shop"].description) == ("Platform", "Sells books.", "Sells books.")
    assert by["site"].type == "webapp" and by["bamr87-theme"].design == "look"


def test_what_is_there_is_compared_and_changed_only_on_request(fleet):
    space, root = fleet
    populate(space, "fleet", root)
    assert states(populate(space, "fleet", root))["look"] == "current"
    (root / "projects/theme/brush").mkdir()
    (root / "projects/theme/brush/Cargo.toml").write_text('[package]\nname = "painter"\n')
    (row,) = populate(space, "fleet", root, systems=["look"])
    assert (row.state, row.differences) == ("differs", 1)
    assert states(populate(space, "fleet", root, systems=["look"], take=True)) == {"look": "updated"}
    assert "painter" in space.text("look")
    with pytest.raises(ValueError, match="nowhere"):
        populate(space, "fleet", root, systems=["nowhere"])


def test_the_designs_of_a_landscape_over_the_api(fleet):
    space, root = fleet
    settings = {"models_dir": space.root, "library_dir": root, "static_dir": root, "source_roots": [root]}
    client = TestClient(create_app(Settings(**settings)))
    ask = lambda **body: client.post("/api/v1/models/fleet/designs", json={"path": "hub", **body})  # noqa: E731
    assert {r["id"]: r["state"] for r in ask(dry_run=True).json()["items"]}["shop"] == "missing"
    made = ask(systems=["shop"]).json()["items"]
    assert [(r["id"], r["state"], r["folder"]) for r in made] == [("shop", "made", "projects/shop")]
    # With its folder the design can be compared on its own.
    shop = client.get("/api/v1/models/shop").json()["model"]
    code = {"model": shop, "path": f"hub/{made[0]['folder']}"}
    assert client.post("/api/v1/drift", json=code).json()["differences"] == []

    assert ask(systems=["nobody"]).status_code == 422
    assert client.post("/api/v1/models/none/designs", json={"path": "hub"}).status_code == 404
    assert ask(path="elsewhere").status_code == 404
    client = TestClient(create_app(Settings(**settings, read_only=True)))
    assert ask().status_code == 403 and ask(dry_run=True).status_code == 200


def test_a_system_that_no_registry_lists_is_in_the_folder_of_its_repository(tmp_path):
    root = tmp_path / "code"
    for name in ("shop", "theirs"):
        (root / name).mkdir(parents=True)
        (root / name / "go.mod").write_text(f"module github.com/o/{name}\n")
    space = Workspace(tmp_path / "models")
    system = "{id: %s, kind: system, type: system, name: %s, properties: {repo: %s}%s}"
    rows = [
        system % ("store", "Store", "o/shop", ""),
        system % ("theirs", "Theirs", "x/theirs", ", external: true"),
        system % ("up", "Up", "o/..", ""),
        system % ("away", "Away", "o/away", ""),
    ]
    text = "schema: arch-model/v1\nname: All\nelements:\n" + "".join(f"  - {r}\n" for r in rows)
    space.create("all", loads(text))
    assert states(populate(space, "all", root)) == {"store": "made", "up": "no code"}
    assert folders_of(space.read("all")[0], root) == {"store": root / "shop"}


def test_a_fork_is_set_up_for_another_owner(tmp_path):
    """The whole script, on clones that are there already, so without a network."""
    code, fork = tmp_path / "code", tmp_path / "fork"
    for path, text in {
        ".github/_data/projects.yml": '- {name: shop, repo_url: "https://github.com/org/shop"}\n',
        ".github/_data/fleet.yml": "hub: {repo: org/.github, owners: [org]}\nframework: {repo: base/hub, ref: v2}\n",
        "shop/.github/workflows/ci.yml": "jobs: {a: {uses: base/hub/.github/workflows/ci.yml@v2}}\n",
        "shop/go.mod": "module github.com/org/shop\n",
        "shop/main.go": "// Command shop sells.\npackage main\n",
    }.items():
        (code / path).parent.mkdir(parents=True, exist_ok=True)
        (code / path).write_text(text)
    (fork / "tools").mkdir(parents=True)
    shutil.copy(REPO / "tools" / "instance.sh", fork / "tools")
    env = {"PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}", "ARCH_CODE_DIR": str(code)}

    def run(*args):
        return subprocess.run([fork / "tools" / "instance.sh", *args], env=env, capture_output=True, text=True)

    assert run("check").returncode == 1  # nothing to check yet
    made = run("new", "org")
    assert made.returncode == 0, made.stderr
    space = Workspace(fork / "instance" / "models")
    assert space.ids() == ["fleet", "hub", "shop"]
    designs = {e.id: e.design for e in space.read("fleet")[0].elements}
    assert designs == {"hub": "hub", "shop": "shop", "framework": None}
    # What somebody else's repository looks like inside is not here, so nothing links to it.
    assert Index(space.read("shop")[0]).by_id["base-hub"].design is None
    assert (fork / "instance" / "docs" / "ARCHITECTURE.md").read_text().startswith("# org fleet")
    assert run("check").returncode == 0
    assert run("new", "org").returncode == 1  # it never replaces what is there

    (fork / "instance" / "docs" / "shop" / "ARCHITECTURE.md").write_text("by hand")
    assert "shop/ARCHITECTURE.md is out of date" in run("check").stdout
    assert run("docs").returncode == 0 and run("check").returncode == 0
