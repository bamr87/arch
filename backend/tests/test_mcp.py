import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from archstudio.app import create_app
from archstudio.config import Settings, settings
from archstudio.mcp_server import build, server
from archstudio.store import Workspace, dumps


@pytest.fixture(autouse=True)
def space(tmp_path, monkeypatch, shop) -> Workspace:
    (tmp_path / "code" / "inner").mkdir(parents=True)
    (tmp_path / "code" / "compose.yml").write_text("services: {api: {image: x}, extra: {image: y, depends_on: [api]}}")
    monkeypatch.setenv("ARCH_MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.setenv("ARCH_SOURCE_ROOTS", str(tmp_path / "code"))
    settings.cache_clear()
    space = Workspace(tmp_path / "models")
    space.create("shop", shop)
    yield space
    settings.cache_clear()


def ask(do, on=server):
    async def go():
        async with Client(on) as c:
            return await do(c)

    return asyncio.run(go())


def call(name: str, on=server, /, **args):
    r = ask(lambda c: c.call_tool(name, args), on)
    return r.is_error, "\n".join(getattr(x, "text", "") for x in r.content)


def good(name: str, on=server, /, **args):
    error, text = call(name, on, **args)
    assert not error, text
    try:
        return json.loads(text)
    except ValueError:
        return text


def bad(name: str, on=server, /, **args) -> str:
    error, text = call(name, on, **args)
    assert error, text
    return text


def rev(id: str = "shop") -> str:
    return good("get_model", model=id).rsplit("revision: ", 1)[1]


# ---- everything is there

# What each route of the API is for an agent. A new route fails the test until it has a tool here.
TOOL_FOR = {
    "GET /version": "studio_info",
    "GET /api/v1/models": "list_models",
    "POST /api/v1/models": "create_model",
    "GET /api/v1/models/{model_id}": "get_model",
    "PUT /api/v1/models/{model_id}": "edit_model",
    "DELETE /api/v1/models/{model_id}": "delete_model",
    "GET /api/v1/models/{model_id}/revision": "get_model",
    "GET /api/v1/models/{model_id}/text": "get_model",
    "PUT /api/v1/models/{model_id}/text": "save_model",
    "POST /api/v1/parse": "check_model",
    "POST /api/v1/format": "format_model",
    "POST /api/v1/edits": "edit_model",
    "POST /api/v1/adoptions": "take_from_code",
    "POST /api/v1/pictures": "draw_view",
    "POST /api/v1/views": "suggest_views",
    "POST /api/v1/checks": "check_model",
    "POST /api/v1/files": "generate_files",
    "POST /api/v1/archives": "generate_files",
    "POST /api/v1/changes": "review_changes",
    "POST /api/v1/briefs": "brief_repository",
    "POST /api/v1/lookups": "look_up",
    "GET /api/v1/folders": "list_folders",
    "POST /api/v1/extractions": "extract_model",
    "POST /api/v1/drift": "find_drift",
    "POST /api/v1/models/{model_id}/designs": "populate_landscape",
    "GET /api/v1/generators": "list_capabilities",
    "GET /api/v1/extractors": "list_capabilities",
    "GET /api/v1/rules": "list_capabilities",
    "GET /api/v1/schema": "model_schema",
    "GET /api/v1/library": "search_library",
    "GET /api/v1/library/{section}/{page_id}": "read_library",
}
PROBES = {"GET /healthz", "GET /readyz"}
WRITES = {"create_model", "edit_model", "save_model", "delete_model", "take_from_code", "populate_landscape"}


def test_an_agent_can_do_everything_the_studio_can():
    paths = create_app().openapi()["paths"]
    routes = {f"{method.upper()} {path}" for path, methods in paths.items() for method in methods}
    assert routes - PROBES == set(TOOL_FOR), "give the new route a tool in mcp_server.py, and name it here"
    tools = {t.name: t for t in ask(lambda c: c.list_tools()).tools}
    assert set(TOOL_FOR.values()) | {"studio_link"} == set(tools)
    for name, tool in tools.items():
        assert tool.description and tool.annotations.read_only_hint == (name not in WRITES), name


def test_a_link_exists_for_every_page_of_the_studio():
    from typing import get_args

    from conftest import REPO

    from archstudio.mcp_server import Page

    sections = (REPO / "frontend" / "src" / "studio" / "sections.ts").read_text()
    assert all(f"path: '{p}'" in sections for p in get_args(Page))
    assert sections.count("path: '") == len(get_args(Page))
    link = good("studio_link", model="shop", page="checks", view="containers", select=["api", "api:writes:db"])
    assert link == "http://127.0.0.1:8121/m/shop/checks?view=containers&select=api,api:writes:db"
    assert "create_model" in bad("studio_link", model="schema: arch-model/v1\nname: T\n")


# ---- everything about one repository


def test_an_agent_learns_about_a_repository_before_it_changes_one(tmp_path):
    code = tmp_path / "code"
    (code / "README.md").write_text("# Shop\n\nSells things.\n\nSee [the guide](docs/guide.md).\n")
    (code / "docs").mkdir()
    (code / "docs" / "guide.md").write_text("# Refunds\n\nA refund goes through `compose.yml`.\n")
    whole = good("brief_repository")  # one source root is the repository that is meant
    assert whole.startswith("# code") and "Sells things." in whole
    for side in ("Technical", "Functional", "Contextual", "Governance"):
        assert f"## {side}" in whole
    assert "Placing an order" in good("brief_repository", model="shop")
    found = json.loads(
        f"[{call('look_up', query='refund', model='shop', path='code')[1].replace(chr(10) + '{', ',{')}]"
    )
    assert found[0]["id"] == "doc:docs/guide.md" and "A refund goes through" in found[0]["text"]
    assert "id: api" in good("look_up", query="part:api", model="shop")["text"]
    assert "brief_repository" in bad("look_up", query="zebra", model="shop")
    made = good("generate_files", model="shop", generator="site", path="code", only=["llms.txt", "map.html"])
    assert set(made) == {"llms.txt", "map.html"} and "docs/guide" in made["map.html"]
    assert "It makes no nope" in bad("generate_files", model="shop", generator="site", only=["nope"])


def test_an_agent_sees_what_a_change_breaks_and_which_decision_is_missing(shop):
    before = dumps(shop)
    shop.operations = shop.operations[1:]
    found = good("review_changes", before=before, after=dumps(shop))
    assert found["unexplained"] == ["operation:api:GET:/products"] and "breaks" in found["report"].lower()
    assert good("review_changes", before="shop", after="shop")["unexplained"] == []


def test_one_repository_is_enough_to_be_a_server(tmp_path, monkeypatch, shop):
    from typer.testing import CliRunner

    from archstudio import mcp_server
    from archstudio.cli import app

    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "shop.arch.yml").write_text(dumps(shop))
    (repo / "README.md").write_text("# Shop\n\nSells things.\n")
    seen = {}

    class Fake:
        def run(self, *args, **kwargs):
            seen["models"] = good("list_models")["id"]
            seen["brief"] = good("brief_repository")

    monkeypatch.setattr(mcp_server, "server", Fake())
    r = CliRunner().invoke(app, ["mcp", "--repo", str(repo)])
    assert r.exit_code == 0, r.output
    assert seen["models"] == "shop" and "Placing an order" in seen["brief"]


