"""Only authenticated user actions can approve a preview. Never expose approval as a model flag."""

import secrets
from datetime import timedelta

from sqlalchemy import insert, select, update

from ..auth import digest
from ..config import Problem
from ..schemas import Preview
from ..tables import carts, confirmations, events, order_items, orders
from .cart import Cart
from .orders import detail
from .policy import HIGH_VALUE


class Checkout:
    def __init__(self, cart: Cart):
        self.cart = cart
        self.db = cart.db
        self.user = cart.user
        self.now = cart.now

    async def preview(self, request: Preview):
        active = await self.cart.current()
        if not active:
            raise Problem("EMPTY_CART", "Add items before checkout.")
        limits = self.cart.limits(active, request)
        if any(active[k] != v for k, v in limits.items()):
            active = (
                (
                    await self.db.execute(
                        update(carts)
                        .where(carts.c.id == active["id"])
                        .values(version=carts.c.version + 1, **limits)
                        .returning(carts)
                    )
                )
                .mappings()
                .one()
            )
        quote = await self.cart.quote(
            active, await self.cart.quantities(active), strict=True, lock=True
        )
        token = secrets.token_urlsafe(32)
        expiry = self.now + timedelta(seconds=self.cart.settings.preview_seconds)
        await self.db.execute(
            insert(confirmations).values(
                digest=digest(token),
                user_id=self.user["id"],
                cart_id=active["id"],
                version=active["version"],
                profile_version=self.user["profile_version"],
                snapshot=quote,
                total=quote["total_paise"],
                created_at=self.now,
                expires_at=expiry,
            )
        )
        return quote | {
            "confirmation_id": token,
            "expires_at": expiry,
            "approval_required": True,
            "high_value": quote["total_paise"] > HIGH_VALUE,
        }

    async def validate(self, token: str):
        record = (
            (
                await self.db.execute(
                    select(confirmations)
                    .where(
                        confirmations.c.digest == digest(token),
                        confirmations.c.user_id == self.user["id"],
                    )
                    .with_for_update()
                )
            )
            .mappings()
            .first()
        )
        if not record:
            raise Problem("INVALID_CONFIRMATION", "Generate a new order preview.", 404)
        if record["used_at"]:
            raise Problem("ALREADY_USED", "This preview was already used.")
        if record["expires_at"] <= self.now:
            raise Problem("EXPIRED", "Preview expired. Request a new one.")
        cart = await self.cart.current()
        if (
            not cart
            or cart["id"] != record["cart_id"]
            or cart["version"] != record["version"]
            or self.user["profile_version"] != record["profile_version"]
        ):
            raise Problem("STALE_PREVIEW", "Cart or profile changed. Preview again.")
        quote = await self.cart.quote(
            cart, await self.cart.quantities(cart), strict=True, lock=True
        )
        if quote != record["snapshot"] or quote["total_paise"] != record["total"]:
            raise Problem("STALE_PREVIEW", "The quote changed. Preview again.")
        return record

    async def approve(self, token: str):
        record = await self.validate(token)
        if record["approved_at"]:
            raise Problem("ALREADY_APPROVED", "This approval was already recorded.")
        high = record["total"] > HIGH_VALUE
        challenge = secrets.token_urlsafe(32) if high else None
        await self.db.execute(
            update(confirmations)
            .where(confirmations.c.digest == record["digest"])
            .values(approved_at=self.now, challenge=digest(challenge) if high else None)
        )
        return {"second_approval_required": high, "challenge": challenge}

    async def approve_high_value(self, token: str, challenge: str):
        record = await self.validate(token)
        if (
            not record["approved_at"]
            or not record["challenge"]
            or record["second_approved_at"]
            or not secrets.compare_digest(record["challenge"], digest(challenge))
        ):
            raise Problem("INVALID_CHALLENGE", "A separate high-value approval is required.")
        await self.db.execute(
            update(confirmations)
            .where(confirmations.c.digest == record["digest"])
            .values(second_approved_at=self.now, challenge=None)
        )
        return {"second_approval_required": False}

    async def place(self, token: str):
        record = await self.validate(token)
        if not record["approved_at"]:
            raise Problem("APPROVAL_REQUIRED", "Approve this preview before placing the order.")
        if record["total"] > HIGH_VALUE and not record["second_approved_at"]:
            raise Problem("SECOND_APPROVAL_REQUIRED", "Confirm the high-value order separately.")
        quote = record["snapshot"]
        step = self.cart.settings.status_seconds
        order_id = await self.db.scalar(
            insert(orders)
            .values(
                user_id=self.user["id"],
                cart_id=record["cart_id"],
                confirmation=record["digest"],
                restaurant_id=quote["restaurant_id"],
                total=record["total"],
                fee=self.cart.settings.delivery_fee_paise,
                eta_minutes=quote["eta_minutes"],
                status="PLACED",
                created_at=self.now,
                step_seconds=step,
                next_at=self.now + timedelta(seconds=step),
            )
            .returning(orders.c.id)
        )
        await self.db.execute(
            insert(order_items),
            [
                {
                    "order_id": order_id,
                    "dish_id": i["dish_id"],
                    "name": i["name"],
                    "price": i["price_paise"],
                    "quantity": i["quantity"],
                }
                for i in quote["items"]
            ],
        )
        await self.db.execute(
            insert(events).values(order_id=order_id, status="PLACED", at=self.now)
        )
        await self.db.execute(
            update(confirmations)
            .where(confirmations.c.digest == record["digest"])
            .values(used_at=self.now)
        )
        await self.db.execute(
            update(carts).where(carts.c.id == record["cart_id"]).values(closed=True)
        )
        return await detail(self.db, self.user["id"], order_id, self.now)
