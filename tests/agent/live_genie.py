"""Run explicitly with a real local Ollama or configured Groq provider."""


async def test_live_conversation(chat, http, remote_user):
    auth = await remote_user(budget=1000, allergens=["peanut"])
    turn = await chat(auth)

    async def say(text):
        r = await turn(text)
        print(
            text,
            r["kind"],
            r["reply"],
            r["model_usage"],
            [tool["name"] for tool in r["tools"]],
            flush=True,
        )
        return r

    assert (await say("Make it two."))["kind"] == "clarification"
    options = await say("Find Mysore Masala Dosa")
    assert options["model_usage"]["output_tokens"] > 0 and options["kind"] == "suggestions"
    assert all("dosa" in d["name"].lower() for d in options["choices"])
    added = await say("Add the first one")
    assert added["cart"]["items"][0]["quantity"] == 2
    assert (await say("Make it one"))["cart"]["items"][0]["quantity"] == 1
    assert (await say("Show my cart"))["cart"]["items"]
    preview = await say("Order this.")
    assert preview["kind"] == "approval" and preview["preview"]["total"] <= 1000
    assert not (await http.get("/api/orders", headers=auth)).json()
    assert (await say("Yes."))["order"]["status"] == "PLACED"
    assert (await say("Where is my order?"))["order"]["status"] == "PLACED"
    assert (await say("Cancel my order"))["order"]["status"] == "CANCELLED"


async def test_live_preferences(chat):
    turn = await chat(diet="nonveg")
    for text in (
        "Find spicy vegetarian food under ₹300",
        "Find Chinese food, I am allergic to soy",
        "Find North Indian food",
    ):
        r = await turn(text)
        print(text, r["reply"], r["model_usage"], flush=True)
        assert r["model_usage"]["output_tokens"] > 0
        # No open Bengaluru Chinese dish meets all four constraints at the test clock.
        if "Chinese" in text:
            assert r["kind"] == "clarification" and "no eligible match" in r["reply"]
            continue
        assert r["kind"] == "suggestions"
        for item in r["choices"]:
            assert item["price"] <= 300 and item["spice_level"] >= 3 and item["veg_type"] == "veg"
            if "North Indian" in text:
                assert "soy" not in item["allergens"]


async def test_live_menu_swap_and_high_value(chat, http, remote_user):
    auth = await remote_user()
    send = await chat(auth)
    menu = await send("Show me mild dishes on menu R001")
    assert menu["kind"] == "suggestions", menu
    assert menu["model_usage"]["output_tokens"] > 0
    assert [x["name"] for x in menu["tools"]] == ["view_cart", "get_menu"]
    assert all(d["spice_level"] <= 2 and d["restaurant_id"] == "R001" for d in menu["choices"])
    cart = await send("Add the first one")
    assert cart["cart"]["items"][0]["dish_id"] == menu["choices"][0]["id"]
    assert (await send("Remove the last item"))["cart"]["items"] == []
    await send("Add D0005")
    replaced = await send("Replace it with D0003")
    assert replaced["cart"]["items"][0]["dish_id"] == "D0003"
    await send("Make it six")
    quote = await send("Order this")
    assert quote["preview"]["total"] == 2058
    second = await send("Yes")
    assert second["approval"]["stage"] == "high_value"
    assert not (await http.get("/api/orders", headers=auth)).json()
    assert (await send("No"))["kind"] == "declined"
    assert not (await http.get("/api/orders", headers=auth)).json()


async def test_live_composite_request(chat, remote_user, http):
    auth = await remote_user(diet="nonveg")
    send = await chat(auth)
    result = await send(
        "Order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"
    )
    assert result["kind"] == "approval", result
    assert result["model_usage"]["output_tokens"] > 0
    preview = result["preview"]
    assert preview["total"] <= 300 and preview["eta_minutes"] <= 30
    data = (
        await http.get("/api/restaurants/" + preview["restaurant_id"] + "/menu", headers=auth)
    ).json()
    dish = next(d for d in data["dishes"] if d["id"] == preview["items"][0]["dish_id"])
    assert (
        dish["veg_type"] == "veg" and "peanut" not in dish["allergens"] and dish["spice_level"] >= 3
    )
    assert not (await http.get("/api/orders", headers=auth)).json()
