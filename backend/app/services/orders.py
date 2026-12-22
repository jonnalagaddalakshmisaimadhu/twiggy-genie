"""Restart-safe, simulated order transitions with no external fulfillment."""

import asyncio
import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import insert, select, update

from ..config import Problem
from ..tables import events, order_items, orders
from .policy import money

STATES = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")


async def transition(db, order, status, at):
    due = (
        None
        if status in ("DELIVERED", "CANCELLED")
        else at + timedelta(seconds=order["step_seconds"])
    )
    result = await db.execute(
        update(orders)
        .where(orders.c.id == order["id"], orders.c.status == order["status"])
        .values(status=status, next_at=due)
    )
    if result.rowcount != 1:
        raise Problem("ORDER_CHANGED", "Reload this order.")
    await db.execute(insert(events).values(order_id=order["id"], status=status, at=at))
    order.update(status=status, next_at=due)


async def advance(db, order, now):
    while order["next_at"] and order["next_at"] <= now:
        await transition(db, order, STATES[STATES.index(order["status"]) + 1], order["next_at"])


async def tick(db, now):
    query = (
        select(orders)
        .where(orders.c.next_at <= now)
        .order_by(orders.c.next_at)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    rows = (await db.execute(query)).mappings().all()
    for row in rows:
        await advance(db, dict(row), now)
    return len(rows)


async def simulate(engine, clock):
    while True:
        try:
            async with engine.begin() as db:
                await tick(db, clock())
        except Exception:
            logging.getLogger(__name__).error("Order simulator tick failed, retrying")
        await asyncio.sleep(1)


def summary(row):
    return {
        "order_id": row["id"],
        "status": row["status"],
        "created_at": row["created_at"],
        "restaurant_id": row["restaurant_id"],
        "total": money(row["total"]),
        "fees": money(row["fee"]),
        "eta_minutes": row["eta_minutes"],
    }


async def history(db, uid, now, limit: int, offset: int):
    result = []
    query = (
        select(orders)
        .where(orders.c.user_id == uid)
        .order_by(orders.c.created_at.desc(), orders.c.id)
        .limit(limit)
        .offset(offset)
        .with_for_update()
    )
    for row in (await db.execute(query)).mappings():
        order = dict(row)
        await advance(db, order, now)
        result.append(summary(order))
    return result


async def detail(db, uid, order_id: UUID, now, *, cancel=False):
    row = (
        (
            await db.execute(
                select(orders)
                .where(orders.c.user_id == uid, orders.c.id == order_id)
                .with_for_update()
            )
        )
        .mappings()
        .first()
    )
    if not row:
        raise Problem("ORDER_NOT_FOUND", "Order not found.", 404)
    order = dict(row)
    await advance(db, order, now)
    if cancel:
        if order["status"] not in ("PLACED", "ACCEPTED"):
            raise Problem("CANNOT_CANCEL", "Only placed or accepted orders can be cancelled.")
        await transition(db, order, "CANCELLED", now)
    items = (
        await db.execute(
            select(order_items)
            .where(order_items.c.order_id == order_id)
            .order_by(order_items.c.dish_id)
        )
    ).mappings()
    timeline = await db.execute(
        select(events.c.status, events.c.at)
        .where(events.c.order_id == order_id)
        # Immediate cancellation can share a timestamp with PLACED or ACCEPTED.
        .order_by(events.c.at, events.c.status == "CANCELLED")
    )
    return summary(order) | {
        "items": [
            {
                "dish_id": i["dish_id"],
                "price": money(i["price"]),
                "name": i["name"],
                "quantity": i["quantity"],
            }
            for i in items
        ],
        "events": [dict(e) for e in timeline.mappings()],
    }
