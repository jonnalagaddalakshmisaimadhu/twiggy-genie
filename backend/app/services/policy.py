import math
from datetime import datetime
from zoneinfo import ZoneInfo

from ..config import Problem
from ..schemas import ALLERGENS

IST = ZoneInfo("Asia/Kolkata")
HIGH_VALUE = 200_000


def compatible(dish, diet: str) -> bool:
    match diet:
        case "jain":
            return dish["veg_type"] == "veg" and dish["jain_friendly"]
        case "veg":
            return dish["veg_type"] == "veg"
        case "eggetarian":
            return dish["veg_type"] in {"veg", "egg"}
        case "nonveg":
            return dish["veg_type"] in {"veg", "egg", "nonveg"}
        case _:
            return False


def dietary_issue(dish, user) -> str | None:
    if not compatible(dish, user["diet"]):
        return "DIET_CONFLICT"
    declared = dish["allergens"]
    if (
        declared is None
        or not set(declared) <= ALLERGENS
        or set(user["allergens"]).intersection(declared)
    ):
        return "ALLERGEN_CONFLICT"
    return None


def is_open(restaurant, now: datetime) -> bool:
    if not restaurant["is_open"]:
        return False
    start, end = restaurant["open_hours"].split("-")
    local = now.astimezone(IST).strftime("%H:%M")
    return start <= local < end if start <= end else local >= start or local < end


def travel_minutes(restaurant, origin: tuple[float, float], speed: float) -> int:
    a, b, c, d = map(math.radians, (*origin, restaurant["lat"], restaurant["lng"]))
    hav = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    km = 12742 * math.asin(min(1, math.sqrt(hav)))
    return math.ceil(60 * km / speed)


def money(paise: int | None):
    # Conversion only for display. All comparisons and arithmetic use integer paise.
    return paise / 100 if paise is not None else None


def tightest(*limits):
    return min((v for v in limits if v is not None), default=None)


def enforce(code: str):
    messages = {
        "ALLERGEN_CONFLICT": "Choose a dish compatible with the declared allergies.",
        "DIET_CONFLICT": "Choose a dish that matches your diet.",
        "CLOSED": "This restaurant is closed.",
        "UNAVAILABLE": "A dish is no longer available.",
        "CITY_MISMATCH": "Choose a restaurant in your delivery city.",
        "BUDGET_EXCEEDED": "The payable total exceeds the active budget.",
        "ETA_EXCEEDED": "The estimated delivery time exceeds your limit.",
        "MIXED_RESTAURANTS": "A cart can contain items from only one restaurant. Remove items explicitly first.",
    }
    raise Problem(code, messages[code])
