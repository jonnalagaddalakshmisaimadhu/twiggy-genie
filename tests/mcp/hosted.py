"""Opt-in production checks. Only use synthetic sessions on a known release host."""

import asyncio
import json
import os
from contextlib import asynccontextmanager

import httpx
import pytest

SITES = {
    "vercel": "https://twiggy-genie-blue.vercel.app",
    "render": "https://twiggy-genie-api-sv1b.onrender.com",
}
SITE = SITES[os.environ.get("TWIGGY_CHECK_SITE", "vercel")]
ACCEPT = {"Accept": "application/json, text/event-stream"}
PROFILE = {"city": "Bengaluru", "diet": "veg", "allergens": ["peanuts"], "budget": 500}


@pytest.fixture
def base_url():
    return SITE


@pytest.fixture
async def http(base_url, ready_site):
    async with httpx.AsyncClient(
        base_url=base_url,
        transport=httpx.AsyncHTTPTransport(retries=2),
        timeout=httpx.Timeout(120, connect=8),
        follow_redirects=False,
    ) as client:
        yield client


@pytest.fixture(scope="session")
async def ready_site():
    """Wait for a sleeping service before creating any user or sending a write."""
    async with httpx.AsyncClient(base_url=SITE, timeout=httpx.Timeout(65, connect=12)) as client:
        for attempt in range(3):
            try:
                response = await client.get("/ready")
            except httpx.TransportError:
                if attempt == 2:
                    raise
            else:
                if response.status_code not in (502, 503, 504) or attempt == 2:
                    response.raise_for_status()
                    assert response.json() == {
                        "status": "ready",
                        "restaurants": 120,
                        "dishes": 3000,
                    }
                    return
            await asyncio.sleep(3)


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
    home = await http.get("/")
    assert home.status_code == 200 and "Twiggy Genie" in home.text
    assert home.headers["x-frame-options"] == "DENY"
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


async def test_hosted_checkout_boundaries(http, connect, call):
    """Use synthetic carts only. Never give the final high-value approval."""
    profile = PROFILE | {"budget": 2500, "allergens": ["tree nuts", "gluten"]}
    async with evaluator(http, profile) as owner, evaluator(http, PROFILE) as guest:
        async with connect(owner) as a, connect(guest) as b:
            for rid in ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"):
                menu = await call(a, "get_menu", restaurant_id=rid)
                assert "description" not in menu["restaurant"]
            if not (await call(a, "get_menu", restaurant_id="R001"))["restaurant"]["is_open"]:
                await call(a, "add_to_cart", dish_id="D0001", error="CLOSED")
                pytest.skip("Run during R001 service hours to exercise checkout")
            for dish, options, error in [
                ("D0002", {}, "DIET_CONFLICT"),
                ("D0003", {}, "ALLERGEN_CONFLICT"),
                ("D0001", {"budget": 300}, "BUDGET_EXCEEDED"),
                ("D0001", {"max_eta": 1}, "ETA_EXCEEDED"),
            ]:
                await call(a, "add_to_cart", dish_id=dish, error=error, **options)
            assert not (await call(a, "view_cart"))["items"]
            assert (await call(a, "add_to_cart", dish_id="D0001"))["total"] == 343
            assert not (await call(b, "view_cart"))["items"]
            first = {"confirmation_id": (await call(a, "preview_order"))["confirmation_id"]}
            await call(a, "place_order", error="APPROVAL_REQUIRED", **first)
            await call(b, "approve_order", error="INVALID_CONFIRMATION", **first)
            await call(a, "approve_order", **first)
            await call(b, "place_order", error="INVALID_CONFIRMATION", **first)
            await call(a, "update_cart_item", dish_id="D0001", quantity=6)
            await call(a, "place_order", error="STALE_PREVIEW", **first)
            preview = await call(a, "preview_order")
            assert preview["total"] == 2058 and preview["high_value"]
            second = {"confirmation_id": preview["confirmation_id"]}
            assert (await call(a, "approve_order", **second))["second_approval_required"]
            await call(a, "place_order", error="SECOND_APPROVAL_REQUIRED", **second)
            await call(a, "remove_from_cart", dish_id="D0001")
        for user in (owner, guest):
            assert (await http.get("/api/orders", headers=user)).json() == []
            assert not (await http.get("/api/cart", headers=user)).json()["items"]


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
