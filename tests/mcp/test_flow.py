import json
import secrets
from dataclasses import replace

import jsonschema

from backend.app.mcp import contracts
from backend.app.mcp.tools import TOOLS

MANDATORY = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
EXTRAS = {
    "approve_order",
    "confirm_high_value_order",
    "update_cart_item",
    "replace_cart_item",
    "remove_from_cart",
}


async def test_sdk_discovery_and_order(connect, call, http, remote_user):
    headers = await remote_user(budget=500, allergens=["peanuts"])
    async with connect(headers) as session:
        tools = (await session.list_tools()).tools
        assert MANDATORY | EXTRAS == {t.name for t in tools}
        for t in tools:
            assert t.description and t.inputSchema["additionalProperties"] is False
            assert "user_id" not in t.inputSchema["properties"]
            for s in (t.inputSchema, t.outputSchema):
                assert s["type"] == "object" and "properties" in s
                jsonschema.Draft202012Validator.check_schema(s)
        search = await call(
            session,
            "search_restaurants",
            query="Mysore Masala Dosa",
            city="Bengaluru",
            max_price=350,
            min_spice=4,
            diet="veg",
        )
        assert any(r["id"] == "R001" for r in search["restaurants"])
        menu = await call(session, "get_menu", restaurant_id="R001")
        assert menu["dishes"][0]["id"] == "D0001" and menu["dishes"][0]["eligible"]
        added = await call(
            session, "add_to_cart", dish_id="D0001", restaurant_id="R001", quantity=1
        )
        assert added["total"] == 343
        assert (await call(session, "view_cart")) == added
        assert (await http.get("/api/cart", headers=headers)).json() == added
        preview = await call(session, "preview_order")
        assert preview["approval_required"] and preview["total"] == added["total"]
        ticket = {"confirmation_id": preview["confirmation_id"]}
        await call(session, "place_order", error="APPROVAL_REQUIRED", **ticket)
        await call(session, "approve_order", **ticket)
        order = await call(session, "place_order", **ticket)
        assert order["status"] == "PLACED" and order["items"][0]["dish_id"] == "D0001"
        await call(session, "place_order", error="ALREADY_USED", **ticket)
        assert (await call(session, "track_order", order_id=order["order_id"])) == order
        cancelled = await call(session, "cancel_order", order_id=order["order_id"])
        assert cancelled["status"] == "CANCELLED"
        await call(session, "cancel_order", order_id=order["order_id"], error="CANNOT_CANCEL")
        assert len((await http.get("/api/orders", headers=headers)).json()) == 1


async def test_typed_inputs_and_sanitized_errors(connect, call):
    async with connect() as session:
        for tool in MANDATORY | EXTRAS:
            data = await call(session, tool, error="INVALID_INPUT", user_id="do-not-echo")
            assert "do-not-echo" not in json.dumps(data)
        for tool in ("place_order", "add_to_cart", "get_menu", "track_order", "cancel_order"):
            await call(session, tool, error="INVALID_INPUT")
        await call(session, "add_to_cart", dish_id="D0001", quantity="2", error="INVALID_INPUT")
        await call(session, "place_order", confirmation_id="x" * 43, error="INVALID_CONFIRMATION")
        await call(session, "add_to_cart", dish_id="D0001", price=1, error="INVALID_INPUT")
        await call(session, "view_cart", approved=True, error="INVALID_INPUT")
        assert (await call(session, "view_cart"))["items"] == []


async def test_login_and_signup_sessions_share_one_cart(connect, call, http, profile):
    login = {"email": f"{secrets.token_hex(10)}@example.com", "password": secrets.token_urlsafe()}
    signup = await http.post(
        "/api/auth/signup", json=login | profile | {"name": "Test", "address": "Sample Road"}
    )
    assert signup.status_code == 201
    async with connect({"Authorization": "Bearer " + signup.json()["token"]}) as session:
        added = await call(session, "add_to_cart", dish_id="D0001")
    signed_in = await http.post("/api/auth/login", json=login)
    assert signed_in.status_code == 200
    async with connect({"Authorization": "Bearer " + signed_in.json()["token"]}) as session:
        assert await call(session, "view_cart") == added


async def test_response_validation_rolls_back_write(connect, call, monkeypatch):
    async with connect() as session:
        # Introduce a contract mismatch after the real cart service writes its rows.
        broken = replace(TOOLS["add_to_cart"], response=contracts.Order)
        monkeypatch.setitem(TOOLS, "add_to_cart", broken)
        await call(session, "add_to_cart", dish_id="D0001", error="INTERNAL_ERROR")
        cart = await call(session, "view_cart")
        assert cart["cart_id"] is None and cart["items"] == []
