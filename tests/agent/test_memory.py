from backend.app.agent.catalog import allowed, rank
from backend.app.agent.preferences import Preferences
from backend.app.agent.storage import Turn, claim, release


async def test_personal_history_across_threads(app, user, identity, clock, add, preview):
    async def hints(authorization):
        chat = await claim(app.state, authorization.split()[1], Turn(message="Dinner options"))
        await release(app.state, chat)
        assert "preferences" not in chat.profile and "preferences" not in chat.memory
        return chat.preferences

    owner = user.headers["authorization"]
    assert await hints(owner) == Preferences()
    await add()
    first = (await user.post("orders", json=await preview(approve=True))).json()
    await user.post(f"orders/{first['order_id']}/cancel")
    await add()
    await add("D0005")
    order = (await user.post("orders", json=await preview(approve=True))).json()
    assert await hints(owner) == Preferences()
    clock.advance(300)
    assert (await user.get(f"orders/{order['order_id']}")).json()["status"] == "DELIVERED"
    prefs = await hints(owner)
    assert prefs.dishes == {"D0001": 1, "D0005": 1}
    assert prefs.restaurants.total() == prefs.cuisines.total() == 1
    assert prefs.spend == [62900]  # ₹343 + ₹286, counted once for the two-line order
    assert await hints((await identity())["Authorization"]) == Preferences()


def test_soft_preference_only_after_eligibility():
    prefs = Preferences()
    prefs.dishes["B"] = prefs.restaurants["R"] = prefs.cuisines["Healthy"] = 10
    prefs.spend = [30000, 32000, 90000]
    item = dict(
        id="B",
        restaurant_id="R",
        cuisine="Healthy",
        price=300,
        available=True,
        allergens=["milk"],
        eta_minutes=25,
        rating=4,
    )
    other = item | dict(id="A", restaurant_id="S", cuisine="Chinese")
    assert rank(other) < rank(item)
    assert rank(item, prefs) < rank(other, prefs)
    assert prefs.bonus(item) == 6
    assert prefs.bonus(item | {"price": 500}) == 5
    assert not allowed(item, {"allergens": ["milk"]})
    assert not allowed(item | {"eligible": False}, {})
    assert not allowed(item | {"available": False}, {})
