"""Extra turns after v1's blocked requests. Never include these in the sample score."""

import pytest


@pytest.mark.parametrize("case_id", [5, 6, 15, 29])
async def test_explicit_change_of_request(case_id, catalog, chat, http, remote_user):
    case = next(row for row in catalog["intents"] if row["id"] == case_id)
    profile = case["profile"]
    auth = await remote_user(**profile)
    send = await chat(auth)
    first = await send(case["text"])
    assert first["kind"] == "clarification" and first["reply"].count("?") == 1
    assert profile["city"] in first["reply"] and "show alternatives" in first["reply"]
    assert not first.get("choices") and not first.get("approval")
    assert [t["name"] for t in first["tools"]] == ["view_cart", "search_restaurants"]

    if case_id == 5:
        assert "₹40 per portion" in first["reply"] and "10 portions" in first["reply"]
        still_blocked = await send("show alternatives")
        assert still_blocked["kind"] == "clarification" and not still_blocked.get("choices")
        assert "10 portions" in still_blocked["reply"]
        # Only this new user request authorizes changing the serving count.
        options = await send("show alternatives for 2")
    else:
        options = await send("show alternatives")

    assert options["kind"] == "suggestions" and options["choices"]
    assert [t["name"] for t in options["tools"]] == ["view_cart", "search_restaurants"]
    qty = 1 if case_id == 6 else 2
    cities = {r["id"]: r["city"] for r in catalog["restaurants"]}
    for dish in options["choices"]:
        assert cities[dish["restaurant_id"]] == profile["city"] and dish["available"]
        assert not set(profile["allergens"]).intersection(dish["allergens"])
        if case_id == 5:
            assert dish["veg_type"] == "veg" and dish["price"] * qty <= profile["budget"]
    assert not (await http.get("/api/cart", headers=auth)).json()["items"]
    preview = await send("Order the first one")
    assert preview["kind"] == "approval" and preview["approval"]["stage"] == "preview"
    (item,) = preview["preview"]["items"]
    assert item["dish_id"] == options["choices"][0]["id"] and item["quantity"] == qty
    assert not (await http.get("/api/orders", headers=auth)).json()
    assert (await send("Yes"))["order"]["status"] == "PLACED"
