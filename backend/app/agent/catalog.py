"""Resolve only authoritative dishes, never model-supplied prices or IDs."""

import re

from ..config import Problem
from ..services.policy import compatible
from .routing import DISH, RESTAURANT, clean, explicit_filters, requested_restaurant

POSITIONS = {"first": 0, "second": 1, "third": 2, "1": 0, "2": 1, "3": 2}
REFERENCES = {
    "it",
    "this",
    "that",
    "this one",
    "that one",
    "the dish",
    "the last item",
    "last item",
}
GENERIC = {
    "food",
    "meal",
    "lunch",
    "dinner",
    "snack",
    "breakfast",
    "something",
    "nice",
    "light",
    "spicy",
    "mild",
    "vegetarian",
    "veg",
    "jain",
    "dishes",
    "dish",
    "options",
    "anything",
    "for",
    "me",
}


def constraints(memory, plan, text):
    filters = memory.get("filters", {}).copy()
    requested = plan.model_dump(
        exclude_none=True,
        include={"allergens", "diet", "max_spice", "min_spice", "budget", "max_eta"},
    )
    restaurant = requested_restaurant(text)
    terms = text.replace(restaurant, "", 1) if restaurant else text
    explicit = explicit_filters(terms)
    # A dish name does not establish a new dietary restriction. The authenticated
    # profile remains in force in MCP, independent of the model and conversation.
    if "diet" not in explicit:
        requested.pop("diet", None)
    if "max_eta" not in explicit and not re.search(r"\b(?:hours?|hrs?|minutes?|mins?)\b", terms):
        requested.pop("max_eta", None)
    if restaurant and "budget" not in explicit:
        requested.pop("budget", None)
    avoid = (
        set(filters.get("allergens", []))
        | set(requested["allergens"])
        | set(explicit.get("allergens", []))
    )
    requested.update(explicit)
    if not re.search(r"\b(spice|spicy|mild|fiery|hot|heat|chilli|light)\b", terms):
        requested.pop("min_spice", None)
        requested.pop("max_spice", None)
    if "min_spice" in explicit:
        filters.pop("max_spice", None)
        requested.pop("max_spice", None)
    if "max_spice" in explicit:
        filters.pop("min_spice", None)
        requested.pop("min_spice", None)
    for key in ("budget", "max_eta"):
        if key in requested:
            if key not in explicit and str(requested[key]) not in terms:
                requested.pop(key)
            elif key in filters:
                requested[key] = min(filters[key], requested[key])
    if filters.get("diet") in ("jain", "veg") and requested.get("diet") not in (
        "jain",
        filters["diet"],
    ):
        requested.pop("diet", None)
    named = next(
        (
            x
            for x in (
                "South Indian",
                "North Indian",
                "Chinese",
                "Street Food",
                "Healthy",
                "Desserts",
                "Seafood",
            )
            if x.lower() in terms
        ),
        None,
    )
    if not named and re.search(r"\bdessert\b", terms):
        named = "Desserts"
    if named:
        requested["cuisine"] = named
    elif plan.cuisine and plan.cuisine.lower() in text and plan.cuisine.lower() not in GENERIC:
        requested["cuisine"] = plan.cuisine
    elif plan.query and clean(plan.query) not in REFERENCES and plan.action == "search":
        filters.pop("cuisine", None)
    filters.update(requested)
    filters["allergens"] = sorted(avoid)
    memory["filters"] = filters
    return filters


def limits(memory):
    return {k: v for k, v in memory.get("filters", {}).items() if k in {"budget", "max_eta"}}


def allowed(item, filters):
    return (
        item["available"]
        and item.get("eligible", True)
        and not set(item["allergens"]).intersection(filters.get("allergens", []))
        and (not filters.get("diet") or compatible(item, filters["diet"]))
    )


def rank(item, preferences=None):
    # One rating point is worth ten minutes or ₹200. Break ties by stable catalog ID.
    score = 10 * item["rating"] - item["eta_minutes"] - item["price"] / 20
    if preferences:
        score += preferences.bonus(item)
    return (-score, item["price"], item["eta_minutes"], item["id"])


