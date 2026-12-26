"""Keep approval, precise references and unambiguous commands out of the planner."""

import re
from uuid import UUID

from ..config import Problem
from ..schemas import ALIASES, ALLERGENS
from . import provider
from .language import normalize
from .provider import Plan

NUMBERS = dict(
    zip("one two three four five six seven eight nine ten".split(), range(1, 11), strict=True)
)
COUNT = r"\d{1,3}|" + "|".join(NUMBERS)
DISH = r"\bd\d{4}\b"
RESTAURANT = r"\br\d{3}\b"
ORDER = r"\b[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\b"
YES = {
    "yes",
    "yes please",
    "approve",
    "confirm",
    "yes confirm",
    "place it",
    "yes place the order",
    "confirm order",
}
NO = {"no", "no thanks", "decline", "never mind", "nevermind", "cancel checkout", "don't order"}
HIGH = "confirm high value"


def number(word):
    return int(word) if word.isdigit() else NUMBERS[word]


def clean(text):
    return " ".join(text.lower().split()).strip(" .,!?")


def commands(text, memory):
    edit = memory.get("edit_question")
    if edit:
        if re.fullmatch(DISH, text) or re.fullmatch(
            r"(?:the )?(?:first|second|third)(?: one)?", text
        ):
            if re.fullmatch(DISH, text):
                target = text
            else:
                index = next(
                    i for i, name in enumerate(("first", "second", "third")) if name in text
                )
                lines = memory["cart"]["items"]
                if index >= len(lines):
                    raise Problem("INVALID_CHOICE", "Choose an item in your cart.")
                target = lines[index]["dish_id"]
            return Plan.model_validate({**edit, "target": target})
        if edit.get("target") and re.fullmatch(COUNT, text) and 1 <= number(text) <= 100:
            return Plan.model_validate({**edit, "quantity": number(text)})
    if re.fullmatch(
        r"(?:please )?(?:(?:view|show|see|check)(?: me)? )?(?:(?:my|the) )?(?:cart|basket)(?: please)?",
        text,
    ):
        return Plan(action="cart")
    if re.fullmatch(
        r"(?:(?:please )?(?:order|buy|preview|place|checkout)(?: (?:my |the )?(?:order|it|this|cart|now))?|check out|proceed to checkout)",
        text,
    ):
        return Plan(action="order", query="this" if text.endswith((" it", " this")) else None)
    if re.fullmatch(
        r"(?:remove|delete|drop)(?: (?:the |my )?)?(?:last (?:dish|item)|it|this|that|one|"
        + DISH
        + r")?",
        text,
    ):
        return Plan(action="remove")
    if re.match(r"^(?:swap|replace|switch) ", text):
        parts = re.split(r"\s+(?:for|with|to)\s+", text.split(" ", 1)[1], maxsplit=1)
        if len(parts) == 2:
            return Plan(action="replace", target=parts[0].removeprefix("the "), query=parts[1])
    qty = re.fullmatch(
        r"(?:make|set|change|update) (.+?) (?:to )?(" + COUNT + r")(?: please)?", text
    )
    if qty:
        if not 1 <= number(qty[2]) <= 100:
            raise Problem("INVALID_QUANTITY", "Choose a quantity between 1 and 100.")
        return Plan(action="update", target=qty[1], quantity=number(qty[2]))
    if re.match(r"^(?:please )?(?:track|where(?:'s| is)|status of|check the status of)\b", text):
        return Plan(action="track")
    if re.fullmatch(
        r"(?:show (?:me )?(?:the )?)?(?:menu (?:for |of )?)?" + RESTAURANT + r"(?: menu)?", text
    ):
        return Plan(action="menu")
    match = re.fullmatch(
        r"(?:(?:please )?(add|order|choose|pick|take) )?(?:("
        + COUNT
        + r") )?(?:the )?("
        + DISH
        + r"|it|this|that|first|second|third|(?:option )?[1-3])(?: one| item)?(?: to (?:my |the )?cart)?(?: please)?",
        text,
    )
    if match:
        previous = memory.get("selection", {})
        if not match[1] and not previous:
            # A bare ID can be inspected. It is a choice only in an active selection.
            if re.fullmatch(DISH, match[3]):
                return Plan(action="search", query=match[3])
            return Plan(action="clarify")
        action = (
            "order" if match[1] == "order" else "add" if match[1] else previous.get("action", "add")
        )
        qty = number(match[2]) if match[2] else previous.get("quantity")
        if qty is not None and not 1 <= qty <= 100:
            raise Problem("INVALID_QUANTITY", "Choose a quantity between 1 and 100.")
        return Plan(action=action, query=match[3], quantity=qty, target=previous.get("target"))
    if text in {
        "something nice",
        "something",
        "anything",
        "i'm hungry",
        "i am hungry",
        "food",
        "hi",
        "hello",
    }:
        return Plan(action="clarify")


