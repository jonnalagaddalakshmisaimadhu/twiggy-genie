"""Regression checks for read-only recovery from a search with no eligible dishes."""

import pytest

from backend.app.agent import provider
from backend.app.agent.catalog import portion_budget


def test_per_portion_limit_includes_existing_lines_and_one_delivery_fee():
    cart = {"budget": 700, "items": [{"quantity": 2, "price_paise": 12300}]}
    assert portion_budget({"budget": 500}, cart, 3, 1950) == (500, 7816)
    assert portion_budget({"budget": 800}, cart, 2, 0) == (700, 22700)
    assert portion_budget({"budget": 0}, cart, 1, 0) == (0, -24600)
    assert portion_budget({}, {"budget": None, "items": []}, 2, 1500) == (None, None)


async def test_wider_search_keeps_filters_and_requires_new_choice(
    chat, http, remote_user, monkeypatch
):
    async def extract(*args):
        return provider.Plan(action="order", query="ravioli", cuisine="Italian")

    monkeypatch.setattr(provider, "interpret", extract)
    auth = await remote_user(diet="nonveg", allergens=["peanut"], budget=700)
    send = await chat(auth)
    first = await send(
        "Order 2 mild vegetarian Italian ravioli without soy under 400 in 45 minutes"
    )
    assert first["kind"] == "clarification" and "₹199.5 per portion" in first["reply"]
    options = await send("Show me other options")
    assert options["kind"] == "suggestions" and options["choices"]
    assert [t["name"] for t in options["tools"]] == ["view_cart", "search_restaurants"]
    for d in options["choices"]:
        assert d["price"] * 2 < 400 and d["eta_minutes"] <= 45
        assert d["veg_type"] == "veg" and d["spice_level"] <= 2
        assert not {"peanut", "soy"}.intersection(d["allergens"])
    assert not (await http.get("/api/cart", headers=auth)).json()["items"]
    assert (await send("yes"))["kind"] == "clarification"
    assert not (await http.get("/api/orders", headers=auth)).json()


async def test_alternatives_respect_existing_cart_and_fee(chat, app):
    app.state.settings.delivery_fee_paise = 1250
    send = await chat(budget=950)
    await send("Add D0001")
    first = await send("Order 2 D9999")
    assert "₹297.25 per portion" in first["reply"]
    options = await send("show alternatives")
    assert options["choices"]
    for d in options["choices"]:
        assert d["restaurant_id"] == "R001" and d["price"] <= 297.25
    assert (await send("Show my cart"))["cart"]["total"] == 355.5


@pytest.mark.parametrize("qty", [0, 101, 1000, -1, 1.5])
async def test_invalid_recovery_quantity_never_writes(chat, qty):
    send = await chat()
    await send("Order D9999")
    result = await send(f"show alternatives for {qty}")
    assert result["code"] == "INVALID_QUANTITY" and not result["tools"]
    assert not (await send("Show my cart"))["cart"]["items"]


async def test_missing_branch_requires_explicit_correction(chat, monkeypatch, catalog):
    async def extract(*args):
        return provider.Plan(action="order", query="dessert")

    monkeypatch.setattr(provider, "interpret", extract)
    send = await chat(diet="nonveg", allergens=["peanut"])
    miss = await send("order from Missing Bistro 7, pick the best")
    assert "exact restaurant" in miss["reply"] and "Bengaluru" in miss["reply"]
    assert not miss.get("choices")
    result = await send("R007")
    assert [t["name"] for t in result["tools"]] == ["view_cart", "get_menu"]
    source = next(r for r in catalog["restaurants"] if r["id"] == "R007")
    assert source["description"] not in result["reply"]
    assert result["choices"]
    for d in result["choices"]:
        assert d["restaurant_id"] == "R007" and "peanut" not in d["allergens"]
    assert not (await send("Show my cart"))["cart"]["items"]
