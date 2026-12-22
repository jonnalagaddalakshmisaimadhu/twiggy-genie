async def test_edit_and_checkout(chat, http, remote_user):
    auth = await remote_user()
    send = await chat(auth)
    first = await send("Add D0001")
    assert first["kind"] == "cart", first
    assert [i["name"] for i in first["tools"]] == ["view_cart", "search_restaurants", "add_to_cart"]
    assert (await send("Make it two."))["cart"]["total"] == 686
    replaced = await send("Swap it for D0005")
    assert replaced["cart"]["items"][0]["dish_id"] == "D0005"
    assert replaced["cart"]["total"] == 572
    await send("Add D0001")
    remaining = await send("Remove the last item.")
    assert remaining["cart"]["items"] == replaced["cart"]["items"]
    preview = await send("Order this.")
    assert preview["kind"] == "approval", preview
    assert "₹572" in preview["reply"]
    assert not (await http.get("/api/orders", headers=auth)).json()
    placed = await send("Yes.")
    assert placed["order"]["status"] == "PLACED"
    assert [t["name"] for t in placed["tools"]] == ["approve_order", "place_order"]
    assert (await send("Where is my order?"))["order"] == placed["order"]
    assert (await send("Cancel my order"))["order"]["status"] == "CANCELLED"
    assert (await send("Yes"))["kind"] == "clarification"
    assert len((await http.get("/api/orders", headers=auth)).json()) == 1
