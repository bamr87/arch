"""A landscape and the designs of its systems."""

import pytest

from archstudio.landscape import populate
from archstudio.model import Index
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