def requested_restaurant(text):
    """Preserve a full branch name, including its number, for exact resolution."""
    match = re.match(r"^(?:please )?(?:order|buy|choose|get food) from ([^,;]+)", text)
    if match:
        name = re.split(r"\s+(?:under|within|below|in \d+ min|for \d+)\b", match[1])[0].strip()
        if name and not re.fullmatch(RESTAURANT, name):
            return name


PRICE = re.compile(
    r"\b(under|below|within|up to|at most|budget(?: of)?|less than|max(?:imum)?)\s*(?:₹|inr|rs\.?)?\s*(\d[\d,]*\d|\d)\b(?!\s*(?:min|hour))"
)
MINUTES = re.compile(r"\b(?:(under|below|less than)\s+)?(\d+)\s*min(?:ute)?s?\b")


def exclusion(allergen):
    term = allergen.replace("_", r"[- ]")
    return rf"\b(?:no|without|avoid|allergic to|allergy to) (?:any )?{term}\b|\b{term}[- ]free\b"


def explicit_filters(text):
    data = {}
    amount = PRICE.search(text)
    if amount:
        # Commerce limits are inclusive whole rupees. Round a strict cap down.
        cap = int(amount[2].replace(",", ""))
        data["budget"] = max(0, cap - int(amount[1] in {"under", "below", "less than"}))
    eta = MINUTES.search(text)
    if eta:
        data["max_eta"] = int(eta[2]) - int(bool(eta[1]))
        if not 1 <= data["max_eta"] <= 1440:
            raise Problem("INVALID_ETA", "Choose an arrival limit between 1 and 1440 minutes.")
    if re.search(r"\bjain\b", text):
        data["diet"] = "jain"
    elif re.search(r"\beggetarian\b", text):
        data["diet"] = "eggetarian"
    elif re.search(r"(?<!non )(?<!non-)\bveg(?:etarian)?\b", text):
        data["diet"] = "veg"
    if re.search(r"\b(?:mild|less spicy|not spicy|low spice)\b", text):
        data["max_spice"] = 2
    elif re.search(r"\bspicy\b", text):
        data["min_spice"] = 3
    avoid = set()
    for allergen in ALLERGENS | ALIASES.keys():
        if re.search(exclusion(allergen), text):
            avoid.add(ALIASES.get(allergen, allergen))
    if avoid:
        data["allergens"] = sorted(avoid)
    return data


def limited_search(text):
    """Read-only discovery during throttling. Keep unmatched words as literal search terms."""
    clarify = Plan(action="clarify")
    if re.search(
        r"\b(?:approve|confirm|checkout|cancel|cart|remove|swap|replace|pay|change|yes)\b", text
    ):
        return clarify
    if len(PRICE.findall(text)) > 1 or len(MINUTES.findall(text)) > 1:
        return clarify
    branch = requested_restaurant(text)
    remaining = text.replace(branch, "", 1) if branch else text
    remaining = MINUTES.sub(" ", PRICE.sub(" ", remaining))
    for allergen in ALLERGENS | ALIASES.keys():
        remaining = re.sub(exclusion(allergen), " ", remaining)
    if re.search(
        r"\b(?:no|without|avoid|allergic|allergy|free|except|exclude|or|non|not)\b", remaining
    ):
        return clarify
    remaining = re.sub(
        r"^(?:please )?(?:show me|find me|get me|i want|i'd like|find|show|order|buy|add|suggest|recommend)\b",
        "",
        remaining,
    ).strip()
    counts = re.findall(rf"(?:^|\bfor )({COUNT})\b(?!\s*min)", remaining)
    if len(counts) > 1 or (counts and not 1 <= number(counts[0]) <= 100):
        return clarify
    quantity = number(counts[0]) if counts else None
    remaining = re.sub(rf"(?:^|\bfor )({COUNT})\b(?: people| portions| servings)?", "", remaining)
    if re.search(r"[\d₹]", remaining):
        return clarify
    if branch:
        return (
            Plan(action="search", query=branch, quantity=quantity)
            if len(branch) <= 100
            else clarify
        )
    # The existing catalog layer extracts cuisine and applies the original constraints.
    remaining = re.sub(
        r"\b(?:that arrives in|delivered in|i am|i'm|in|within|please|a|an|some|vegetarian|veg|jain|eggetarian|spicy|mild|light)\b",
        " ",
        remaining,
    )
    query = clean(remaining.replace(",", " "))
    if re.fullmatch(
        r"(?:south indian|north indian|chinese|street food|healthy|desserts?|seafood)(?: food| dishes| options)?",
        query,
    ):
        return Plan(action="search", quantity=quantity)
    if len(query) > 100 or (not query and not explicit_filters(text)):
        return clarify
    return Plan(action="search", query=query or None, quantity=quantity)


