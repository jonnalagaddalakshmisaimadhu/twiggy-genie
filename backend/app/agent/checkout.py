"""Only the authenticated reply node can mint an approval or call place_order."""

from uuid import uuid4

from ..config import Problem
from .catalog import allowed, limits


def cart_text(cart):
    if not cart["items"]:
        return "Your cart is empty."
    lines = "\n".join(
        f"{i['quantity']} × {i['name']} ({i['dish_id']}) · ₹{i['line_total']:g}"
        for i in cart["items"]
    )
    issues = "\nCheckout blocked by " + ", ".join(cart["issues"]) if cart["issues"] else ""
    return f"{lines}\nFees ₹{cart['fees']:g} · Total ₹{cart['total']:g} · ETA {cart['eta_minutes']} min{issues}"


async def check_preferences(client, memory, cart):
    filters = memory.get("filters", {})
    if not cart["items"] or not (filters.get("diet") or filters.get("allergens")):
        return
    menu = await client.call("get_menu", restaurant_id=cart["restaurant_id"])
    safe = {item["id"] for item in menu["dishes"] if allowed(item, filters)}
    if any(line["dish_id"] not in safe for line in cart["items"]):
        raise Problem(
            "PREFERENCE_CONFLICT",
            "A cart item conflicts with your current preferences or availability. Review your cart.",
        )


def prompt(c, quote, confirmation_id, challenge=None):
    stage = "high_value" if challenge else "preview"
    public = {"id": str(uuid4()), "stage": stage, "expires_at": quote["expires_at"]}
    c.next_pending = {
        **public,
        "confirmation_id": confirmation_id,
        "challenge": challenge,
        "quote": quote,
    }
    ask = (
        "This exceeds ₹2,000. Reply “confirm high value” to approve separately, or “no” to stop."
        if challenge
        else "Place this simulated order? Reply “yes” or “no”."
    )
    return {
        "kind": "approval",
        "reply": f"{cart_text(quote)}\n{ask}",
        "preview": quote,
        "approval": public,
    }


async def preview(c, client):
    data = await client.call("preview_order", **limits(c.memory))
    cid = data.pop("confirmation_id")
    await check_preferences(client, c.memory, data)
    c.memory["cart"] = {
        k: v for k, v in data.items() if k not in {"expires_at", "high_value", "approval_required"}
    }
    return prompt(c, data, cid)


async def approve(c, client):
    pending = c.pending
    # Conversation-only exclusions can be stricter than the account profile.
    await check_preferences(client, c.memory, pending["quote"])
    cid = pending["confirmation_id"]
    args = {"confirmation_id": cid}
    if pending["stage"] == "preview":
        response = await client.call("approve_order", **args)
        if response["second_approval_required"]:
            if not response["challenge"]:
                raise Problem("INVALID_CHALLENGE", "Request a new preview.")
            return prompt(c, pending["quote"], cid, response["challenge"])
    elif pending["stage"] == "high_value":
        await client.call("confirm_high_value_order", **args, challenge=pending["challenge"])
    else:
        raise Problem("STALE_APPROVAL", "Please request a new preview.")
    order = await client.call("place_order", **args)
    # Reset only order-specific references, keeping the bounded message history.
    for field in ("cart", "choices", "selection", "last_added", "filters", "restaurant"):
        c.memory.pop(field, None)
    c.memory["last_order"] = order["order_id"]
    return order_result(order)


def order_result(order):
    status = order["status"].lower().replace("_", " ")
    return {
        "kind": "order",
        "order": order,
        "reply": f"Order {order['order_id']} is {status}. Total ₹{order['total']:g}.",
    }
