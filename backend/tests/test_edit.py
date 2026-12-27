import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from archstudio import checks
from archstudio.edit import Edit, EditError, apply
from archstudio.model import Model, ModelError

SHARED = json.loads((Path(__file__).parent / "edit_cases.json").read_text())
EDITS = TypeAdapter(list[Edit])


def change(model: Model, *edits: dict) -> Model:
    return apply(model, EDITS.validate_python(edits))


def facts(m: Model) -> dict:
    """What an edit can break, in a form that the browser's test computes too."""
    d = m.model_dump(by_alias=True, mode="json")
    return {
        "elements": [[e["id"], e["parent"], e["runs_on"]] for e in d["elements"]],
        "relations": [f"{r['from']}:{r['kind']}:{r['to']}" for r in d["relations"]],
        "entities": [[e["id"], e["store"], [[f["name"], f["ref"]] for f in e["fields"]]] for e in d["entities"]],
        "operations": [[o["element"], o["path"], o["request"], o["response"]] for o in d["operations"]],
        "flows": [[s["from"], s["to"]] for f in d["flows"] for s in f["steps"]],
        "views": [[v["id"], v["scope"], v["include"], sorted(v["positions"])] for v in d["views"]],
        "about": [x["elements"] for x in d["decisions"] + d["qualities"]],
        "constraints": [[c["source"]["under"], c["target"]["id"]] for c in d["constraints"]],
        "accepted": sorted(d["accepted"]),
    }


@pytest.mark.parametrize("case", SHARED["cases"], ids=lambda c: c["name"])
def test_edits_shared_with_the_browser(case):
    assert facts(change(Model.model_validate(SHARED["model"]), case["edit"])) == case["want"]


def test_put_adds_with_an_id_and_a_home_and_then_changes_only_what_it_names(shop: Model):
    m = change(shop, {"op": "put", "section": "elements", "fields": {"kind": "container", "name": "Mail sender"}})
    e = m.elements[-1]
    assert (e.id, e.type) == ("mail-sender", "service") and e.parent == "shop"
    m = change(m, {"op": "put", "section": "elements", "id": "mail-sender", "fields": {"technology": "Go"}})
    assert (m.elements[-1].name, m.elements[-1].technology) == ("Mail sender", "Go")
    assert len(shop.elements) == len(m.elements) - 1, "the model that was given is left alone"


def test_put_reaches_every_section(shop: Model):
    m = change(
        shop,
        {"op": "describe", "owner": "Team"},
        {"op": "put", "section": "entities", "fields": {"name": "Coupon", "store": "db"}},
        {"op": "put", "section": "fields", "id": "coupon.code", "fields": {"pk": True}},
        {"op": "put", "section": "fields", "id": "coupon.code", "fields": {"type": "text"}},
        {"op": "put", "section": "operations", "fields": {"element": "api", "method": "GET", "path": "/coupons"}},
        {"op": "put", "section": "operations", "id": "api:GET:/coupons", "fields": {"response": "coupon"}},
        {"op": "put", "section": "flows", "fields": {"name": "Redeem"}},
        {"op": "put", "section": "decisions", "fields": {"title": "Sell coupons"}},
        {"op": "put", "section": "qualities", "fields": {"attribute": "cost", "scenario": "x"}},
        {"op": "put", "section": "constraints", "id": "c", "fields": {"description": "y"}},
    )
    coupon = next(e for e in m.entities if e.id == "coupon")
    assert m.owner == "Team" and [(f.name, f.type, f.pk) for f in coupon.fields] == [("code", "text", True)]
    assert next(o for o in m.operations if o.path == "/coupons").response == "coupon"
    assert m.flows[-1].id == "redeem" and m.decisions[-1].id == "sell-coupons"
    assert m.qualities[-1].id == "cost" and m.constraints[-1].id == "c"


def test_a_suggested_view_is_kept_when_one_of_them_changes(shop: Model):
    shop.views = []
    m = change(shop, {"op": "put", "section": "views", "id": "containers", "fields": {"positions": {"api": [5, 6]}}})
    assert len(m.views) > 1 and next(v for v in m.views if v.id == "containers").positions == {"api": (5, 6)}


def test_a_relation_is_rerouted_or_found_without_its_kind(shop: Model):
    r = shop.relations[0]
    m = change(shop, {"op": "put", "section": "relations", "fields": {"from": r.from_, "to": r.to, "label": "x"}})
    assert m.relations[0].label == "x" and len(m.relations) == len(shop.relations)
    m = change(shop, {"op": "put", "section": "relations", "id": r.key, "fields": {"kind": "subscribes"}})
    assert m.relations[0].kind == "subscribes"


def test_a_finding_is_accepted_with_a_reason_and_reopened(shop: Model):
    next(e for e in shop.elements if e.id == "api").description = ""
    key = next(f.key for f in checks.run(shop) if f.rule == "undescribed")
    m = change(shop, {"op": "accept", "finding": key, "reason": "Obvious."})
    assert m.accepted == {**shop.accepted, key: "Obvious."}
    assert change(m, {"op": "reopen", "finding": key}).accepted == shop.accepted


@pytest.mark.parametrize(
    ("edit", "says"),
    [
        ({"op": "remove", "section": "elements", "id": "gone"}, "no 'gone' in elements"),
        ({"op": "rename", "section": "elements", "id": "api", "to": "db"}, "already used"),
        ({"op": "rename", "section": "relations", "id": "a:b:c", "to": "x"}, "put the new value"),
        ({"op": "put", "section": "elements", "id": "api", "fields": {"id": "x"}}, "use rename"),
        ({"op": "put", "section": "elements", "id": "api", "fields": {"port": 99999}}, "port"),
        ({"op": "put", "section": "elements", "id": "api", "fields": {"colour": "red"}}, "colour"),
        (
            {"op": "put", "section": "relations", "fields": {"from": "api", "to": "gone"}},
            "no element has the id 'gone'",
        ),
        ({"op": "put", "section": "relations", "id": "x:uses:y", "fields": {}}, "no 'x:uses:y'"),
        ({"op": "put", "section": "fields", "id": "gone.x", "fields": {}}, "no entity has the id 'gone'"),
        ({"op": "remove", "section": "fields", "id": "customers.nope"}, "no field 'nope'"),
        ({"op": "accept", "finding": "x:y", "reason": "z"}, "no finding"),
        ({"op": "reopen", "finding": "x:y"}, "was not accepted"),
    ],
)
def test_an_edit_that_cannot_be_made_says_why(shop: Model, edit: dict, says: str):
    with pytest.raises(EditError, match=r"edit 2 \(\w+\)") as e:
        change(shop, {"op": "describe", "owner": "x"}, edit)
    assert says in str(e.value)


def test_a_result_that_does_not_hold_together_is_refused(shop: Model):
    with pytest.raises(ModelError):
        change(shop, {"op": "put", "section": "elements", "id": "api", "fields": {"parent": "gone"}})
    with pytest.raises(ModelError):
        change(shop, {"op": "rename", "section": "elements", "id": "api", "to": "Not An Id"})