# ---- reading


def test_an_agent_can_find_read_check_and_generate():
    assert good("studio_info")["source_roots"] == ["code"]
    assert good("list_models")["id"] == "shop"
    assert good("get_model", model="shop").startswith("schema: arch-model/v1")
    assert good("check_model", model="shop", threats=True)["threats"]
    assert (
        "flowchart"
        in good("generate_files", model="shop", generator="mermaid", options={"view": "context"})["context.mmd"]
    )
    assert good("list_folders") == "code" and good("list_folders", path="code") == "code/inner"
    assert "services" not in good("extract_model", path="code")["model"]
    x = good("extract_model", files={"compose.yml": "services: {web: {image: z}}"}, only=["compose"])
    assert "id: web" in x["model"]
    assert good("find_drift", model="shop", path="code")["differences"]
    assert "c4-model" in str(call("search_library", query="C4", section="frameworks"))
    assert {"generators", "extractors", "rules"} == set(good("list_capabilities"))
    assert "id: containers" in str(good("format_model", yaml="shop"))


def test_a_view_can_be_drawn_without_being_saved(space):
    before = space.text("shop")
    assert good("draw_view", model="shop", view="containers").startswith("flowchart")
    some = {"id": "mine", "name": "Mine", "kind": "custom", "include": ["api", "db"]}
    assert len(good("draw_view", model="shop", view=some, form="boxes")["boxes"]) == 2
    assert good("draw_view", model="shop", view=some, form="svg").startswith("<svg")
    assert "containers" in bad("draw_view", model="shop", view="nope")
    assert "gone" in bad("draw_view", model="shop", view={**some, "include": ["gone"]})
    assert space.text("shop") == before


