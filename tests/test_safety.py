import pytest
from sqlalchemy import select, update

from backend.app.services.policy import dietary_issue
from backend.app.tables import dishes, restaurants


@pytest.mark.parametrize(
    "diet,allergens,kind,flag,allergy,code",
    [
        ("jain", [], "veg", False, None, "DIET_CONFLICT"),
        ("eggetarian", [], "nonveg", False, None, "DIET_CONFLICT"),
        ("eggetarian", [], "egg", False, None, None),
        ("veg", ["groundnuts", "soy"], "veg", False, "peanut", "ALLERGEN_CONFLICT"),
        ("nonveg", ["eggs"], "egg", False, "egg", "ALLERGEN_CONFLICT"),
    ],
)
async def test_actual_diet_and_allergen_checks(
    engine, user, identity, add, diet, allergens, kind, flag, allergy, code
):
    query = (
        select(dishes.c.id, restaurants.c.city)
        .join(restaurants)
        .where(
            dishes.c.veg_type == kind,
            dishes.c.jain_friendly == flag,
            restaurants.c.is_open,
            restaurants.c.open_hours == "10:00-23:00",
        )
    )
    if allergy:
        query = query.where(dishes.c.allergens.contains([allergy]))
    async with engine.connect() as db:
        dish, city = (await db.execute(query.order_by(dishes.c.id).limit(1))).one()
    user.headers.update(await identity(city=city, diet=diet, allergens=allergens))
    result = await add(dish)
    if code:
        assert result.json()["error"]["code"] == code
        assert not (await user.get("cart")).json()["items"]
    else:
        assert result.status_code == 200


def test_unsupported_declaration_fails_closed():
    assert (
        dietary_issue(
            {"veg_type": "veg", "allergens": ["unknown"]}, {"diet": "veg", "allergens": []}
        )
        == "ALLERGEN_CONFLICT"
    )


async def test_safety_changes_after_approval(engine, user, identity, add, preview):
    user.headers.update(await identity(allergens=["peanut"]))
    assert (await add()).status_code == 200
    ticket = await preview(approve=True)
    async with engine.begin() as db:
        await db.execute(update(dishes).where(dishes.c.id == "D0001").values(allergens=["peanut"]))
    try:
        response = await user.post("orders", json=ticket)
        assert response.json()["error"]["code"] == "ALLERGEN_CONFLICT"
        assert not (await user.get("orders")).json()
    finally:
        async with engine.begin() as db:
            await db.execute(update(dishes).where(dishes.c.id == "D0001").values(allergens=[]))


async def test_menu_changes_at_closing(user, add, preview, clock):
    clock.advance(10 * 3600 + 29 * 60)
    assert (await add()).status_code == 200
    ticket = await preview(approve=True)
    clock.advance(60)
    assert (await user.post("orders", json=ticket)).json()["error"]["code"] == "CLOSED"
    assert (await user.get("restaurants")).json()["total"] == 0
    closed = await user.get("restaurants", params={"open_only": False})
    assert closed.json()["total"] > 0 and all(
        not r["is_open"] for r in closed.json()["restaurants"]
    )
