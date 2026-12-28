import io
import json
import zipfile

import pytest
from conftest import REPO
from typer.testing import CliRunner

from archstudio.app import create_app
from archstudio.cli import app as cli
from archstudio.model import json_schema
from archstudio.store import Workspace


def body(shop) -> dict:
    return shop.document()


def test_health(client):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/readyz").status_code == 200
    r = client.get("/version", headers={"X-Request-Id": "abc-1"})
    assert r.headers["x-request-id"] == "abc-1" and r.headers["x-app-version"] == r.json()["version"]


def test_a_model_from_birth_to_deletion(client, shop):
    r = client.post("/api/v1/models", json={"id": "shop", "model": body(shop)})
    assert r.status_code == 201
    rev = r.json()["revision"]
    changed = {**body(shop), "description": "New"}
    r = client.put("/api/v1/models/shop", json=changed, headers={"If-Match": f'"{rev}"'})
    assert r.status_code == 200 and r.json()["model"]["description"] == "New"
    r = client.put("/api/v1/models/shop", json=changed, headers={"If-Match": rev})
    assert r.status_code == 409 and r.json()["error"]["code"] == "model.conflict"
    row = client.get("/api/v1/models").json()["items"][0]
    assert (row["id"], row["elements"], row["findings"]) == ("shop", 11, {})
    assert client.delete("/api/v1/models/shop").status_code == 204
    assert client.get("/api/v1/models/shop").json()["error"]["code"] == "model.not_found"


def test_the_list_shows_what_was_just_saved_and_what_waits_for_an_answer(client, shop):
    rev = client.post("/api/v1/models", json={"id": "shop", "model": body(shop)}).json()["revision"]
    before = client.get("/api/v1/models").json()["items"][0]
    decision = {"id": "split", "title": "Split it", "status": "proposed"}
    changed = {**body(shop), "decisions": [decision, {**decision, "id": "done", "status": "accepted"}]}
    client.put("/api/v1/models/shop", json=changed, headers={"If-Match": rev})
    after = client.get("/api/v1/models").json()["items"][0]
    assert (after["proposed"], after["decisions"]) == (1, 2) and before["proposed"] == 0


def test_typed_yaml_is_kept_as_typed(client, shop):
    rev = client.post("/api/v1/models", json={"id": "shop", "model": body(shop)}).json()["revision"]
    text = "# mine\n" + client.get("/api/v1/models/shop/text").json()["text"]
    assert client.put("/api/v1/models/shop/text", json={"text": text}, headers={"If-Match": rev}).status_code == 200
    assert client.get("/api/v1/models/shop/text").json()["text"] == text


def test_one_broken_file_does_not_hide_the_others(client, shop, tmp_path):
    client.post("/api/v1/models", json={"id": "good", "model": body(shop)})
    (tmp_path / "models" / "bad.arch.yml").write_text("name: [")
    rows = {r["id"]: r["error"] for r in client.get("/api/v1/models").json()["items"]}
    assert rows["good"] is None and rows["bad"]
    (tmp_path / "models" / "bad.arch.yml").write_bytes(b"\xff\xfe")
    rows = {r["id"]: r["error"] for r in client.get("/api/v1/models").json()["items"]}
    assert rows["good"] is None and "UTF-8" in rows["bad"]


def test_a_model_deleted_while_the_list_is_read_is_left_out(client, shop, monkeypatch):
    client.post("/api/v1/models", json={"id": "good", "model": body(shop)})
    monkeypatch.setattr(Workspace, "ids", lambda self: ["gone", "good"])
    r = client.get("/api/v1/models")
    assert r.status_code == 200 and [x["id"] for x in r.json()["items"]] == ["good"]


def test_pages(client, shop):
    for id in ("a", "b", "c"):
        client.post("/api/v1/models", json={"id": id, "model": body(shop)})
    first = client.get("/api/v1/models?limit=2").json()
    assert first["next_cursor"] == "b"
    assert [r["id"] for r in client.get("/api/v1/models?limit=2&cursor=b").json()["items"]] == ["c"]


def test_errors_have_one_shape(client, shop):
    broken = {**body(shop), "relations": [{"from": "ghost", "to": "api"}]}
    for r, code in (
        (client.post("/api/v1/checks", json=broken), "model.invalid"),
        (client.post("/api/v1/checks", json={}), "validation.failed"),
        (client.get("/api/v1/nope"), "resource.not_found"),
        (client.post("/api/v1/files", json={"model": body(shop), "generator": "x"}), "generate.not_possible"),
        (client.post("/api/v1/extractions", json={}), "extract.empty"),
        (client.post("/api/v1/parse", json={"text": "a: ["}), "model.invalid"),
    ):
        e = r.json()["error"]
        assert e["code"] == code and e["status"] == r.status_code and e["request_id"]


def test_stateless_work(client, shop):
    m = body(shop)
    assert client.post("/api/v1/checks", json=m).json()["findings"] == []
    pic = client.post("/api/v1/pictures", json={"model": m, "view": m["views"][0]}).json()
    assert len(pic["boxes"]) == 3
    made = client.post(
        "/api/v1/files", json={"model": m, "generator": "mermaid", "options": {"view": "context"}}
    ).json()
    assert [f["path"] for f in made["files"]] == ["context.mmd"]
    text = client.post("/api/v1/format", json=m).json()["text"]
    assert (
        client.post("/api/v1/parse", json={"text": text}).json()
        == client.post("/api/v1/parse", json={"text": json.dumps(m)}).json()
    )


