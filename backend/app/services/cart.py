"""A cart is versioned under its owner's row lock. Mutations share the caller's transaction."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ..config import Problem, Settings
from ..schemas import Add, Change, Edit, Preview, Replace
from ..tables import cart_items, carts, dishes, group_drafts, restaurants
from .catalog import origin
from .groups import check_import
from .policy import dietary_issue, enforce, is_open, money, tightest, travel_minutes


@dataclass
class Cart:
    db: AsyncConnection
    user: dict
    settings: Settings
    now: datetime

    async def current(self):
        return (
            (
                await self.db.execute(
                    select(carts).where(carts.c.user_id == self.user["id"], ~carts.c.closed)
                )
            )
            .mappings()
            .first()
        )

    async def quantities(self, cart):
        if not cart:
            return {}
        lines = await self.db.execute(
            select(cart_items.c.dish_id, cart_items.c.quantity).where(
                cart_items.c.cart_id == cart["id"]
            )
        )
        return dict(lines.all())

    async def quote(self, cart, lines: dict, *, strict: bool, lock: bool = False):
        budget = tightest(self.user["budget"], cart["budget"] if cart else None)
        result = {
            "cart_id": str(cart["id"]) if cart else None,
            "version": cart["version"] if cart else 0,
            "budget": money(budget),
            "max_eta": cart["max_eta"] if cart else None,
            "items": [],
            "subtotal": 0,
            "fees": 0,
            "total": 0,
            "total_paise": 0,
            "eta_minutes": None,
            "restaurant_id": None,
            "issues": [],
        }
        if not lines:
            if strict:
                raise Problem("EMPTY_CART", "Add a dish before checkout.")
            return result
        query = select(dishes).where(dishes.c.id.in_(lines)).order_by(dishes.c.id)
        if lock:
            query = query.with_for_update(read=True)
        rows = (await self.db.execute(query)).mappings().all()
        if len(rows) != len(lines):
            raise Problem("DISH_NOT_FOUND", "Unknown dish.", 404)
        ids = {d["restaurant_id"] for d in rows}
        if len(ids) != 1:
            enforce("MIXED_RESTAURANTS")
        rid = ids.pop()
        query = select(restaurants).where(restaurants.c.id == rid)
        if lock:
            query = query.with_for_update(read=True)
        r = (await self.db.execute(query)).mappings().one()
        issues = result["issues"]
        if r["city"] != self.user["city"]:
            issues.append("CITY_MISMATCH")
        if not is_open(r, self.now):
            issues.append("CLOSED")
        subtotal = 0
        for d in rows:
            qty = lines[d["id"]]
            if not 1 <= qty <= 100:
                raise Problem("INVALID_QUANTITY", "Quantity per dish must be 1 to 100.", 422)
            if not d["available"]:
                issues.append("UNAVAILABLE")
            if issue := dietary_issue(d, self.user):
                issues.append(issue)
            subtotal += qty * d["price"]
            result["items"].append(
                {
                    "dish_id": d["id"],
                    "name": d["name"],
                    "quantity": qty,
                    "price": money(d["price"]),
                    "price_paise": d["price"],
                    "line_total": money(qty * d["price"]),
                }
            )
        point = await origin(self.db, self.user, r["city"])
        eta = max(d["prep_minutes"] for d in rows) + travel_minutes(
            r, point, self.settings.travel_kmh
        )
        fee = self.settings.delivery_fee_paise
        total = subtotal + fee
        if budget is not None and total > budget:
            issues.append("BUDGET_EXCEEDED")
        if result["max_eta"] and eta > result["max_eta"]:
            issues.append("ETA_EXCEEDED")
        if strict and issues:
            enforce(issues[0])
        if strict:
            await check_import(self.db, cart, rows)
        result.update(
            restaurant_id=rid,
            subtotal=money(subtotal),
            fees=money(fee),
            total=money(total),
            total_paise=total,
            eta_minutes=eta,
        )
        return result

    async def view(self):
        cart = await self.current()
        return await self.quote(cart, await self.quantities(cart), strict=False)

    @staticmethod
    def limits(cart, request: Add | Preview):
        return {
            "budget": tightest(
                cart["budget"], None if request.budget is None else request.budget * 100
            ),
            "max_eta": tightest(cart["max_eta"], request.max_eta),
        }

    async def edit(self, request: Edit, old_id: str | None = None):
        cart = await self.current()
        if not cart:
            if not isinstance(request, Add):
                raise Problem("ITEM_NOT_FOUND", "Cart item not found.", 404)
            cart = (
                (
                    await self.db.execute(
                        insert(carts).values(user_id=self.user["id"]).returning(carts)
                    )
                )
                .mappings()
                .one()
            )
        if request.expected_version is not None and request.expected_version != cart["version"]:
            raise Problem("STALE_CART", "Reload the cart and retry.")
        lines = await self.quantities(cart)
        changes = {"version": cart["version"] + 1}
        if isinstance(request, Add):
            if request.restaurant_id:
                actual = await self.db.scalar(
                    select(dishes.c.restaurant_id).where(dishes.c.id == request.dish_id)
                )
                if actual != request.restaurant_id:
                    raise Problem("INVALID_DISH", "Dish does not belong to this restaurant.", 422)
            lines[request.dish_id] = lines.get(request.dish_id, 0) + request.quantity
            changes.update(self.limits(cart, request))
        else:
            if old_id not in lines:
                raise Problem("ITEM_NOT_FOUND", "Cart item not found.", 404)
            qty = lines.pop(old_id)
            if isinstance(request, Change):
                lines[old_id] = request.quantity
            elif isinstance(request, Replace):
                lines[request.dish_id] = lines.get(request.dish_id, 0) + (request.quantity or qty)
            if not lines:
                changes.update(budget=None, max_eta=None)
        # Permit removal even if another line has become unavailable or unsafe.
        result = await self.quote(
            dict(cart) | changes, lines, strict=type(request) is not Edit, lock=True
        )
        await self.db.execute(update(carts).where(carts.c.id == cart["id"]).values(**changes))
        await self.db.execute(delete(cart_items).where(cart_items.c.cart_id == cart["id"]))
        if not lines:
            await self.db.execute(
                update(group_drafts)
                .where(group_drafts.c.cart_id == cart["id"])
                .values(cart_id=None)
            )
        if lines:
            await self.db.execute(
                insert(cart_items),
                [
                    {"cart_id": cart["id"], "dish_id": dish_id, "quantity": quantity}
                    for dish_id, quantity in lines.items()
                ],
            )
        return result
