import asyncio

import pytest


@pytest.mark.parametrize(
    "values,code",
    [
        ({"dish_id": "D9999"}, "DISH_NOT_FOUND"),
        ({"dish_id": "D0002"}, "DIET_CONFLICT"),
        ({"dish_id": "D0026"}, "CITY_MISMATCH"),
        ({"dish_id": "D0301"}, "CLOSED"),
        ({"restaurant_id": "R002"}, "INVALID_DISH"),
        ({"quantity": -1}, "INVALID_INPUT"),
        ({"quantity": 0}, "INVALID_INPUT"),
        ({"quantity": 101}, "INVALID_INPUT"),
        ({"quantity": True}, "INVALID_INPUT"),
        ({"price": 2}, "INVALID_INPUT"),
        ({"user_id": "other"}, "INVALID_INPUT"),
        ({"budget": 342}, "BUDGET_EXCEEDED"),
        ({"max_eta": 1}, "ETA_EXCEEDED"),
    ],
)
async def test_invalid_items_never_mutate(user, add, values, code):
    res = await add(**values)
    assert res.json()["error"]["code"] == code, res.text
    assert (await user.get("cart")).json()["items"] == []


async def test_cart_totals_replacement_and_removal(user, add):
    res = (await add("D0001", restaurant_id="R001")).json()
    assert res["total"] == 343 and res["version"] == 1
    assert (await add("D0151")).json()["error"]["code"] == "MIXED_RESTAURANTS"
    other = (await add("D0003")).json()
    assert other["subtotal"] == 686 and other["eta_minutes"] == res["eta_minutes"]
    changed = (
        await user.patch("cart/items/D0001", json={"quantity": 2, "expected_version": 2})
    ).json()
    assert changed["total"] == 1029 and changed["version"] == 3
    assert (
        await user.patch("cart/items/D0001", json={"quantity": 3, "expected_version": 2})
    ).status_code == 409
    swapped = (await user.put("cart/items/D0001", json={"dish_id": "D0005"})).json()
    assert swapped["total"] == 343 + 2 * 286 and swapped["eta_minutes"] == res["eta_minutes"] + 20
    assert (await user.delete("cart/items/D0001")).status_code == 404
    assert (await user.delete("cart/items/D0003")).json()["total"] == 572
    empty = (await user.delete("cart/items/D0005")).json()
    assert empty["items"] == [] and empty["total"] == empty["fees"] == 0
    assert (await user.post("orders/preview", json={})).status_code == 409


async def test_budget_limits(user, identity, add, app):
    user.headers.update(await identity(budget=343))
    app.state.settings.delivery_fee_paise = 1
    assert (await add(budget=600)).json()["error"]["code"] == "BUDGET_EXCEEDED"
    app.state.settings.delivery_fee_paise = 0
    assert (await add("D0005", budget=300)).status_code == 200
    assert (await user.patch("cart/items/D0005", json={"quantity": 2})).status_code == 409
    assert (await user.put("cart/items/D0005", json={"dish_id": "D0001"})).status_code == 409
    assert (await user.get("cart")).json()["total"] == 286
    assert (await user.post("orders/preview", json={"budget": 285})).status_code == 409
    assert (await user.get("cart")).json()["budget"] == 300


async def test_profile_change_revalidates_cart(user, add, profile):
    assert (await add("D0003")).status_code == 200
    assert (
        await user.put("profile", json=profile | {"allergens": ["Tree Nuts", "gluten"]})
    ).status_code == 200
    assert (await user.post("orders/preview", json={})).json()["error"][
        "code"
    ] == "ALLERGEN_CONFLICT"
    assert (await user.delete("cart/items/D0003")).status_code == 200
    assert (await add("D0003")).json()["error"]["code"] == "ALLERGEN_CONFLICT"


async def test_concurrent_adds(user, add):
    responses = await asyncio.gather(*(add() for _ in range(5)))
    assert all(r.status_code == 200 for r in responses)
    view = (await user.get("cart")).json()
    assert view["version"] == 5 and view["items"][0]["quantity"] == 5
    assert (await add(quantity=96)).status_code == 422


async def test_isolation(user, identity, add, preview):
    await add()
    ticket = await preview()
    other = await identity()
    assert (await user.get("cart", headers=other)).json()["items"] == []
    assert (await user.delete("cart/items/D0001", headers=other)).status_code == 404
    assert (await user.post("orders/approve", headers=other, json=ticket)).status_code == 404
    assert (await user.post("orders/approve", json=ticket)).status_code == 200
    assert (await user.post("orders", headers=other, json=ticket)).status_code == 404
    oid = (await user.post("orders", json=ticket)).json()["order_id"]
    assert (await user.get(f"orders/{oid}", headers=other)).status_code == 404
    assert (await user.post(f"orders/{oid}/cancel", headers=other)).status_code == 404
    assert (await user.get("orders", headers=other)).json() == []
    assert (await user.get(f"orders/{oid}")).json()["status"] == "PLACED"
