from itertools import pairwise

from archstudio.model import Model, View
from archstudio.views import default_views, picture


def overlaps(boxes) -> list[tuple[str, str]]:
    out = []
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            if a.parent == b.parent and a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h:
                out.append((a.key, b.key))
    return out


def test_no_two_boxes_overlap(shop: Model):
    for v in [*shop.views, *default_views(shop)]:
        assert overlaps(picture(shop, v).boxes) == [], v.id


def test_children_stay_inside_their_group(shop: Model):
    pic = picture(shop, shop.views[1])
    by = {b.key: b for b in pic.boxes}
    for b in pic.boxes:
        if b.parent:
            p = by[b.parent]
            assert b.x >= 0 and b.y >= 0 and b.x + b.w <= p.w and b.y + b.h <= p.h


def test_relations_are_lifted_to_what_is_shown(shop: Model):
    pic = picture(shop, View(id="v", name="V", kind="landscape"))
    assert {b.key for b in pic.boxes} == {"customer", "shop", "payments"}
    assert {(x.source, x.target) for x in pic.lines} == {("customer", "shop"), ("shop", "payments")}


def test_a_scoped_view_drops_strangers(shop: Model):
    shop.elements.append(shop.elements[0].model_copy(update={"id": "stranger"}))
    keys = {b.key for b in picture(shop, View(id="v", name="V", kind="context", scope="shop")).boxes}
    assert keys == {"shop", "customer", "payments"}


def test_dragged_positions_win(shop: Model):
    v = View(id="v", name="V", kind="landscape", positions={"payments": (900, 40)})
    box = next(b for b in picture(shop, v).boxes if b.key == "payments")
    assert (box.x, box.y) == (900, 40)


def test_one_box_per_place_it_runs(shop: Model):
    shop.elements[3].runs_on = ["cluster", "data-net"]
    keys = {b.key for b in picture(shop, shop.views[2]).boxes}
    assert {"cluster/api", "data-net/api", "web"} <= keys


def row(n: int, edges) -> Model:
    names = [f"s{i}" for i in range(n)]
    return Model.model_validate(
        {
            "name": "M",
            "elements": [{"id": i, "kind": "system", "type": "system", "name": i} for i in names],
            "relations": [{"from": a, "to": b} for a, b in edges(names)],
        }
    )


def test_a_view_that_does_not_say_runs_the_way_that_fits():
    chain = row(9, lambda ids: pairwise(ids))
    assert picture(chain, View(id="v", name="V", kind="landscape")).direction == "TB"
    assert picture(chain, View(id="v", name="V", kind="landscape", direction="LR")).direction == "LR"
    pair = row(2, lambda ids: [(ids[0], ids[1])])
    assert picture(pair, View(id="v", name="V", kind="landscape")).direction == "LR"


def test_a_long_rank_is_folded():
    star = row(30, lambda ids: [(i, ids[0]) for i in ids[1:]])
    pic = picture(star, View(id="v", name="V", kind="landscape", direction="LR"))
    assert overlaps(pic.boxes) == []
    assert pic.height < 1100 and pic.width < 2000
    hub = next(b for b in pic.boxes if b.key == "s0")
    assert all(b.x + b.w < hub.x for b in pic.boxes if b.key != "s0")
