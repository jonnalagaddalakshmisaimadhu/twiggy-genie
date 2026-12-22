import asyncio

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, func, select, update

from backend.app.auth import digest
from backend.app.main import create_app
from backend.app.services.orders import STATES, tick
from backend.app.tables import confirmations, dishes, orders, restaurants


async def test_invalid_approval(user, add, preview, clock):
    await add()
    assert (await user.post("orders", json={})).status_code == 422
    assert (await user.post("orders", json={"confirmation_id": "x" * 43})).status_code == 404
    req = await preview()
    assert (await user.post("orders", json=req)).json()["error"]["code"] == "APPROVAL_REQUIRED"
    assert (await user.post("orders", json=req | {"approved": True})).status_code == 422
    assert (await user.post("orders/approve", json=req)).status_code == 200
    assert (await user.post("orders/approve", json=req)).status_code == 409
    clock.advance(300)
    assert (await user.post("orders", json=req)).json()["error"]["code"] == "EXPIRED"
    assert (await user.get("orders")).json() == []


async def test_edit_and_profile_invalidate(user, add, preview, profile):
    await add()
    req = await preview(approve=True)
    await add()
    assert (await user.post("orders", json=req)).json()["error"]["code"] == "STALE_PREVIEW"
    req = await preview(approve=True)
    await user.put("profile", json=profile | {"address": "another address"})
    assert (await user.post("orders", json=req)).json()["error"]["code"] == "STALE_PREVIEW"


@pytest.mark.parametrize(
    "table,ident,key,value,code",
    [
        (dishes, "D0001", "price", 34100, "STALE_PREVIEW"),
        (dishes, "D0001", "available", False, "UNAVAILABLE"),
        (restaurants, "R001", "is_open", False, "CLOSED"),
    ],
)
async def test_catalog_changes(user, add, preview, engine, table, ident, key, value, code):
    await add()
    req = await preview(approve=True)
    async with engine.begin() as db:
        original = await db.scalar(select(table.c[key]).where(table.c.id == ident))
        await db.execute(update(table).where(table.c.id == ident).values({key: value}))
    try:
        res = await user.post("orders", json=req)
        assert res.json()["error"]["code"] == code
        assert (await user.get("orders")).json() == []
    finally:
        async with engine.begin() as db:
            await db.execute(update(table).where(table.c.id == ident).values({key: original}))


@pytest.mark.parametrize("extra", [0, 1])
async def test_high_value_boundary(user, add, preview, app, extra):
    # Five D0001 at 343 each, plus a synthetic test fee for the exact boundary.
    app.state.settings.delivery_fee_paise = 28500 + extra
    assert (await add(quantity=5)).json()["total_paise"] == 200000 + extra
    req = await preview()
    receipt = (await user.post("orders/approve", json=req)).json()
    assert receipt["second_approval_required"] == bool(extra)
    if extra:
        assert (await user.post("orders", json=req)).json()["error"][
            "code"
        ] == "SECOND_APPROVAL_REQUIRED"
        path = "orders/approve-high-value"
        assert (await user.post(path, json=req | {"challenge": "x" * 43})).status_code == 409
        body = req | {"challenge": receipt["challenge"]}
        assert (await user.post(path, json=body)).status_code == 200
        assert (await user.post(path, json=body)).status_code == 409
    assert (await user.post("orders", json=req)).status_code == 201


@pytest.mark.parametrize("different", [False, True])
async def test_single_order_under_race(user, add, preview, different, engine):
    await add()
    first = await preview(approve=True)
    second = await preview(approve=True) if different else first
    attempts = await asyncio.gather(
        *(user.post("orders", json=body) for body in [first, second, first])
    )
    assert sorted(r.status_code for r in attempts) == [201, 409, 409]
    assert len((await user.get("orders")).json()) == 1
    assert (await user.get("cart")).json()["items"] == []
    assert (await user.post("orders", json=first)).status_code == 409
    async with engine.connect() as db:
        ids = [digest(q["confirmation_id"]) for q in (first, second)]
        assert (
            await db.scalar(
                select(func.count()).select_from(orders).where(orders.c.confirmation.in_(ids))
            )
            == 1
        )


async def test_rollback_after_consumption(user, add, preview, engine):
    await add()
    req = await preview(approve=True)

    def fail_cart_close(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("UPDATE carts SET closed"):
            raise RuntimeError("test-only rollback trigger")

    event.listen(engine.sync_engine, "before_cursor_execute", fail_cart_close)
    try:
        response = await user.post("orders", json=req)
        assert response.status_code == 500 and "trigger" not in response.text
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", fail_cart_close)
    assert (await user.get("orders")).json() == []
    async with engine.connect() as db:
        assert (
            await db.scalar(
                select(confirmations.c.used_at).where(
                    confirmations.c.digest == digest(req["confirmation_id"])
                )
            )
            is None
        )
    assert (await user.post("orders", json=req)).status_code == 201


async def test_simulator_restart_and_price_snapshot(user, add, preview, clock, engine, app):
    await add()
    req = await preview(approve=True)
    order = (await user.post("orders", json=req)).json()
    assert order["status"] == "PLACED"
    path = f"orders/{order['order_id']}"
    clock.advance(60)
    async with engine.begin() as db:
        await tick(db, clock())
    assert (await user.get(path)).json()["status"] == "ACCEPTED"
    clock.advance(60)
    assert (await user.get(path)).json()["status"] == "PREPARING"
    assert (await user.post(path + "/cancel")).status_code == 409
    await engine.dispose()
    clock.advance(120)
    restarted = create_app(app.state.settings, clock=clock, background=False)
    async with AsyncClient(
        transport=ASGITransport(app=restarted), base_url="http://test/api/", headers=user.headers
    ) as other:
        response = (await other.get(path)).json()
        assert response["status"] == "DELIVERED"
        assert [e["status"] for e in response["events"]] == list(STATES)
        assert (await other.get(path)).json() == response
        assert (await other.post(path + "/cancel")).status_code == 409
    async with engine.begin() as db:
        await db.execute(update(dishes).where(dishes.c.id == "D0001").values(price=1))
    try:
        assert (await user.get(path)).json()["items"][0]["price"] == 343
    finally:
        async with engine.begin() as db:
            await db.execute(update(dishes).where(dishes.c.id == "D0001").values(price=34300))


@pytest.mark.parametrize("elapsed", [0, 60])
async def test_cancellation_is_terminal(user, add, preview, clock, elapsed):
    await add()
    order = (await user.post("orders", json=await preview(approve=True))).json()
    path = f"orders/{order['order_id']}"
    clock.advance(elapsed)
    assert (await user.post(path + "/cancel")).json()["status"] == "CANCELLED"
    clock.advance(500)
    result = (await user.get(path)).json()
    assert result["status"] == "CANCELLED"
    assert [e["status"] for e in result["events"]] == [
        "PLACED",
        *(["ACCEPTED"] if elapsed else []),
        "CANCELLED",
    ]
    assert (await user.post(path + "/cancel")).status_code == 409
