"""Owner-scoped ranking hints. No order history enters prompts or thread snapshots."""

from collections import Counter
from dataclasses import dataclass, field
from statistics import median

from sqlalchemy import select

from ..tables import order_items, orders, restaurants


@dataclass
class Preferences:
    dishes: Counter = field(default_factory=Counter)
    restaurants: Counter = field(default_factory=Counter)
    cuisines: Counter = field(default_factory=Counter)
    spend: list[int] = field(default_factory=list)

    def bonus(self, item):
        if not self.spend:
            return 0
        # Up to six points. Spend compares one suggestion with typical order spend.
        typical = median(self.spend)
        return (
            min(2, self.dishes[item["id"]])
            + min(2, self.restaurants[item["restaurant_id"]])
            + min(1, self.cuisines[item["cuisine"]])
            + (0.75 * typical <= round(item["price"] * 100) <= 1.25 * typical)
        )


async def recent_preferences(db, user):
    o, r, i = orders.c, restaurants.c, order_items.c
    recent = (
        select(o.id, o.restaurant_id, r.cuisine, o.total)
        .join(restaurants, o.restaurant_id == r.id)
        .where(o.user_id == user["id"], o.status == "DELIVERED", r.city == user["city"])
        .order_by(o.created_at.desc(), o.id.desc())
        .limit(20)
        .subquery()
    )
    rows = await db.execute(select(recent, i.dish_id).join(order_items, recent.c.id == i.order_id))
    hints = Preferences()
    counted = set()
    for row in rows:
        hints.dishes[row.dish_id] += 1
        if row.id not in counted:
            counted.add(row.id)
            hints.restaurants[row.restaurant_id] += 1
            hints.cuisines[row.cuisine] += 1
            hints.spend.append(row.total)
    return hints