def test_resources_and_prompts():
    read = ask(lambda c: c.read_resource("arch://models/shop"))
    assert read.contents[0].text.startswith("schema: arch-model/v1")
    page = ask(lambda c: c.read_resource("arch://library/frameworks/c4-model"))
    assert "C4" in page.contents[0].text
    prompts = {p.name for p in ask(lambda c: c.list_prompts()).prompts}
    assert prompts == {"describe_repository", "review_design", "design_system", "update_design"}
    text = ask(lambda c: c.get_prompt("review_design", {"model": "shop"})).messages[0].content.text
    assert "`shop`" in text


def test_mistakes_are_explained():
    assert "list_models" in bad("get_model", model="gone")
    assert "mermaid" in bad("generate_files", model="shop", generator="x")
    assert "code" in bad("extract_model", path="etc")
    assert "compose" in bad("extract_model", path="code", only=["cobol"])
    assert "elements[0].id" in bad("check_model", model="schema: arch-model/v1\nname: T\nelements: [{id: A}]")


# ---- writing


def test_an_agent_creates_changes_and_deletes_a_model(space, shop):
    made = good("create_model", id="mine", yaml=dumps(shop))
    assert made["link"].endswith("/m/mine") and made["findings"] == []
    assert "already exists" in bad("create_model", id="mine", yaml=dumps(shop))

    edits = [
        {"op": "rename", "section": "elements", "id": "api", "to": "orders-api"},
        {"op": "put", "section": "elements", "id": "db", "fields": {"zone": "public"}},
    ]
    done = good("edit_model", model="mine", edits=edits, revision=made["revision"])
    assert [f["rule"] for f in done["findings"] if f["severity"] == "error"] == ["exposed-store"]
    model, now = space.read("mine")
    assert now == done["revision"] and "orders-api" in {e.id for e in model.elements}

    text = "# by hand\n" + space.text("mine")
    done = good("save_model", model="mine", yaml=text, revision=now)
    assert space.text("mine") == text
    assert "Nothing was deleted" in bad("delete_model", model="mine", revision="old")
    good("delete_model", model="mine", revision=done["revision"])
    assert space.ids() == ["shop"]


def test_an_edit_keeps_the_comments_in_the_file(space):
    good("save_model", model="shop", yaml="# why it is so\n" + space.text("shop"), revision=rev())
    good("edit_model", model="shop", edits=[{"op": "describe", "owner": "Us"}], revision=rev())
    assert space.text("shop").startswith("# why it is so\n") and "owner: Us" in space.text("shop")


def test_nothing_is_saved_over_a_version_the_agent_has_not_seen(space):
    before, edits = space.text("shop"), [{"op": "describe", "owner": "Me"}]
    for stale in ("", "0123456789abcdef"):
        assert "get_model" in bad("edit_model", model="shop", edits=edits, revision=stale)
        assert "Nothing was saved" in bad("save_model", model="shop", yaml=before, revision=stale)
        assert "Nothing was saved" in bad("take_from_code", model="shop", revision=stale, path="code")
    assert space.text("shop") == before


