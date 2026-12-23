"""Opt-in Vercel checks. Use only synthetic evaluator sessions, never real accounts."""

import json
from contextlib import asynccontextmanager

import httpx
import pytest

SITE = "https://twiggy-genie-blue.vercel.app"
ACCEPT = {"Accept": "application/json, text/event-stream"}
PROFILE = {"city": "Bengaluru", "diet": "veg", "allergens": ["peanuts"], "budget": 500}


@pytest.fixture
def base_url():
    return SITE


@pytest.fixture
async def http(base_url):
    async with httpx.AsyncClient(
        base_url=base_url,
        transport=httpx.AsyncHTTPTransport(retries=2),
        timeout=httpx.Timeout(120, connect=8),
        follow_redirects=False,
    ) as client:
        yield client


@asynccontextmanager
async def evaluator(http, profile):
    response = await http.post("/api/eval/token", json=profile)
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    data = response.json()
    if list(data) != ["token"] or not isinstance(data["token"], str) or not data["token"]:
        pytest.fail("Invalid token response")
    headers = {"Authorization": "Bearer " + data["token"]}
    try:
        yield headers
    finally:
        assert (await http.post("/api/auth/logout", headers=headers)).status_code == 204


async def test_public_contract(http, connect, call):
    assert (await http.get("/")).status_code == 200
    assert (await http.get("/health")).json()["status"] == "ok"
    assert (await http.get("/ready")).json() == {
        "status": "ready",
        "restaurants": 120,
        "dishes": 3000,
    }
    listing = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    assert (await http.post("/mcp", headers=ACCEPT, json=listing)).status_code == 401
    async with evaluator(http, PROFILE) as headers:
        for origin, status in [(SITE, 200), ("https://untrusted.example", 403)]:
            result = await http.post(
                "/mcp", headers=ACCEPT | headers | {"Origin": origin}, json=listing
            )
            assert result.status_code == status
            assert "no-store" in result.headers["cache-control"]
        async with connect(headers) as session:
            from backend.app.mcp.tools import TOOLS

            tools = (await session.list_tools()).tools
            assert {tool.name for tool in tools} == set(TOOLS)
            assert all(tool.inputSchema and tool.outputSchema for tool in tools)
            menu = await call(session, "get_menu", restaurant_id="R001")
            assert any(d["id"] == "D0001" for d in menu["dishes"])
            if not menu["restaurant"]["is_open"]:
                await call(session, "add_to_cart", dish_id="D0001", error="CLOSED")
            assert not (await call(session, "view_cart"))["items"]
            await call(session, "place_order", error="INVALID_INPUT")
        chat = await http.post(
            "/api/chat/stream", headers=headers, json={"message": "Show my cart"}
        )
        assert chat.status_code == 200 and chat.headers["content-type"].startswith(
            "text/event-stream"
        )
        events = [line[6:].strip() for line in chat.text.splitlines() if line.startswith("event:")]
        assert events[0] == "thread" and events[-1] == "done" and "tool_result" in events
        assert (await http.get("/api/orders", headers=headers)).json() == []
    assert (await http.post("/mcp", headers=ACCEPT | headers, json=listing)).status_code == 401


async def test_all_sample_profiles(http, catalog):
    """Check each profile's API and MCP access. This is separate from task scoring."""
    assert len(catalog["intents"]) == 40
    for case in catalog["intents"]:
        profile = case["profile"]
        async with evaluator(http, profile) as headers:
            actual = (await http.get("/api/profile", headers=headers)).raise_for_status().json()
            assert (actual["city"], actual["diet"]) == (profile["city"], profile["diet"])
            response = await http.post(
                "/mcp",
                headers=ACCEPT | headers,
                json={
                    "jsonrpc": "2.0",
                    "id": case["id"],
                    "method": "tools/call",
                    "params": {"name": "view_cart", "arguments": {}},
                },
            )
            assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
            frames = [
                json.loads(line[5:])
                for line in response.text.splitlines()
                if line.startswith("data:")
            ]
            assert len(frames) == 1 and frames[0]["id"] == case["id"]
            assert frames[0]["result"]["structuredContent"]["items"] == []
