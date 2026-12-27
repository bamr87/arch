from archstudio import checks
from archstudio.model import Model
from archstudio.store import parse


def make(elements, relations=(), **more) -> Model:
    rows = [{"kind": "container", "name": e["id"], "description": "x", **e} for e in elements]
    return parse(
        {"schema": "arch-model/v1", "name": "T", "owner": "us", "elements": rows, "relations": list(relations), **more}
    )


def rules(model: Model) -> list[str]:
    return [f.rule for f in checks.run(model) if f.accepted is None]


def test_the_reference_designs_are_clean(shop: Model):
    assert rules(shop) == []


def test_cycle_is_found_once():
    ids = [{"id": x} for x in "abcd"]
    m = make(ids, [{"from": a, "to": b, "kind": "calls"} for a, b in ("ab", "bc", "ca", "cd")])
    found = [f for f in checks.run(m) if f.rule == "dependency-cycle"]
    assert [f.elements for f in found] == [["a", "b", "c"]]
    assert found[0].message == "a → b → c → a is a loop"


def test_a_cycle_names_a_loop_that_is_there():
    ids = [{"id": x} for x in "abcde"]
    links = [{"from": a, "to": b, "kind": "depends"} for a, b in ("ac", "cb", "bd", "de", "ea", "ed")]
    (found,) = [f for f in checks.run(make(ids, links)) if f.rule == "dependency-cycle"]
    assert found.message == "5 parts depend on each other. The shortest loop is d → e → d"


def test_shared_database_and_accepting_it():
    parts = [{"id": "a"}, {"id": "b"}, {"id": "db", "type": "database"}]
    links = [{"from": "a", "to": "db", "kind": "writes"}, {"from": "b", "to": "db", "kind": "reads"}]
    m = make(parts, links)
    assert rules(m) == ["shared-database"]
    (f,) = checks.run(m)
    m.accepted = {f.key: "One team owns both."}
    assert rules(m) == []
    assert checks.run(m)[0].accepted == "One team owns both."


def test_zones_and_encryption():
    parts = [
        {"id": "web", "type": "webapp", "zone": "public"},
        {"id": "db", "type": "database", "zone": "restricted", "data": "regulated"},
        {"id": "open", "type": "storage", "zone": "public"},
        {"id": "cdn", "type": "storage", "zone": "public", "data": "public"},
    ]
    links = [
        {"from": "web", "to": "db", "kind": "reads", "encrypted": False},
        {"from": "web", "to": "open", "kind": "reads"},
        {"from": "web", "to": "cdn", "kind": "reads"},
    ]
    assert sorted(rules(make(parts, links))) == ["exposed-store", "plaintext", "zone-skip"]


def test_literal_secret():
    assert "literal-secret" in rules(make([{"id": "a", "env": {"API_TOKEN": "abc123"}}]))
    assert "literal-secret" not in rules(make([{"id": "a", "env": {"API_TOKEN": "${API_TOKEN}", "MODE": "fast"}}]))


def test_own_constraints():
    parts = [{"id": "web", "type": "webapp"}, {"id": "api"}, {"id": "db", "type": "database"}]
    links = [{"from": "web", "to": "db", "kind": "reads"}, {"from": "web", "to": "api", "kind": "calls"}]
    ban = {"id": "no-db", "description": "No.", "source": {"id": "web"}, "target": {"type": "database"}}
    only = {
        "id": "only-api",
        "description": "Only the API.",
        "source": {"id": "web"},
        "target": {"id": "api"},
        "allow": True,
    }
    found = {f.rule: f.relation for f in checks.run(make(parts, links, constraints=[ban, only]))}
    assert found["no-db"] == found["only-api"] == "web:reads:db"


def test_threats_say_unknown_when_the_model_does():
    m = make(
        [{"id": "u", "kind": "person", "type": "user"}, {"id": "api", "zone": "private"}],
        [{"from": "u", "to": "api", "kind": "calls", "encrypted": True, "authenticated": False}],
    )
    state = {t.category: t.status for t in checks.threats(m)}
    assert state == {"spoofing": "open", "tampering": "mitigated", "disclosure": "mitigated", "denial": "unknown"}


def test_a_loop_between_modules_is_less_than_one_between_programs():
    both = [{"from": a, "to": b, "kind": "depends"} for a, b in ("ab", "ba")]
    modules = [{"id": i, "kind": "component", "type": "module", "parent": "app"} for i in "ab"]
    programs = [{"id": i, "type": "service"} for i in "ab"]
    for elements, severity in (([{"id": "app", "type": "service"}, *modules], "warning"), (programs, "error")):
        found = [f for f in checks.run(make(elements, both)) if f.rule == "dependency-cycle"]
        assert [f.severity for f in found] == [severity]
