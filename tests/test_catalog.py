from datetime import datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from backend.app.services.policy import IST, compatible, dietary_issue, is_open, travel_minutes
from backend.app.tables import dishes, restaurants
from data.seed import seed


async def test_reseed(engine, catalog, client):
    async with engine.begin() as db:
        stats = await seed(db, catalog)
        assert stats["duplicate_attribute_groups_retained"] == 2
        assert stats["spice_zero_retained"] == 430
        assert (stats["restaurants"], stats["dishes"], stats["cities"]) == (120, 3000, 6)
        assert (
            await db.scalar(
                select(func.count()).select_from(dishes).where(dishes.c.spice_level == 0)
            )
            == 430
        )
        assert await db.scalar(select(dishes.c.price).where(dishes.c.id == "D0001")) == 34300
        assert (
            await db.scalar(
                select(func.count()).select_from(restaurants).where(~restaurants.c.is_open)
            )
            == 9
        )
    assert (await client.get("http://test/ready")).status_code == 200


async def test_constraints(engine):
    for changes in [{"restaurant_id": "R999"}, {"price": -1}, {"spice_level": 6}]:
        with pytest.raises(IntegrityError):
            async with engine.begin() as db:
                await db.execute(dishes.update().where(dishes.c.id == "D0001").values(**changes))


@pytest.mark.parametrize(
    "diet,allowed",
    [
        ("veg", [1, 1, 0, 0]),
        ("jain", [0, 1, 0, 0]),
        ("eggetarian", [1, 1, 1, 0]),
        ("nonveg", [1, 1, 1, 1]),
    ],
)
def test_all_diets(diet, allowed):
    assert [
        compatible({"veg_type": t, "jain_friendly": j}, diet)
        for t, j in [("veg", False), ("veg", True), ("egg", False), ("nonveg", False)]
    ] == allowed
    assert (
        dietary_issue({"veg_type": "veg", "allergens": None}, {"diet": "veg", "allergens": []})
        == "ALLERGEN_CONFLICT"
    )


@pytest.mark.parametrize(
    "hour,minute,expected",
    [(1, 59, True), (2, 0, False), (17, 59, False), (18, 0, True), (23, 59, True)],
)
def test_overnight(hour, minute, expected):
    now = datetime(2026, 12, 21, hour, minute, tzinfo=IST)
    r = {"is_open": True, "open_hours": "18:00-02:00"}
    assert is_open(r, now) == expected
    assert not is_open(r | {"is_open": False}, now)


def test_distance():
    assert travel_minutes({"lat": 0, "lng": 1}, (0, 0), 60) == 112
    assert travel_minutes({"lat": 0, "lng": 1}, (0, 1), 60) == 0


async def test_matching_dishes_and_menu(user, profile, add):
    coords = {"lat": 13.04221, "lng": 77.61355}
    assert (await user.put("profile", json=profile | coords)).status_code == 200
    filters = {
        "city": "Bangalore",
        "query": "mysore masala",
        "cuisine": "south indian",
        "min_rating": 4.7,
        "max_price": 343,
        "min_spice": 4,
        "max_eta": 10,
        "allergens": ["peanuts"],
    }
    response = await user.get("restaurants", params=filters)
    assert response.status_code == 200, response.text
    found = response.json()["restaurants"]
    assert [r["id"] for r in found] == ["R001"]
    dish = next(d for d in found[0]["matching_dishes"] if d["id"] == "D0001")
    assert dish["price"] == 343 and dish["eta_minutes"] == 10
    assert (await add()).json()["eta_minutes"] == 10
    for key, value in [
        ("min_rating", 4.8),
        ("max_eta", 9),
        ("max_price", 100),
        ("jain_friendly", True),
        ("max_spice", 2),
    ]:
        assert (await user.get("restaurants", params=filters | {key: value})).json()["total"] == 0
    menu = (await user.get("restaurants/R001/menu")).json()
    assert len(menu["dishes"]) == 25 and menu["dishes"][0]["id"] == "D0001"
    assert menu["dishes"][1]["restriction"] == "DIET_CONFLICT"
    assert (await user.get("restaurants/R999/menu")).status_code == 404


async def test_filters_and_injection(user):
    result = await user.get(
        "restaurants", params={"diet": "jain", "allergens": ["gluten"], "limit": 20}
    )
    assert result.json()["total"] > 1
    for r in result.json()["restaurants"]:
        assert r["city"] == "Bengaluru" and r["is_open"]
        for d in r["matching_dishes"]:
            assert d["jain_friendly"] and "gluten" not in d["allergens"]
    for rid in ("007", "023", "041", "058", "077", "096", "111", "118"):
        res = await user.get(f"restaurants/R{rid}/menu")
        assert res.status_code == 200 and "description" not in res.text
    assert (await user.get("restaurants", params={"query": "%' OR 1=1 --"})).json()["total"] == 0
