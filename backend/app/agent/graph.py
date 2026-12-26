"""Bounded LangGraph. No model-supplied state transitions into the approval node."""

import re
from dataclasses import dataclass
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from ..config import Settings
from . import catalog, checkout, routing
from .mcp_client import CommerceClient
from .provider import Plan
from .storage import Conversation


@dataclass
class Context:
    chat: Conversation
    client: CommerceClient
    settings: Settings

    @property
    def text(self):
        return routing.normalize(routing.clean(self.chat.request.message or ""))


class State(TypedDict, total=False):
    action: str
    alternatives: bool
    plan: Plan
    cart: dict
    selected: dict
    result: dict


def ask(c, question, **data):
    c.memory["question"] = question
    return {"result": {"kind": "clarification", "reply": question, **data}}


async def interpret(state: State, runtime: Runtime[Context]):
    ctx = runtime.context
    c = ctx.chat
    route, plan = await routing.route(c, ctx.settings)
    c.memory.pop("alternative_quantity", None)
    c.memory.pop("question", None)
    c.memory.pop("edit_question", None)
    c.memory.pop("order_question", None)
    c.memory["intent"] = plan.action if plan else route
    if route == "unrelated":
        return ask(c, "There’s no matching approval request. Would you like a fresh preview?")
    if route == "decline":
        return {
            "result": {"kind": "declined", "reply": "I stopped checkout. Your cart is unchanged."}
        }
    if route in ("cancel", "approve", "track"):
        return {"action": route}
    # A named meal with explicit constraints is enough for read-only discovery.
    # Guardrail routes carry no plan and never enter this fallback.
    if (
        plan
        and plan.action == "clarify"
        and not c.usage.get("fallback")
        and re.search(
            r"\b(?:breakfast|lunch|dinner|snacks?|meals?|food|dishes|options)\b", ctx.text
        )
        and not re.search(
            r"\b(?:add|remove|edit|replace|update|buy|order|cart|checkout|cancel|approve|confirm)\b",
            ctx.text,
        )
        and routing.explicit_filters(ctx.text)
    ):
        plan = plan.model_copy(update={"action": "search"})
        c.memory["intent"] = "search"
    if not plan or plan.action == "clarify":
        return ask(c, "What dish or cuisine would you like?")
    if route == "alternatives":
        # Drop only the old cuisine. The profile, user limits and active cart still apply.
        c.memory["filters"].pop("cuisine", None)
        return {"action": "search", "plan": plan, "alternatives": True}
    catalog.constraints(c.memory, plan, ctx.text)
    return {"action": plan.action, "plan": plan}


def branch(state):
    if state.get("result"):
        return END
    if state["action"] in ("approve", "track", "cancel"):
        return state["action"] if state["action"] == "approve" else "order_status"
    return "load_cart"


async def load_cart(state: State, runtime: Runtime[Context]):
    ctx = runtime.context
    c = ctx.chat
    cart = await ctx.client.call("view_cart")
    memory = c.memory
    old = memory.get("cart")
    if old and (old["cart_id"], old["version"]) != (cart["cart_id"], cart["version"]):
        memory.pop("last_added", None)
        memory.pop("selection", None)
        if state["action"] in ("update", "remove", "replace"):
            memory["cart"] = cart
            return ask(c, "Your cart changed. Which item should I edit?", cart=cart)
    memory["cart"] = cart
    if state["action"] == "cart":
        return {"result": {"kind": "cart", "cart": cart, "reply": checkout.cart_text(cart)}}
    return {"cart": cart}


def cart_route(state):
    if state.get("result"):
        return END
    action = state["action"]
    if action in ("update", "remove", "replace"):
        return "edit"
    if (
        action == "order"
        and state["cart"]["items"]
        and not state["plan"].query
        and not state["plan"].cuisine
    ):
        return "preview"
    return "discover"


def request_choice(c, choices, action, quantity=None, target=None):
    c.memory["choices"] = choices[:3]
    c.memory["selection"] = {"action": action, "quantity": quantity, "target": target}
    question = "Which dish would you like?"
    c.memory["question"] = question
    return {
        "result": {
            "kind": "clarification",
            "reply": catalog.suggestion_lines(choices[:3]) + "\n" + question,
            "choices": choices[:3],
        }
    }


