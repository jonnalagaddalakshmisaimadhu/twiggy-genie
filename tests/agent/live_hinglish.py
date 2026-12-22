"""Real mixed-language conversation with Ollama and MCP."""


async def test_hinglish_discovery_and_checkout(chat, remote_user, http):
    auth = await remote_user(diet="nonveg", allergens=["peanut"])
    say = await chat(auth)
    answer = await say("Mujhe 300 rupees ke andar spicy veg khana chahiye.")
    assert answer["kind"] == "suggestions" and answer["model_usage"]["output_tokens"] > 0
    for d in answer["choices"]:
        assert (
            d["veg_type"] == "veg"
            and d["price"] <= 300
            and d["spice_level"] >= 3
            and "peanut" not in d["allergens"]
        )
    added = await say("Pehla add karo")
    assert added["cart"]["items"][0]["dish_id"] == answer["choices"][0]["id"]
    assert (await say("Mera cart dikhao"))["cart"]["total"] <= 300
    assert (await say("Isko order karo"))["kind"] == "approval"
    assert (await http.get("/api/orders", headers=auth)).json() == []
    assert (await say("Yes"))["order"]["status"] == "PLACED"
    assert (await say("Mera order kahan hai"))["order"]["status"] == "PLACED"


async def test_hinglish_replacement(chat):
    say = await chat()
    assert (await say("D0458 add karo"))["cart"]["items"][0]["dish_id"] == "D0458"
    assert (await say("Isko two kar do."))["cart"]["items"][0]["quantity"] == 2
    reply = await say("Paneer hata do aur kuch less spicy add karo.")
    item = reply["cart"]["items"][0]
    assert item["quantity"] == 2 and item["dish_id"] != "D0458"
    assert [t["name"] for t in reply["tools"]] == ["view_cart", "get_menu", "replace_cart_item"]
    assert (await say("Isko hata do"))["cart"]["items"] == []
