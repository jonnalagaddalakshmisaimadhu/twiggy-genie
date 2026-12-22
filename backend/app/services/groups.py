"""Shared drafts never authorize access to personal carts or confirmations."""

import secrets
from datetime import timedelta
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.exc import DBAPIError

from ..auth import digest
from ..config import Problem
from ..schemas import Add
from ..tables import group_drafts as drafts
from ..tables import users
from .catalog import menu
from .policy import dietary_issue


def deny():
    raise Problem(
        "GROUP_UNAVAILABLE", "This group is unavailable. Ask the host for a new link.", 404
    )


def member(ctx, number):
    return {"seat": number, "profile_version": ctx.user["profile_version"], "items": {}}


def collected(members):
    amounts = {}
    for m in members.values():
        for dish, qty in m["items"].items():
            amounts[dish] = amounts.get(dish, 0) + qty
    return amounts


async def participants(db, members, lock=False):
    q = select(users.c.id, users.c.profile_version, users.c.diet, users.c.allergens).where(
        users.c.id.in_([UUID(k) for k in members])
    )
    if lock:
        q = q.with_for_update(read=True, nowait=True)
    try:
        people = (await db.execute(q)).mappings().all()
    except DBAPIError as err:
        if getattr(err.orig, "sqlstate", None) == "55P03":
            raise Problem(
                "GROUP_BUSY", "A participant is updating their profile. Try again."
            ) from err
        raise
    if len(people) != len(members) or any(
        members[str(p["id"])]["profile_version"] != p["profile_version"] for p in people
    ):
        raise Problem("GROUP_CHANGED", "A participant’s preferences changed. Start a new group.")
    return people


async def check_import(db, cart, rows):
    members = await db.scalar(select(drafts.c.members).where(drafts.c.cart_id == cart["id"]))
    if members is None:
        return
    people = await participants(db, members, lock=True)
    if any(dietary_issue(d, p) for d in rows for p in people):
        raise Problem("GROUP_CONFLICT", "These dishes no longer meet the group’s dietary needs.")


async def get(ctx, *, gid=None, invite=None, write=False):
    cond = drafts.c.id == gid if gid else drafts.c.invite_digest == digest(invite)
    q = select(drafts).where(
        cond, drafts.c.invite_digest.is_not(None), drafts.c.expires_at > ctx.now
    )
    if write:
        q = q.with_for_update()
    row = (await ctx.db.execute(q)).mappings().first()
    if not row or (gid and str(ctx.user["id"]) not in row["members"]):
        deny()
    return dict(row)


async def create(ctx, rid):
    venue = (await menu(ctx.db, ctx.user, rid, ctx.now, ctx.settings))["restaurant"]
    if venue["city"] != ctx.user["city"]:
        raise Problem("CITY_MISMATCH", "Choose a restaurant in your delivery city.")
    secret = secrets.token_urlsafe(32)
    uid = ctx.user["id"]
    row = (
        (
            await ctx.db.execute(
                insert(drafts)
                .values(
                    user_id=uid,
                    restaurant_id=rid,
                    invite_digest=digest(secret),
                    expires_at=ctx.now + timedelta(minutes=30),
                    version=1,
                    members={str(uid): member(ctx, 1)},
                )
                .returning(drafts)
            )
        )
        .mappings()
        .one()
    )
    return await describe(ctx, row) | {"invite": secret}


async def save(ctx, row, **changes):
    row.update(changes)
    row["version"] += 1
    await ctx.db.execute(
        update(drafts).where(drafts.c.id == row["id"]).values(version=row["version"], **changes)
    )


async def join(ctx, secret):
    row = await get(ctx, invite=secret, write=True)
    members = row["members"]
    uid = str(ctx.user["id"])
    if uid not in members:
        if len(members) >= 10:
            raise Problem("GROUP_FULL", "A group can have up to ten participants.")
        members[uid] = member(ctx, len(members) + 1)
        await save(ctx, row, members=members)
    return await describe(ctx, row)


async def describe(ctx, row):
    members = row["members"]
    people = await participants(ctx.db, members)
    data = await menu(ctx.db, ctx.user, row["restaurant_id"], ctx.now, ctx.settings)
    options = {
        d["id"]: d
        for d in data["dishes"]
        if d["available"] and all(not dietary_issue(d, p) for p in people)
    }
    if not options:
        raise Problem("NO_GROUP_MENU", "No open menu matches everyone’s food preferences.")
    lines = []
    for m in sorted(members.values(), key=lambda v: v["seat"]):
        for did, qty in m["items"].items():
            if did not in options:
                raise Problem(
                    "GROUP_CONFLICT",
                    "An item is unavailable or conflicts with a participant’s preferences.",
                )
            d = options[did]
            lines.append(
                dict(seat=m["seat"], dish_id=did, quantity=qty, name=d["name"], price=d["price"])
            )
    if any(q > 100 for q in collected(members).values()):
        raise Problem("INVALID_QUANTITY", "At most 100 portions per dish.")
    seat = members[str(ctx.user["id"])]["seat"]
    return dict(
        id=row["id"],
        version=row["version"],
        expires_at=row["expires_at"],
        restaurant=data["restaurant"]["name"],
        city=data["restaurant"]["city"],
        seat=seat,
        participants=len(members),
        lines=lines,
        menu=[
            {k: d[k] for k in ("id", "name", "price", "allergens", "veg_type", "spice_level")}
            for d in options.values()
        ],
    )


async def change(ctx, gid, data):
    row = await get(ctx, gid=gid, write=True)
    if data.version != row["version"]:
        raise Problem("STALE_GROUP", "The group changed. Refresh before retrying.")
    members = row["members"]
    items = members[str(ctx.user["id"])]["items"]
    if data.quantity:
        items[data.dish_id] = data.quantity
    else:
        items.pop(data.dish_id, None)
    await save(ctx, row, members=members)
    return await describe(ctx, row)


async def finish(ctx, gid, version=None):
    row = await get(ctx, gid=gid, write=True)
    if ctx.user["id"] != row["user_id"]:
        deny()
    if version is None:
        await save(ctx, row, invite_digest=None)
        return {"revoked": True}
    if version != row["version"]:
        raise Problem("STALE_GROUP", "The group changed. Review it again.")
    await describe(ctx, row)
    await participants(ctx.db, row["members"], lock=True)
    amounts = collected(row["members"])
    if not amounts:
        raise Problem("EMPTY_CART", "Add dishes before moving to checkout.")
    if (await ctx.view())["items"]:
        raise Problem("CART_OCCUPIED", "Please finish or empty your own cart first.")
    for dish_id, qty in amounts.items():
        result = await ctx.edit(
            Add(dish_id=dish_id, restaurant_id=row["restaurant_id"], quantity=qty)
        )
    await save(ctx, row, invite_digest=None, cart_id=UUID(result["cart_id"]))
    return result
