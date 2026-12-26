import asyncio
import socket

import httpx
import pytest

from backend.app.agent import provider
from backend.app.agent.mcp_client import CommerceClient
from backend.app.config import Problem


@pytest.mark.parametrize(
    "status,code", [(429, "PROVIDER_LIMIT"), (500, "PROVIDER_UNAVAILABLE"), (200, "INVALID_PLAN")]
)
async def test_provider_problems(monkeypatch, app, status, code):
    async def failed(*args, **kwargs):
        return httpx.Response(
            status, json={"thinking": "private"}, request=httpx.Request("POST", "http://localhost")
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", failed)
    with pytest.raises(Problem) as e:
        await provider.interpret(app.state.settings, "Find something", {})
    assert e.value.code == code and "private" not in e.value.message


async def test_failed_provider_has_no_effects(chat, http, remote_user, monkeypatch):
    async def unavailable(*args):
        raise Problem("PROVIDER_UNAVAILABLE", "Cannot reach the provider.")

    monkeypatch.setattr(provider, "interpret", unavailable)
    auth = await remote_user()
    send = await chat(auth)
    failed = await send("Can you find me a light dinner?")
    assert failed["code"] == "PROVIDER_UNAVAILABLE" and not failed["tools"]
    assert (await send("show my cart"))["cart"]["items"] == []
    assert not (await http.get("/api/orders", headers=auth)).json()


async def test_rate_limited_search_is_read_only(chat, http, remote_user, monkeypatch):
    async def limited(*args):
        raise Problem("PROVIDER_LIMIT", "Busy")

    monkeypatch.setattr(provider, "interpret", limited)
    auth = await remote_user(budget=1000, diet="veg")
    send = await chat(auth)
    ambiguous = await send("Vegetarian lunch without sesame")
    assert ambiguous["kind"] == "clarification" and not ambiguous["tools"]
    result = await send("Order two masala dosa under 800 without peanuts")
    assert result["kind"] == "suggestions" and result["choices"]
    assert result["model_usage"]["fallback"] == "catalog_search"
    assert "catalog search only" in result["reply"]
    assert [tool["name"] for tool in result["tools"]] == ["view_cart", "search_restaurants"]
    for item in result["choices"]:
        assert "masala dosa" in item["name"].lower()
        assert "peanut" not in item["allergens"] and item["veg_type"] == "veg"
        assert item["price"] * 2 < 800
    assert not (await http.get("/api/cart", headers=auth)).json()["items"]
    added = await send("Add the first one")
    assert added["cart"]["items"][0]["quantity"] == 2
    assert (await send("Checkout"))["kind"] == "approval"
    assert not (await http.get("/api/orders", headers=auth)).json()


@pytest.mark.parametrize(
    "text",
    [
        "buy without sesame",
        "approve the meal",
        "order 2 dosa for three",
        "under 300 or under 500",
        "pay for dinner",
        "add 500 samosas",
    ],
)
def test_limited_search_rejects_uncertain_input(text):
    from backend.app.agent.routing import limited_search

    assert limited_search(text).action == "clarify"


async def test_disconnected_mcp_recovers(app, chat):
    send = await chat()
    settings = app.state.settings
    live_url = settings.genie_mcp_url
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        settings.genie_mcp_url = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        result = await send("Add D0001")
    assert result["code"] == "MCP_UNAVAILABLE"
    settings.genie_mcp_url = live_url
    assert (await send("Show my cart"))["cart"]["items"] == []


async def test_timeout_releases_turn(app, chat, monkeypatch):
    async def slow(*args):
        await asyncio.sleep(8)

    monkeypatch.setattr(provider, "interpret", slow)
    app.state.settings.genie_timeout = 3
    send = await chat()
    assert (await send("Find lunch"))["code"] == "TURN_TIMEOUT"
    assert (await send("Show my cart"))["cart"]["items"] == []


async def test_tool_timeout_never_retries_write():
    class Session:
        calls = 0

        async def call_tool(self, *args):
            self.calls += 1
            raise TimeoutError

    session = Session()
    tools = CommerceClient(session, 1, [], lambda *args: None)
    with pytest.raises(Problem) as error:
        await tools.call("add_to_cart", dish_id="D0001")
    assert error.value.code == "TOOL_UNAVAILABLE" and session.calls == 1
    with pytest.raises(Problem) as error:
        await tools.call("view_cart")
    assert error.value.code == "TOOL_LIMIT" and session.calls == 1


async def test_stream_disconnect_releases_thread(chat, http, remote_user, monkeypatch):
    started = asyncio.Event()
    interrupted = asyncio.Event()

    async def wait_for_disconnect(*args):
        started.set()
        try:
            await asyncio.sleep(20)
        finally:
            interrupted.set()

    monkeypatch.setattr(provider, "interpret", wait_for_disconnect)
    auth = await remote_user()
    send = await chat(auth)
    await send("Add D0001")
    preview = await send("Order this")
    async with http.stream(
        "POST",
        "/api/chat/stream",
        headers=auth,
        json={"message": "Find lunch", "thread_id": preview["thread_id"]},
    ) as res:
        assert res.status_code == 200
        lines = res.aiter_lines()
        assert await anext(lines) == "event: thread"
        await asyncio.wait_for(started.wait(), 10)
    await asyncio.wait_for(interrupted.wait(), 10)
    async with asyncio.timeout(8):
        while True:
            retry = await http.post(
                "/api/chat",
                headers=auth,
                json={"message": "yes", "thread_id": preview["thread_id"]},
            )
            if retry.status_code != 409:
                break
            await asyncio.sleep(0.1)
    assert retry.json()["kind"] == "clarification"
    assert not (await http.get("/api/orders", headers=auth)).json()