def test_a_bad_edit_saves_nothing_and_a_dry_run_shows_the_result(space):
    before = space.text("shop")
    edits = [{"op": "describe", "owner": "Me"}, {"op": "remove", "section": "elements", "id": "gone"}]
    assert "no 'gone' in elements" in bad("edit_model", model="shop", edits=edits, revision=rev())
    lost = [{"op": "put", "section": "elements", "id": "api", "fields": {"parent": "gone"}}]
    assert "elements[" in bad("edit_model", model="shop", edits=lost, revision=rev())
    assert "owner: Me" in good("edit_model", model="shop", edits=edits[:1], dry_run=True)["yaml"]
    assert "owner: Me" in good("edit_model", model=before, edits=edits[:1])["yaml"]
    assert space.text("shop") == before


def test_an_agent_takes_the_codes_side(space):
    x = good("extract_model", path="code", name="Code")
    good("create_model", id="code", yaml=x["model"].replace("    image: y\n", "    image: old\n"))
    (d,) = good("find_drift", model="code", path="code")["differences"]
    assert (d["id"], d["field"]) == ("extra", "image")
    assert "no difference called nope" in bad(
        "take_from_code", model="code", revision=rev("code"), path="code", ids=["nope"]
    )
    done = good("take_from_code", model="code", revision=rev("code"), path="code", ids=["extra"])
    assert (done["taken"], done["left"]) == (1, [])
    assert next(e for e in space.read("code")[0].elements if e.id == "extra").image == "y"

    # A new element's relations show once it is there. Taking everything takes those too.
    more = {"compose.yml": "services: {a: {image: x, depends_on: [b]}, b: {image: y}}"}
    done = good("take_from_code", model="code", revision=rev("code"), files=more)
    assert done["left"] == [] and "from: a\n    to: b" in space.text("code")
    assert good("find_drift", model="code", files=more)["differences"] == []


def test_a_read_only_studio_refuses_every_write(space, monkeypatch, shop):
    monkeypatch.setenv("ARCH_READ_ONLY", "true")
    settings.cache_clear()
    before, now = space.text("shop"), rev()
    for name, args in {
        "create_model": {"id": "x", "yaml": before},
        "edit_model": {"model": "shop", "edits": [{"op": "describe", "owner": "Me"}], "revision": now},
        "save_model": {"model": "shop", "yaml": before, "revision": now},
        "delete_model": {"model": "shop", "revision": now},
        "take_from_code": {"model": "shop", "revision": now, "path": "code"},
    }.items():
        assert name in WRITES and "read-only" in bad(name, **args)
    assert space.ids() == ["shop"] and space.text("shop") == before
    assert "yaml" in good("edit_model", model="shop", edits=[{"op": "describe", "owner": "Me"}], dry_run=True)


def test_an_id_cannot_leave_the_models_folder(tmp_path):
    for id in ("../out", "a/b", "/etc/x", "A", ""):
        bad("create_model", id=id, yaml="schema: arch-model/v1\nname: T\n")
    assert sorted(p.name for p in tmp_path.rglob("*.arch.yml")) == ["shop.arch.yml"]


# ---- on the running studio


def rpc(client: TestClient, method: str, headers: dict[str, str] | None = None, **params):
    head = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18", **(headers or {})}
    return client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=head)


def test_the_running_studio_serves_the_same_tools(tmp_path):
    config = Settings(models_dir=tmp_path / "models", source_roots=[tmp_path / "code"])
    with TestClient(create_app(config)) as client:
        names = {t["name"] for t in rpc(client, "tools/list").json()["result"]["tools"]}
        assert names == {t.name for t in ask(lambda c: c.list_tools()).tools}
        r = rpc(client, "tools/call", name="list_models", arguments={}).json()["result"]
        assert "shop" in r["content"][0]["text"]
        assert rpc(client, "tools/list", {"Origin": "https://evil.example"}).status_code == 403
        assert rpc(client, "tools/list", {"Host": "evil.example"}).status_code == 400


def test_each_server_reads_its_own_settings(tmp_path):
    empty = build(lambda: Settings(models_dir=tmp_path / "none"))
    assert call("list_models", empty) == (False, "[]")