def choose_query(plan, text):
    ident = re.search(DISH, text)
    if ident:
        return ident[0].upper()
    query = clean(plan.query or "")
    if query in {"dessert", "desserts"} and re.search(r"\bdesserts?\b", text):
        return None
    if not query or query in REFERENCES or query in POSITIONS or query.startswith("option "):
        return None
    if set(query.split()) <= GENERIC or re.fullmatch(RESTAURANT, query):
        return None
    query = re.sub(r"\bbiryanis\b", "biryani", query)
    if query not in text and not all(word in text for word in query.split()):
        raise Problem("UNCLEAR_DISH", "Which dish or cuisine should I look for?")
    return query


def choice(memory, ref):
    ref = clean(ref or "").removeprefix("option ")
    choices = memory.get("choices", [])
    if ref in POSITIONS:
        index = POSITIONS[ref]
        if index >= len(choices):
            raise Problem("INVALID_CHOICE", "Please choose one of the displayed dishes.")
        return choices[index]
    if ref in REFERENCES:
        return choices[0] if len(choices) == 1 else None
    matches = [d for d in choices if d["id"].lower() == ref or clean(d["name"]) == ref]
    return matches[0] if len(matches) == 1 else None


def portion_budget(filters, cart, quantity, fee):
    """Return the effective rupee cap and remaining paise per additional portion."""
    caps = [v for v in (filters.get("budget"), cart.get("budget")) if v is not None]
    if not caps:
        return None, None
    cap = min(caps)
    subtotal = sum(d["price_paise"] * d["quantity"] for d in cart["items"])
    return cap, (round(cap * 100) - subtotal - fee) // quantity


async def discover(client, memory, plan, text, cart, quantity, fee, preferences=None):
    filters = memory["filters"]
    current = choice(memory, plan.query) if plan.action in ("add", "order") else None
    query = current["id"] if current else choose_query(plan, text)
    branch = requested_restaurant(text)
    restaurant = re.search(RESTAURANT, text)
    rid = restaurant[0].upper() if restaurant else None
    if plan.action == "menu" and not rid:
        rid = memory.get("restaurant")
    if plan.action == "menu" and not rid and not query:
        raise Problem("UNCLEAR_RESTAURANT", "Which restaurant's menu would you like?")
    if rid:
        result = await client.call("get_menu", restaurant_id=rid)
        restaurant_name = result["restaurant"]["name"]
        items = [
            d | {"restaurant": restaurant_name, "cuisine": result["restaurant"]["cuisine"]}
            for d in result["dishes"]
            if not query or query.lower() in d["name"].lower() or query == d["id"]
        ]
        memory["restaurant"] = rid
    else:
        args = {k: v for k, v in filters.items() if k != "budget"}
        if query and re.fullmatch(DISH, query, re.I):
            args.pop("cuisine", None)
        result = await client.call(
            "search_restaurants", query=query, max_price=filters.get("budget"), limit=20, **args
        )
        items = [
            d | {"restaurant": r["name"], "cuisine": r["cuisine"]}
            for r in result["restaurants"]
            if r["is_open"] and (not branch or clean(r["name"]) == branch)
            for d in r["matching_dishes"]
        ]
    _, maximum = portion_budget(filters, cart, quantity, fee)
    eta = min(filters.get("max_eta", 1440), cart.get("max_eta") or 1440)
    eligible = [
        d
        for d in items
        if allowed(d, filters)
        and (not cart["items"] or cart["restaurant_id"] == d["restaurant_id"])
        and filters.get("min_spice", 0) <= d["spice_level"] <= filters.get("max_spice", 5)
        and d["eta_minutes"] <= eta
        and (maximum is None or round(d["price"] * 100) <= maximum)
    ]
    return sorted(eligible, key=lambda item: rank(item, preferences))


def target(cart, memory, ref, text):
    lines = cart["items"]
    ref = clean(ref or "").removeprefix("the ")
    if "last item" in text or "last dish" in text:
        ref = memory.get("last_added", "").lower()
    if not ref or ref in REFERENCES:
        return lines[0] if len(lines) == 1 else None
    matches = [d for d in lines if ref == d["dish_id"].lower() or ref in clean(d["name"])]
    return matches[0] if len(matches) == 1 else None


def suggestion_lines(choices):
    return "\n".join(
        f"{i}. {d['name']} ({d['id']}) at {d['restaurant']} · ₹{d['price']:g} · "
        f"{d['eta_minutes']} min · {d['rating']:g}/5 · spice {d['spice_level']}/5"
        for i, d in enumerate(choices, 1)
    )
