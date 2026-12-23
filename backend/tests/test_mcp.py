import asyncio
import json

import pytest
from mcp import Client

from archstudio.config import settings
from archstudio.mcp_server import server


@pytest.fixture(autouse=True)
def roots(tmp_path, monkeypatch, shop):
    from archstudio.store import Workspace

    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "compose.yml").write_text("services: {api: {image: x}, extra: {image: y}}")
    monkeypatch.setenv("ARCH_MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.setenv("ARCH_SOURCE_ROOTS", str(tmp_path / "code"))
    settings.cache_clear()
    Workspace(tmp_path / "models").create("shop", shop)
    yield
    settings.cache_clear()


def call(name: str, **args):
    async def go():
        async with Client(server) as c:
            return await c.call_tool(name, args)

    r = asyncio.run(go())
    return r.is_error, "\n".join(getattr(x, "text", "") for x in r.content)


def test_every_tool_only_reads():
    async def go():
        async with Client(server) as c:
            return (await c.list_tools()).tools

    tools = asyncio.run(go())
    assert len(tools) == 9
    assert all(t.annotations and t.annotations.read_only_hint and t.description for t in tools)


def test_an_agent_can_find_read_check_and_generate():
    assert "shop" in call("list_models")[1]
    assert call("get_model", model="shop")[1].startswith("schema: arch-model/v1")
    assert json.loads(call("check_model", model="shop")[1])["findings"] == []
    assert "flowchart" in call("generate_files", model="shop", generator="mermaid", options={"view": "context"})[1]
    assert "services" not in call("extract_model", path="code")[1]
    assert "undocumented" in call("find_drift", model="shop", path="code")[1]


def test_mistakes_are_explained():
    error, text = call("get_model", model="gone")
    assert error and "list_models" in text
    error, text = call("generate_files", model="shop", generator="x")
    assert error and "mermaid" in text
    error, text = call("extract_model", path="etc")
    assert error and "code" in text
    error, text = call("check_model", model="schema: arch-model/v1\nname: T\nelements: [{id: A}]")
    assert error and "elements[0].id" in text
