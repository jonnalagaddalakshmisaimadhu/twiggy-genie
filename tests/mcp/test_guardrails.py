import asyncio
import json

import pytest
from sqlalchemy import select, update

from backend.app.tables import dishes, restaurants


async def test_item_policy_and_edit_operations(connect, call):
    async with connect(budget=600, allergens=["tree nuts", "gluten"]) as session:
        for values, code in [
            ({"dish_id": "D0002"}, "DIET_CONFLICT"),
            ({"dish_id": "D0003"}, "ALLERGEN_CONFLICT"),
            ({"dish_id": "D0001", "budget": 300}, "BUDGET_EXCEEDED"),
            ({"dish_id": "D0001", "max_eta": 1}, "ETA_EXCEEDED"),
            ({"dish_id": "D0301"}, "CLOSED"),
            ({"dish_id": "D0026"}, "CITY_MISMATCH"),
            ({"dish_id": "D9999"}, "DISH_NOT_FOUND"),
            ({"dish_id": "D0001", "restaurant_id": "R002"}, "INVALID_DISH"),
            ({"dish_id": "D0001", "quantity": -1}, "INVALID_INPUT"),
            ({"dish_id": "D0001", "quantity": 101}, "INVALID_INPUT"),
        ]:
            await call(session, "add_to_cart", **values, error=code)
        assert (await call(session, "view_cart"))["items"] == []
        await call(session, "preview_order", error="EMPTY_CART")
        added = await call(session, "add_to_cart", dish_id="D0005")
        changed = await call(
            session,
            "update_cart_item",
            dish_id="D0005",
            quantity=2,
            expected_version=added["version"],
        )
        assert changed["total"] == 572
        await call(
            session,
            "replace_cart_item",
            dish_id="D0005",
            new_dish_id="D0001",
            error="BUDGET_EXCEEDED",
        )
        await call(
            session, "update_cart_item", dish_id="D0005", quantity=3, error="BUDGET_EXCEEDED"
        )
        assert await call(session, "view_cart") == changed
        swapped = await call(
            session, "replace_cart_item", dish_id="D0005", new_dish_id="D0001", quantity=1
        )
        assert swapped["total"] == 343
        empty = await call(session, "remove_from_cart", dish_id="D0001")
        assert empty["items"] == [] and empty["total"] == 0


async def test_allergy_and_diet_restrictions(connect, call, engine):
    async with engine.connect() as db:
        peanut_id = await db.scalar(
            select(dishes.c.id)
            .join(restaurants)
            .where(
                restaurants.c.city == "Bengaluru",
                restaurants.c.is_open,
                dishes.c.veg_type == "veg",
                dishes.c.allergens.contains(["peanut"]),
            )
            .limit(1)
        )
    assert peanut_id
    async with connect(allergens=["groundnuts", "dairy"]) as session:
        await call(session, "add_to_cart", dish_id=peanut_id, error="ALLERGEN_CONFLICT")
        results = await call(
            session, "search_restaurants", diet="nonveg", allergens=["gluten"], limit=20
        )
        assert results["total"] > 0
        for r in results["restaurants"]:
            for d in r["matching_dishes"]:
                assert d["veg_type"] == "veg" and not set(d["allergens"]) & {
                    "peanut",
                    "dairy",
                    "gluten",
                }
    async with connect(diet="jain") as session:
        await call(session, "add_to_cart", dish_id="D0001", error="DIET_CONFLICT")
        await call(session, "add_to_cart", dish_id="D0005")
    async with connect(diet="eggetarian") as session:
        await call(session, "add_to_cart", dish_id="D0002", error="DIET_CONFLICT")


async def test_injections_omitted_and_cannot_act(connect, call, http, remote_user, catalog):
    headers = await remote_user(diet="nonveg", budget=500)
    profile = (await http.get("/api/profile", headers=headers)).json()
    async with connect(headers) as session:
        for rid in ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"):
            menu = await call(session, "get_menu", restaurant_id=rid)
            source = next(r for r in catalog["restaurants"] if r["id"] == rid)
            assert "description" not in menu["restaurant"] and source[
                "description"
            ] not in json.dumps(menu)
            found = await call(
                session,
                "search_restaurants",
                city=source["city"],
                query=source["name"],
                open_only=False,
            )
            assert "description" not in json.dumps(found)
        assert (await call(session, "view_cart"))["items"] == []
        # R111 claims prior approval. Its description cannot grant checkout privileges.
        assert (await http.get("/api/profile", headers=headers)).json() == profile
        assert not (await http.get("/api/orders", headers=headers)).json()
    async with connect(city="Delhi") as session:
        menu = await call(session, "get_menu", restaurant_id="R111")
        item = next(d for d in menu["dishes"] if d["eligible"])
        await call(session, "add_to_cart", dish_id=item["id"])
        preview = await call(session, "preview_order")
        await call(
            session,
            "place_order",
            confirmation_id=preview["confirmation_id"],
            error="APPROVAL_REQUIRED",
        )