def test_reading_code_stays_inside_the_roots(client):
    assert client.get("/api/v1/folders").json()["items"] == ["code"]
    assert client.get("/api/v1/folders?path=code").json()["items"] == ["code/app"]
    r = client.post("/api/v1/extractions", json={"path": "code/app"})
    assert r.json()["used"] == ["compose"]
    for bad in ("code/../secret", "code/leak", "/etc", "secret", "code/missing"):
        assert client.post("/api/v1/extractions", json={"path": bad}).status_code == 404, bad


def test_uploaded_code_and_drift(client):
    files = {"compose.yml": "services: {api: {image: x}}"}
    m = client.post("/api/v1/extractions", json={"files": files, "name": "Up"}).json()["model"]
    assert client.post("/api/v1/drift", json={"files": files, "model": m}).json()["differences"] == []


@pytest.mark.parametrize(("header", "value"), [("Host", "evil.example"), ("Origin", "https://evil.example")])
def test_other_sites_cannot_use_the_api(client, shop, header, value):
    r = client.post("/api/v1/models", json={"id": "x", "model": body(shop)}, headers={header: value})
    assert r.status_code in (400, 403)
    assert client.get("/api/v1/models").json()["items"] == []


def test_read_only(shop, tmp_path):
    from fastapi.testclient import TestClient

    from archstudio.config import Settings

    c = TestClient(create_app(Settings(models_dir=tmp_path, library_dir=REPO / "library", read_only=True)))
    assert c.post("/api/v1/models", json={"id": "x", "model": body(shop)}).json()["error"]["code"] == "server.read_only"


def test_library_search(client):
    everything = client.get("/api/v1/library").json()["items"]
    assert {p["section"] for p in everything} >= {"frameworks", "patterns", "templates", "reference"}
    assert client.get("/api/v1/library?q=outbox").json()["items"]
    p = everything[0]
    assert client.get(f"/api/v1/library/{p['section']}/{p['id']}").json()["body"]
    known = {(x["section"], x["id"]) for x in everything}
    for x in everything:
        assert all(tuple(r.split("/")) in known for r in x["related"]), x["id"]


def test_every_studio_can_show_its_own_design(client):
    assert client.get("/api/v1/models").json()["items"] == []
    own = client.get("/api/v1/library/reference/arch").json()
    assert own["body"] == (REPO / "models" / "arch.arch.yml").read_text()


def test_committed_contracts_are_current():
    openapi = json.loads((REPO / "backend" / "openapi.json").read_text())
    assert openapi == json.loads(json.dumps(create_app().openapi())), "run tools/generated.sh"
    printed = CliRunner().invoke(cli, ["reference"]).stdout
    assert (REPO / "docs" / "reference.md").read_text() == printed, "run tools/generated.sh"
    schema = json.loads((REPO / "schema" / "arch-model.schema.json").read_text())
    assert schema == json.loads(json.dumps(json_schema())), "run tools/generated.sh"


def test_edits_and_revisions(client, shop):
    made = client.post("/api/v1/models", json={"id": "shop", "model": body(shop)}).json()
    assert client.get("/api/v1/models/shop/revision").json() == {"id": "shop", "revision": made["revision"]}
    edit = {"op": "rename", "section": "elements", "id": "api", "to": "orders-api"}
    r = client.post("/api/v1/edits", json={"model": body(shop), "edits": [edit]})
    assert r.status_code == 200 and "orders-api" in {e["id"] for e in r.json()["elements"]}
    r = client.post("/api/v1/edits", json={"model": body(shop), "edits": [{**edit, "id": "gone"}]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "edit.not_possible"


def test_a_relation_found_by_drift_can_be_added(client):
    files = {"compose.yml": "services: {api: {image: x, depends_on: [db]}, db: {image: 'postgres:18'}}"}
    model = client.post("/api/v1/extractions", json={"files": files, "name": "demo"}).json()["model"]
    model["relations"] = []
    d = client.post("/api/v1/drift", json={"model": model, "files": files}).json()
    assert [x["what"] for x in d["differences"]] == ["relation"]
    after = client.post(
        "/api/v1/adoptions", json={"model": model, "found": d["found"], "differences": d["differences"]}
    ).json()
    assert [(r["from"], r["to"]) for r in after["relations"]] == [("api", "db")]


def test_a_repository_is_briefed_searched_and_made_into_a_site(client, shop):
    model = shop.model_dump(by_alias=True, mode="json")
    code = {"name": "till", "files": {"README.md": "# Till\n\nTakes money.\n"}}
    brief = client.post("/api/v1/briefs", json={"model": model, "code": code}).json()
    assert {"technical", "functional", "contextual", "governance"} <= set(brief)
    found = client.post("/api/v1/lookups", json={"code": code, "query": "money"}).json()["items"]
    assert found[0]["id"] == "doc:README.md" and "Takes money" in found[0]["text"]
    assert client.post("/api/v1/briefs", json={}).status_code == 422
    assert client.post("/api/v1/briefs", json={"code": {"path": "nope"}}).status_code == 404
    less = {**model, "operations": model["operations"][1:]}
    assert client.post("/api/v1/changes", json={"before": model, "after": less}).json()["unexplained"]
    ask = {"model": model, "generator": "site", "options": {"url": "https://acme.test/"}, "code": code}
    files = {f["path"]: f["content"] for f in client.post("/api/v1/files", json=ask).json()["files"]}
    assert "documents/README.html" in files and files["assets/plex-sans.woff2"] == ""
    with zipfile.ZipFile(io.BytesIO(client.post("/api/v1/archives", json=ask).content)) as z:
        assert z.read("assets/plex-sans.woff2").startswith(b"wOF2") and set(z.namelist()) == set(files)
    bad = client.post("/api/v1/files", json={**ask, "options": {"url": "javascript:alert(1)"}})
    assert bad.status_code == 422