def no_match(ctx, cart, quantity, alternatives):
    c = ctx.chat
    c.memory["choices"] = []
    c.memory.pop("restaurant", None)
    c.memory["alternative_quantity"] = quantity
    place = f"in {c.profile['city']}"
    branch = routing.requested_restaurant(ctx.text)
    if branch:
        place = f"at that exact restaurant {place}"
    portions = "portion" if quantity == 1 else "portions"
    reply = f"I found no eligible match {place} for {quantity} {portions}."
    cap, available = catalog.portion_budget(
        c.memory["filters"], cart, quantity, ctx.settings.delivery_fee_paise
    )
    if cap is not None:
        amount = f"{max(0, available) / 100:.2f}".rstrip("0").rstrip(".")
        reply += f" Your ₹{int(cap)} budget leaves up to ₹{amount} per portion."
    if alternatives:
        if quantity > 1:
            return ask(
                c, reply + " What smaller quantity should I check? Try “show alternatives for 1”."
            )
        return ask(c, reply + " What other dish or meal would you like to try?")
    question = (
        "Which restaurant name or ID should I check?" if branch else "What else should I try?"
    )
    hint = "Say “show alternatives” to search across cuisines."
    return ask(c, f"{reply} {question} {hint}")


async def discover(state: State, runtime: Runtime[Context]):
    ctx = runtime.context
    c = ctx.chat
    memory = c.memory
    plan = state["plan"]
    action = plan.action
    previous = memory.pop("selection", {})
    quantity = plan.quantity or previous.get("quantity") or 1
    cart = state["cart"]
    ref = routing.clean(plan.query or "")
    if (
        action == "order"
        and ref in catalog.REFERENCES
        and cart["items"]
        and not memory.get("choices")
    ):
        return {"action": "preview"}
    if (
        action == "order"
        and not plan.query
        and not cart["items"]
        and re.fullmatch(
            r"(?:checkout|order|order now|preview|place order|place my order|order my cart|check out|proceed to checkout)",
            ctx.text,
        )
    ):
        return ask(c, "Your cart is empty. What would you like to add?")
    if action in ("add", "order") and ref in catalog.REFERENCES and not catalog.choice(memory, ref):
        if memory.get("choices"):
            return request_choice(c, memory["choices"], action, quantity)
        return ask(c, "Which dish would you like to add?")
    if action == "add" and not plan.query and not plan.cuisine:
        return ask(c, "Which dish would you like to add?")
    if action in ("add", "order") and plan.query and not re.search(routing.DISH, ctx.text):
        # Never let an invented ID from a planner select a line for a mutation.
        if re.fullmatch(routing.DISH, ref):
            return ask(c, "Which listed dish should I use?")
    choices = await catalog.discover(
        ctx.client,
        memory,
        plan,
        ctx.text,
        cart,
        quantity,
        ctx.settings.delivery_fee_paise,
        preferences=c.preferences if action in ("search", "menu") else None,
    )
    if not choices:
        return no_match(ctx, cart, quantity, state.get("alternatives", False))
    if action in ("search", "menu"):
        memory["choices"] = choices[:3]
        memory["restaurant"] = choices[0]["restaurant_id"]
        memory["selection"] = {"action": "add", "quantity": quantity}
        return {
            "result": {
                "kind": "suggestions",
                "choices": choices[:3],
                "reply": catalog.suggestion_lines(choices[:3]) + "\nChoose a dish by number or ID.",
            }
        }
    exact = [d for d in choices if ref in (routing.clean(d["name"]), d["id"].lower())]
    if len(exact) == 1:
        choices = exact
    if len(choices) > 1 and not re.search(
        r"\b(something|anything|recommend|best|cheapest|top pick)\b", ctx.text
    ):
        return request_choice(c, choices, action, quantity)
    selected = min(choices, key=lambda d: d["price"]) if "cheapest" in ctx.text else choices[0]
    return {"selected": selected, "plan": plan.model_copy(update={"quantity": quantity})}


def after_discovery(state):
    if state.get("result"):
        return END
    return "preview" if state["action"] == "preview" else "edit"