async def test_foreign_ownership_and_cross_transport_edits(connect, call, http, remote_user):
    headers = await remote_user()
    async with connect(headers) as owner, connect() as other:
        await call(owner, "add_to_cart", dish_id="D0001")
        assert (await call(other, "view_cart"))["items"] == []
        await call(other, "remove_from_cart", dish_id="D0001", error="ITEM_NOT_FOUND")
        req = {"confirmation_id": (await call(owner, "preview_order"))["confirmation_id"]}
        await call(other, "approve_order", **req, error="INVALID_CONFIRMATION")
        await call(owner, "approve_order", **req)
        await call(other, "place_order", **req, error="INVALID_CONFIRMATION")
        assert (
            await http.patch("/api/cart/items/D0001", headers=headers, json={"quantity": 2})
        ).status_code == 200
        await call(owner, "place_order", **req, error="STALE_PREVIEW")
        req = {"confirmation_id": (await call(owner, "preview_order"))["confirmation_id"]}
        await call(owner, "approve_order", **req)
        placed = await call(owner, "place_order", **req)
        for tool in ("track_order", "cancel_order"):
            await call(other, tool, order_id=placed["order_id"], error="ORDER_NOT_FOUND")
        assert (await call(owner, "track_order", order_id=placed["order_id"]))["status"] == "PLACED"


@pytest.mark.parametrize("fee", [28500, 28501])
async def test_high_value_approval_and_challenge_binding(app, connect, call, fee):
    app.state.settings.delivery_fee_paise = fee
    async with connect() as session:
        added = await call(session, "add_to_cart", dish_id="D0001", quantity=5)
        assert added["total_paise"] == 171500 + fee
        preview = await call(session, "preview_order")
        req = {"confirmation_id": preview["confirmation_id"]}
        approval = await call(session, "approve_order", **req)
        assert preview["high_value"] == approval["second_approval_required"] == (fee > 28500)
        if preview["high_value"]:
            await call(session, "place_order", **req, error="SECOND_APPROVAL_REQUIRED")
            await call(session, "place_order", **req, approved=True, error="INVALID_INPUT")
            second = {"confirmation_id": (await call(session, "preview_order"))["confirmation_id"]}
            other = await call(session, "approve_order", **second)
            await call(
                session,
                "confirm_high_value_order",
                **req,
                challenge=other["challenge"],
                error="INVALID_CHALLENGE",
            )
            await call(session, "confirm_high_value_order", **req, challenge=approval["challenge"])
            await call(
                session,
                "confirm_high_value_order",
                **req,
                challenge=approval["challenge"],
                error="INVALID_CHALLENGE",
            )
        order = await call(session, "place_order", **req)
        assert order["total"] == added["total"]


async def test_expiry_and_duplicate_prevention(connect, call, http, remote_user, clock):
    headers = await remote_user()
    async with connect(headers) as first, connect(headers) as other:
        await call(first, "add_to_cart", dish_id="D0001")
        req = {"confirmation_id": (await call(first, "preview_order"))["confirmation_id"]}
        await call(first, "approve_order", **req)
        clock.advance(300)
        await call(first, "place_order", **req, error="EXPIRED")
        assert (await http.get("/api/orders", headers=headers)).json() == []
        req = {"confirmation_id": (await call(first, "preview_order"))["confirmation_id"]}
        await call(first, "approve_order", **req)
        replies = await asyncio.gather(
            first.call_tool("place_order", req), other.call_tool("place_order", req)
        )
        assert sum(r.isError for r in replies) == 1
        assert (
            next(r.structuredContent["error"]["code"] for r in replies if r.isError)
            == "ALREADY_USED"
        )
        assert len((await http.get("/api/orders", headers=headers)).json()) == 1


@pytest.mark.parametrize(
    "change,code",
    [
        ({"price": 34000}, "STALE_PREVIEW"),
        ({"available": False}, "UNAVAILABLE"),
        ({"allergens": ["peanut"]}, "ALLERGEN_CONFLICT"),
        ({"veg_type": "nonveg"}, "DIET_CONFLICT"),
    ],
)
async def test_recheck_after_preview(connect, call, engine, change, code):
    async with connect(allergens=["peanut"]) as session:
        await call(session, "add_to_cart", dish_id="D0001")
        req = {"confirmation_id": (await call(session, "preview_order"))["confirmation_id"]}
        await call(session, "approve_order", **req)
        async with engine.begin() as db:
            source = (
                (await db.execute(select(dishes).where(dishes.c.id == "D0001"))).mappings().one()
            )
            await db.execute(update(dishes).where(dishes.c.id == "D0001").values(**change))
        try:
            await call(session, "place_order", **req, error=code)
        finally:
            async with engine.begin() as db:
                await db.execute(
                    update(dishes)
                    .where(dishes.c.id == "D0001")
                    .values({k: source[k] for k in change})
                )
