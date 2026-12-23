import pytest

from archstudio.model import Model, ModelError
from archstudio.store import Conflict, NotFound, Workspace, dumps, loads, parse, revision


def make(**parts):
    return parse({"schema": "arch-model/v1", "name": "T", **parts})


def test_every_problem_is_reported_at_once():
    with pytest.raises(ModelError) as e:
        make(
            elements=[
                {"id": "a", "kind": "container", "name": "A", "parent": "nope"},
                {"id": "a", "kind": "container", "name": "A again"},
            ],
            relations=[{"from": "a", "to": "ghost"}, {"from": "a", "to": "a", "kind": "calls"}],
        )
    codes = [p.code for p in e.value.problems]
    assert sorted(codes) == ["duplicate", "self", "unknown_element", "unknown_element"]


def test_an_element_cannot_contain_itself():
    with pytest.raises(ModelError) as e:
        make(
            elements=[
                {"id": "a", "kind": "system", "name": "A", "parent": "b"},
                {"id": "b", "kind": "system", "name": "B", "parent": "a"},
            ]
        )
    assert {p.code for p in e.value.problems} == {"cycle"}


def test_a_foreign_key_must_point_at_a_field():
    entity = {"id": "x", "name": "X", "fields": [{"name": "y_id", "ref": "y.id"}]}
    with pytest.raises(ModelError) as e:
        make(entities=[entity])
    assert e.value.problems[0].field == "entities[0].fields[0].ref"


def test_bad_yaml_names_the_line():
    with pytest.raises(ModelError) as e:
        loads("schema: arch-model/v1\nname: [unclosed\n")
    assert e.value.problems[0].field.startswith("line ")


def test_yaml_round_trip(shop: Model):
    assert loads(dumps(shop)) == shop


def test_a_save_keeps_comments_and_order(shop: Model):
    text = "# why this exists\n" + dumps(shop).replace("  - id: api\n", "  # the heart of it\n  - id: api\n")
    shop.elements[3].description = "Changed."
    shop.elements = [e for e in shop.elements if e.id != "customer"]
    shop.relations = [r for r in shop.relations if r.from_ != "customer"]
    shop.flows, shop.views = [], []
    out = dumps(shop, text)
    assert "# why this exists" in out
    assert "# the heart of it" in out
    assert "Changed." in out
    assert "customer\n" not in out
    assert loads(out) == shop


def test_saving_nothing_changes_nothing(shop: Model):
    text = dumps(shop)
    assert dumps(shop, text) == text


def test_a_stale_save_is_refused(tmp_path, shop: Model):
    space = Workspace(tmp_path)
    first = space.create("shop", shop)
    shop.description = "Mine"
    second = space.save("shop", shop, first)
    with pytest.raises(Conflict):
        space.save("shop", shop, first)
    assert revision(space.text("shop")) == second
    with pytest.raises(Conflict):
        space.create("shop", shop)


@pytest.mark.parametrize("bad", ["../etc", "a/b", "", ".hidden", "A"])
def test_an_id_is_never_a_path(tmp_path, bad: str):
    with pytest.raises(NotFound):
        Workspace(tmp_path).read(bad)
