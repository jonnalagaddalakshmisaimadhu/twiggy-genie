from sqlalchemy import func, or_, select

from ..config import Problem
from ..schemas import Filters
from ..tables import dishes, restaurants
from .policy import compatible, dietary_issue, is_open, money, travel_minutes


async def origin(db, user, city):
    if city == user["city"] and user["lat"] is not None:
        return (user["lat"], user["lng"])
    r = restaurants.c
    point = (await db.execute(select(func.avg(r.lat), func.avg(r.lng)).where(r.city == city))).one()
    if point[0] is None:
        raise Problem("NO_CATALOG", "No catalog available for this city.", 404)
    return tuple(point)


def public_restaurant(r, now):
    return {
        k: r[k] for k in ("id", "name", "city", "cuisine", "rating", "open_hours", "price_band")
    } | {"is_open": is_open(r, now)}


def public_dish(d, eta, available):
    return {
        k: d[k]
        for k in (
            "id",
            "restaurant_id",
            "name",
            "veg_type",
            "jain_friendly",
            "spice_level",
            "allergens",
            "prep_minutes",
            "rating",
        )
    } | {"price": money(d["price"]), "eta_minutes": eta, "available": available}


async def menu(db, user, restaurant_id, now, settings):
    r = (
        (await db.execute(select(restaurants).where(restaurants.c.id == restaurant_id)))
        .mappings()
        .first()
    )
    if not r:
        raise Problem("RESTAURANT_NOT_FOUND", "Unknown restaurant.", 404)
    point = await origin(db, user, r["city"])
    travel = travel_minutes(r, point, settings.travel_kmh)
    opened = is_open(r, now)
    rows = (
        await db.execute(
            select(dishes).where(dishes.c.restaurant_id == restaurant_id).order_by(dishes.c.id)
        )
    ).mappings()
    items = []
    for d in rows:
        available = opened and d["available"]
        issue = dietary_issue(d, user)
        if not issue and r["city"] != user["city"]:
            issue = "CITY_MISMATCH"
        if (
            not issue
            and user["budget"] is not None
            and d["price"] + settings.delivery_fee_paise > user["budget"]
        ):
            issue = "BUDGET_EXCEEDED"
        items.append(
            public_dish(d, travel + d["prep_minutes"], available)
            | {"eligible": available and not issue, "restriction": issue}
        )
    return {"restaurant": public_restaurant(r, now), "dishes": items}


async def search(db, user, f: Filters, now, settings):
    city = f.city or user["city"]
    r, d = restaurants.c, dishes.c
    query = select(restaurants).where(r.city == city, r.rating >= f.min_rating)
    if f.cuisine:
        query = query.where(func.lower(r.cuisine) == " ".join(f.cuisine.lower().split()))
    candidates = (await db.execute(query)).mappings().all()
    found = {row["id"]: row for row in candidates if not f.open_only or is_open(row, now)}
    if not found:
        return {"restaurants": [], "total": 0}
    point = await origin(db, user, city)
    trips = {k: travel_minutes(row, point, settings.travel_kmh) for k, row in found.items()}
    # Limit the query to one city (500 catalog rows), then evaluate exact per-dish ETA.
    query = select(dishes).join(restaurants).where(d.restaurant_id.in_(found.keys()), d.available)
    if f.query:
        term = f.query.strip()
        query = query.where(
            or_(
                d.id == term.upper(),
                r.id == term.upper(),
                *(col.icontains(term, autoescape=True) for col in (d.name, r.name, r.cuisine)),
            )
        )
    if f.max_price is not None:
        query = query.where(d.price <= 100 * f.max_price)
    if user["budget"] is not None:
        query = query.where(d.price + settings.delivery_fee_paise <= user["budget"])
    if f.spice_level is not None:
        query = query.where(d.spice_level == f.spice_level)
    if f.min_spice is not None:
        query = query.where(d.spice_level >= f.min_spice)
    if f.max_spice is not None:
        query = query.where(d.spice_level <= f.max_spice)
    if f.jain_friendly:
        query = query.where(d.jain_friendly)
    matches = {}
    for dish in (await db.execute(query.order_by(d.price, d.id))).mappings():
        rid = dish["restaurant_id"]
        eta = dish["prep_minutes"] + trips[rid]
        if (f.max_eta and eta > f.max_eta) or dietary_issue(dish, user):
            continue
        if f.diet and not compatible(dish, f.diet):
            continue
        if set(f.allergens).intersection(dish["allergens"]):
            continue
        matches.setdefault(rid, []).append(public_dish(dish, eta, is_open(found[rid], now)))
    result = [
        public_restaurant(found[k], now)
        | {"matching_dishes": items, "eta_minutes": min(x["eta_minutes"] for x in items)}
        for k, items in matches.items()
    ]
    result.sort(
        key=lambda row: (
            not row["is_open"],
            row["eta_minutes"],
            row["matching_dishes"][0]["price"],
            -row["rating"],
            row["id"],
        )
    )
    return {"restaurants": result[f.offset : f.offset + f.limit], "total": len(result)}
