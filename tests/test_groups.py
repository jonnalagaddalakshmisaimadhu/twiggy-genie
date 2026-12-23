import asyncio

import pytest

from backend.app import auth
from backend.app.services.cart import Cart


@pytest.fixture
async def group(client, identity):
    host = await identity(diet="nonveg")
    guest = await identity(allergens=["tree_nut"])
    data = (await client.post("groups", json={"restaurant_id": "R001"}, headers=host)).json()
    url = "groups/" + data["id"]
    invite = {"invite": data["invite"]}
    joined = await client.post("groups/join", headers=guest, json=invite)
    assert joined.status_code == 200 and joined.json()["seat"] == 2
    assert not {"invite", "user_id", "members", "address", "profile"} & joined.json().keys()
    return host, guest, url, invite


def line(id="D0001", qty=1, version=2):
    return {"dish_id": id, "quantity": qty, "version": version}


async def test_scope_and_approval(group, client, identity):
    host, guest, url, _ = group
    assert (await client.get(url, headers=await identity())).status_code == 404
    assert (await client.delete(url, headers=guest)).status_code == 404
    assert (
        await client.post(url + "/import", headers=guest, json={"version": 2})
    ).status_code == 404
    for dish in ("D0002", "D0003", "D0026"):
        assert (await client.put(url, headers=host, json=line(dish))).status_code == 409
    res = await client.put(url, headers=guest, json=line(qty=6))
    assert res.json()["lines"][0]["seat"] == 2
    assert (
        await client.put(url, headers=host, json=line(qty=0, version=3) | {"seat": 2})
    ).status_code == 422
    assert not (await client.get("cart", headers=guest)).json()["items"]
    assert not (await client.get("cart", headers=host)).json()["items"]
    assert (
        await client.post(url + "/import", headers=host, json={"version": 2})
    ).status_code == 409
    moved = await client.post(url + "/import", headers=host, json={"version": 3})
    assert moved.json()["total"] == 2058
    assert (await client.get(url, headers=guest)).status_code == 404
    assert (
        await client.post("cart/items", headers=host, json={"dish_id": "D0002"})
    ).status_code == 409
    quote = (await client.post("orders/preview", headers=host, json={})).json()
    req = {"confirmation_id": quote["confirmation_id"]}
    assert (await client.post("orders/approve", headers=guest, json=req)).status_code == 404
    assert (await client.post("orders", headers=host, json=req)).status_code == 409
    first = (await client.post("orders/approve", headers=host, json=req)).json()
    assert first["second_approval_required"]
    assert (await client.post("orders", headers=host, json=req)).status_code == 409
    assert (
        await client.post(
            "orders/approve-high-value", headers=host, json=req | {"challenge": first["challenge"]}
        )
    ).status_code == 200
    assert (await client.post("orders", headers=host, json=req)).status_code == 201
    assert (await client.get("orders", headers=guest)).json() == []


@pytest.mark.parametrize("path", ["/api/live", "/api/cart", "/mcp"])
async def test_guest_snapshot_does_not_block_group_approval(
    path, group, client, http, monkeypatch, engine, clock
):
    host, guest, url, _ = group
    assert (await client.put(url, headers=guest, json=line())).status_code == 200
    assert (
        await client.post(url + "/import", headers=host, json={"version": 3})
    ).status_code == 200
    quote = (await client.post("orders/preview", headers=host, json={})).json()
    req = {"confirmation_id": quote["confirmation_id"]}

    # A genuine profile write must still prevent approval.
    async with engine.begin() as db:
        await auth.authenticate(db, guest["Authorization"].split()[1], clock(), lock="write")
        blocked = await client.post("orders/approve", headers=host, json=req)
        assert blocked.json()["error"]["code"] == "GROUP_BUSY"

    # Overlap the two requests inside the guest's snapshot transaction, without sleeps.
    original = Cart.view
    approvals = []

    async def snapshot(cart):
        approvals.append(await client.post("orders/approve", headers=host, json=req))
        return await original(cart)

    monkeypatch.setattr(Cart, "view", snapshot)
    if path == "/mcp":
        response = await http.post(
            path,
            headers=guest | {"Accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "view_cart", "arguments": {}},
            },
        )
        assert response.status_code == 200 and "structuredContent" in response.text
    else:
        async with http.stream("GET", path, headers=guest, timeout=5) as response:
            assert response.status_code == 200
            assert await anext(response.aiter_bytes())
    assert [result.status_code for result in approvals] == [200]
    assert (await client.post("orders", headers=host, json=req)).status_code == 201


async def test_group_concurrency_and_profile(group, client, profile):
    host, guest, url, _ = group
    requests = [client.put(url, headers=h, json=line()) for h in (host, guest)]
    assert sorted(r.status_code for r in await asyncio.gather(*requests)) == [200, 409]
    assert (
        await client.post(url + "/import", headers=host, json={"version": 3})
    ).status_code == 200
    quote = (await client.post("orders/preview", headers=host, json={})).json()
    req = {"confirmation_id": quote["confirmation_id"]}
    await client.post("orders/approve", headers=host, json=req)
    await client.put("profile", headers=guest, json=profile | {"diet": "jain"})
    assert (await client.post("orders", headers=host, json=req)).json()["error"][
        "code"
    ] == "GROUP_CHANGED"
    assert (await client.delete("cart/items/D0001", headers=host)).status_code == 200
    assert (
        await client.post("cart/items", headers=host, json={"dish_id": "D0002"})
    ).status_code == 200


@pytest.mark.parametrize("expire", [True, False])
async def test_group_revocation(group, identity, client, clock, expire):
    host, guest, url, invite = group
    if expire:
        clock.advance(1800)
    else:
        assert (await client.delete(url, headers=host)).status_code == 200
    assert (
        await client.post("groups/join", headers=await identity(), json=invite)
    ).status_code == 404
    assert (await client.get(url, headers=guest)).status_code == 404
    assert (await client.put(url, headers=guest, json=line())).status_code == 404


async def test_group_import_never_overwrites_cart(group, client):
    host, guest, url, _ = group
    await client.post("cart/items", headers=host, json={"dish_id": "D0005"})
    await client.put(url, headers=guest, json=line())
    assert (
        await client.post(url + "/import", headers=host, json={"version": 3})
    ).status_code == 409
    assert (await client.get("cart", headers=host)).json()["items"][0]["dish_id"] == "D0005"
    assert (await client.get(url, headers=host)).json()["lines"][0]["dish_id"] == "D0001"