async def edit(state: State, runtime: Runtime[Context]):
    ctx = runtime.context
    c = ctx.chat
    mem = c.memory
    cart, plan, action = state["cart"], state["plan"], state["action"]
    client = ctx.client
    args = {"expected_version": cart["version"]}
    if action in ("add", "order"):
        selected = state["selected"]
        new = await client.call(
            "add_to_cart",
            dish_id=selected["id"],
            restaurant_id=selected["restaurant_id"],
            quantity=plan.quantity,
            **catalog.limits(mem),
            **args,
        )
        mem["last_added"] = selected["id"]
    else:
        ref = plan.target or (plan.query if action != "replace" else None)
        ids = re.findall(routing.DISH, ctx.text)
        if ids and not plan.target:
            ref = ids[0]
        line = catalog.target(cart, mem, ref, ctx.text)
        if not line:
            if action == "update" and not cart["items"] and plan.quantity:
                if mem.get("choices"):
                    if len(mem["choices"]) == 1:
                        selected = mem["choices"][0]
                        added = await client.call(
                            "add_to_cart",
                            dish_id=selected["id"],
                            quantity=plan.quantity,
                            **catalog.limits(mem),
                            **args,
                        )
                        mem["last_added"] = selected["id"]
                        return edited(mem, added)
                    return request_choice(c, mem["choices"], "add", plan.quantity)
                mem["selection"] = {"action": "add", "quantity": plan.quantity}
                return ask(c, f"Which dish would you like {plan.quantity} of?")
            if cart["items"]:
                mem["edit_question"] = plan.model_dump()
            return ask(c, "Which cart item should I change?", cart=cart)
        old = line["dish_id"]
        if action == "remove":
            new = await client.call("remove_from_cart", dish_id=old, **args)
            if mem.get("last_added") == old:
                mem.pop("last_added", None)
        elif action == "update":
            if not plan.quantity:
                mem["edit_question"] = {**plan.model_dump(), "target": old}
                return ask(c, "What quantity would you like?")
            await checkout.check_preferences(client, mem, cart)
            new = await client.call("update_cart_item", dish_id=old, quantity=plan.quantity, **args)
        else:
            response = await client.call("get_menu", restaurant_id=cart["restaurant_id"])
            dishes = response["dishes"]
            original = next(d for d in dishes if d["id"] == old)
            ref = routing.clean(plan.query or "")
            less = "less spicy" in ctx.text or "milder" in ctx.text
            if not ref and not less:
                return ask(c, "What would you like instead?")
            match = catalog.choice(mem, ref)
            options = [
                d | {"restaurant": response["restaurant"]["name"]}
                for d in dishes
                if d["id"] != old
                and catalog.allowed(d, mem["filters"])
                and (
                    d["spice_level"] < original["spice_level"]
                    if less
                    else (
                        d["id"] == match["id"]
                        if match
                        else ref == d["id"].lower() or ref in d["name"].lower()
                    )
                )
            ]
            if not options:
                return ask(c, "There’s no eligible replacement here. What else would you like?")
            options.sort(key=catalog.rank)
            if len(options) > 1 and not less:
                return request_choice(c, options, "replace", target=old)
            new = await client.call(
                "replace_cart_item", dish_id=old, new_dish_id=options[0]["id"], **args
            )
            mem["last_added"] = options[0]["id"]
    result = edited(mem, new)
    return {"cart": new} if action == "order" else result


def edited(memory, cart):
    memory["cart"] = cart
    memory["choices"] = []
    memory.pop("selection", None)
    memory["restaurant"] = cart["restaurant_id"]
    return {"result": {"kind": "cart", "cart": cart, "reply": checkout.cart_text(cart)}}


async def preview(state: State, runtime: Runtime[Context]):
    ctx = runtime.context
    return {"result": await checkout.preview(ctx.chat, ctx.client)}


async def approve(state: State, runtime: Runtime[Context]):
    ctx = runtime.context
    return {"result": await checkout.approve(ctx.chat, ctx.client)}


async def order_status(state: State, runtime: Runtime[Context]):
    ctx = runtime.context
    oid = routing.order_reference(ctx.text, ctx.chat.memory)
    if not oid:
        ctx.chat.memory["order_question"] = state["action"]
        return ask(ctx.chat, "Which order ID do you mean?")
    name = "track_order" if state["action"] == "track" else "cancel_order"
    order = await ctx.client.call(name, order_id=oid)
    ctx.chat.memory["last_order"] = oid
    return {"result": checkout.order_result(order)}


def build():
    graph = StateGraph(State, context_schema=Context)
    for node in (interpret, load_cart, discover, edit, preview, approve, order_status):
        graph.add_node(node)
    graph.add_edge(START, "interpret")
    graph.add_conditional_edges("interpret", branch, ["approve", "load_cart", "order_status", END])
    graph.add_conditional_edges("load_cart", cart_route, ["preview", "discover", "edit", END])
    graph.add_conditional_edges("discover", after_discovery, ["preview", "edit", END])
    graph.add_conditional_edges(
        "edit", lambda s: END if s.get("result") else "preview", ["preview", END]
    )
    for node in ("preview", "approve", "order_status"):
        graph.add_edge(node, END)
    return graph.compile()


GENIE = build()
