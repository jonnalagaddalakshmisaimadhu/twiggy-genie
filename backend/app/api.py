"""HTTP adapters. Commerce rules are shared with other transports through services."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection
from sse_starlette import EventSourceResponse

from . import auth
from .config import Problem
from .schemas import (
    Add,
    Change,
    Confirmation,
    DishID,
    Edit,
    Filters,
    GroupJoin,
    GroupLine,
    GroupStart,
    GroupVersion,
    Login,
    Preferences,
    Preview,
    Profile,
    Replace,
    RestaurantID,
    SecondApproval,
    Signup,
)
from .services import catalog, groups, orders
from .services.cart import Cart
from .services.checkout import Checkout
from .tables import dishes, restaurants

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


async def transaction(request: Request) -> AsyncIterator[AsyncConnection]:
    async with request.app.state.engine.begin() as db:
        yield db


Database = Annotated[AsyncConnection, Depends(transaction, scope="function")]


def token(credential: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if credential is None or len(credential.credentials) != 43:
        raise Problem("UNAUTHORIZED", "A valid bearer token is required.", 401)
    return credential.credentials


async def commerce(request: Request, db: Database, value: Annotated[str, Depends(token)]) -> Cart:
    state = request.app.state
    # A cart read spans multiple statements and must observe a single cart version.
    lock = "write" if request.method != "GET" else None
    if request.method == "GET" and request.url.path == "/api/cart":
        lock = "read"
    user = await auth.authenticate(db, value, state.clock(), lock=lock)
    return Cart(db, user, state.settings, state.clock())


Context = Annotated[Cart, Depends(commerce, scope="function")]


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.get("/ready")
async def ready(db: Database):
    counts = [await db.scalar(select(func.count()).select_from(t)) for t in (restaurants, dishes)]
    if counts != [120, 3000]:
        raise Problem("NOT_READY", "Catalog not loaded.", 503)
    return {"status": "ready", "restaurants": counts[0], "dishes": counts[1]}


@router.post("/api/auth/signup", status_code=201)
async def signup(data: Signup, request: Request, db: Database):
    uid = await auth.register(db, data)
    return await auth.issue(
        db, uid, request.app.state.clock(), request.app.state.settings.session_minutes
    )


@router.post("/api/auth/login")
async def login(data: Login, request: Request, db: Database):
    uid = await auth.login(db, data)
    return await auth.issue(
        db, uid, request.app.state.clock(), request.app.state.settings.session_minutes
    )


@router.post("/api/eval/token")
async def eval_token(data: Preferences, request: Request, db: Database):
    uid = await auth.register(db, data)
    return await auth.issue(
        db, uid, request.app.state.clock(), request.app.state.settings.session_minutes
    )


@router.post("/api/auth/logout", status_code=204)
async def logout(ctx: Context, value: Annotated[str, Depends(token)]):
    await auth.logout(ctx.db, value)
    return Response(status_code=204)


@router.get("/api/profile")
async def profile(ctx: Context):
    return auth.public_profile(ctx.user)


@router.put("/api/profile")
async def profile_update(data: Profile, ctx: Context):
    return await auth.save_profile(ctx.db, ctx.user, data)


@router.get("/api/restaurants")
async def restaurants_search(ctx: Context, filters: Annotated[Filters, Query()]):
    return await catalog.search(ctx.db, ctx.user, filters, ctx.now, ctx.settings)


@router.get("/api/restaurants/{restaurant_id}/menu")
async def restaurant_menu(restaurant_id: RestaurantID, ctx: Context):
    return await catalog.menu(ctx.db, ctx.user, restaurant_id, ctx.now, ctx.settings)


@router.get("/api/cart")
async def view_cart(ctx: Context):
    return await ctx.view()


@router.get("/api/live")
async def live(request: Request, value: Annotated[str, Depends(token)]):
    """An immediate snapshot on connect and only changed snapshots thereafter."""
    state = request.app.state
    async with state.engine.connect() as db:
        await auth.authenticate(db, value, state.clock())

    async def snapshots():
        previous = None
        while True:
            try:
                async with state.engine.begin() as db:
                    now = state.clock()
                    user = await auth.authenticate(db, value, now, lock="read")
                    cart = await Cart(db, user, state.settings, now).view()
                    recent = await orders.history(db, user["id"], now, 20, 0)
                    data = jsonable_encoder(
                        {"cart": cart, "orders": recent, "profile_version": user["profile_version"]}
                    )
            except Problem:
                yield {"event": "expired", "data": "{}"}
                return
            if data != previous:
                yield {
                    "event": "snapshot",
                    "data": json.dumps(data | {"server_time": now.isoformat()}),
                }
                previous = data
            await asyncio.sleep(2)

    return EventSourceResponse(
        snapshots(), ping=12, send_timeout=12, headers={"X-Accel-Buffering": "no"}
    )


@router.post("/api/cart/items")
async def add_to_cart(data: Add, ctx: Context):
    return await ctx.edit(data)


@router.patch("/api/cart/items/{dish_id}")
async def update_quantity(dish_id: DishID, data: Change, ctx: Context):
    return await ctx.edit(data, dish_id)


@router.put("/api/cart/items/{dish_id}")
async def replace_item(dish_id: DishID, data: Replace, ctx: Context):
    return await ctx.edit(data, dish_id)


@router.delete("/api/cart/items/{dish_id}")
async def remove_item(
    dish_id: DishID, ctx: Context, expected_version: int | None = Query(None, ge=0)
):
    return await ctx.edit(Edit(expected_version=expected_version), dish_id)


@router.post("/api/orders/preview")
async def preview(data: Preview, ctx: Context):
    return await Checkout(ctx).preview(data)


@router.post("/api/orders/approve")
async def approve(data: Confirmation, ctx: Context):
    return await Checkout(ctx).approve(data.confirmation_id)


@router.post("/api/orders/approve-high-value")
async def second_approval(data: SecondApproval, ctx: Context):
    return await Checkout(ctx).approve_high_value(data.confirmation_id, data.challenge)


@router.post("/api/orders", status_code=201)
async def place(data: Confirmation, ctx: Context):
    return await Checkout(ctx).place(data.confirmation_id)


@router.get("/api/orders")
async def history(ctx: Context, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    return await orders.history(ctx.db, ctx.user["id"], ctx.now, limit, offset)


@router.get("/api/orders/{order_id}")
async def track(order_id: UUID, ctx: Context):
    return await orders.detail(ctx.db, ctx.user["id"], order_id, ctx.now)


@router.post("/api/orders/{order_id}/cancel")
async def cancel(order_id: UUID, ctx: Context):
    return await orders.detail(ctx.db, ctx.user["id"], order_id, ctx.now, cancel=True)


@router.post("/api/groups")
async def start_group(data: GroupStart, ctx: Context):
    return await groups.create(ctx, data.restaurant_id)


@router.post("/api/groups/join")
async def join_group(data: GroupJoin, ctx: Context):
    return await groups.join(ctx, data.invite)


@router.get("/api/groups/{gid}")
async def view_group(gid: UUID, ctx: Context):
    return await groups.describe(ctx, await groups.get(ctx, gid=gid))


@router.put("/api/groups/{gid}")
async def edit_group(gid: UUID, data: GroupLine, ctx: Context):
    return await groups.change(ctx, gid, data)


@router.post("/api/groups/{gid}/import")
async def import_group(gid: UUID, data: GroupVersion, ctx: Context):
    return await groups.finish(ctx, gid, data.version)


@router.delete("/api/groups/{gid}")
async def revoke_group(gid: UUID, ctx: Context):
    return await groups.finish(ctx, gid)