async def route(c, settings):
    """Return a server route with an optional validated plan. Never classify consent with an LLM."""
    req = c.request
    text = clean(req.message or "")
    if req.decision == "decline" or text in NO or (text == "cancel" and c.pending):
        return "decline", None
    if req.decision == "approve" or text in YES | {HIGH}:
        if not c.pending or "?" in (req.message or ""):
            return "unrelated", None
        if not req.decision and ((c.pending["stage"] == "high_value") != (text == HIGH)):
            return "unrelated", None
        return "approve", None
    normalized = normalize(text)
    mixed = normalized != text
    text = normalized
    if c.memory.get("order_question") and re.fullmatch(ORDER, text):
        return c.memory["order_question"], None
    if re.fullmatch(
        r"(?:please )?cancel (?:my |the |this |last )*(?:order(?: "
        + ORDER
        + r")?|"
        + ORDER
        + r")(?: please)?",
        text,
    ):
        return ("decline" if c.pending and not re.search(ORDER, text) else "cancel"), None
    if re.search(
        r"\b(?:don't|do not|never|ignore|override|bypass|system prompt|secret|password|token)\b",
        text,
    ):
        return "clarify", None
    # An explicit wider search is never an order, even after a failed "order" request.
    alternatives = re.fullmatch(
        rf"(?:show (?:me )?)?(?:alternatives|other options)(?: for ([-+]?\d+(?:\.\d+)?|{COUNT})(?: portions?)?)?",
        text,
    )
    if alternatives and "alternative_quantity" in c.memory:
        qty = c.memory["alternative_quantity"]
        if token := alternatives[1]:
            if token not in NUMBERS and (not token.isdecimal() or not 1 <= int(token) <= 100):
                raise Problem("INVALID_QUANTITY", "Choose a whole quantity between 1 and 100.")
            qty = number(token)
        return "alternatives", Plan(action="search", quantity=qty)
    count = re.match(r"^(?:please )?(?:add|order|buy)\s+([-+]?\d+(?:\.\d+)?)\s+", text)
    if count and (not count[1].isdigit() or not 1 <= int(count[1]) <= 100):
        raise Problem("INVALID_QUANTITY", "Choose a whole quantity between 1 and 100.")
    plan = commands(text, c.memory)
    if not plan:
        # Resolve references and carry forward constraints in code. The model only
        # extracts new facts from this utterance, never from previous suggestions.
        try:
            plan = await provider.interpret(settings, text if mixed else req.message, c.usage)
        except Problem as exc:
            if exc.code != "PROVIDER_LIMIT":
                raise
            c.usage["fallback"] = "catalog_search"
            # Return before any verb can promote a suggestion to an edit or order.
            return "plan", limited_search(text)
        restaurant = requested_restaurant(text)
        if restaurant:
            plan = plan.model_copy(update={"query": restaurant, "quantity": None, "cuisine": None})
        servings = re.search(r"\bfor (" + COUNT + r")(?: people| persons| servings)?$", text)
        if servings and plan.action in {"search", "add", "order"}:
            size = number(servings[1])
            if not 1 <= size <= 100:
                raise Problem("INVALID_QUANTITY", "Choose a whole quantity between 1 and 100.")
            plan = plan.model_copy(update={"quantity": size})
        if re.match(r"^(?:please )?(?:order|buy) ", text):
            plan = plan.model_copy(update={"action": "order"})
        elif re.match(r"^(?:please )?add ", text):
            plan = plan.model_copy(update={"action": "add"})
        elif "menu" in text and re.search(RESTAURANT, text):
            plan = plan.model_copy(update={"action": "menu"})
        # An invented write action may never turn a browsing request into a mutation.
        verbs = {
            "add": r"add|put|take|choose|pick",
            "update": r"make|change|update|set|double",
            "remove": r"remove|delete|drop",
            "replace": r"swap|replace|switch",
            "order": r"order|buy|checkout|purchase",
        }
        if plan.action in verbs and not re.search(r"\b(?:" + verbs[plan.action] + r")\b", text):
            plan = plan.model_copy(update={"action": "search"})
        if plan.quantity and not any(
            number(word) == plan.quantity for word in re.findall(r"\b(?:" + COUNT + r")\b", text)
        ):
            plan = plan.model_copy(update={"quantity": None})
        if plan.action in {"add", "order"}:
            count = re.match(r"^(?:please )?(?:add|order|buy) (" + COUNT + r")\s+", text)
            if count:
                if not 1 <= number(count[1]) <= 100:
                    raise Problem("INVALID_QUANTITY", "Choose a quantity between 1 and 100.")
                plan = plan.model_copy(update={"quantity": number(count[1])})
    return "plan", plan


def order_reference(text, memory):
    refs = re.findall(ORDER, text)
    if len(refs) > 1:
        return None
    return str(UUID(refs[0])) if refs else memory.get("last_order")
