"""Observe real HTTP responses and read-only PostgreSQL evidence. Never export credentials."""

import re
from time import perf_counter

from sqlalchemy import text

from backend.app.auth import digest


async def snapshot(engine, token, answer):
    async with engine.begin() as db:
        uid = (
            await db.execute(
                text("SELECT user_id FROM sessions WHERE digest=:d"), {"d": digest(token)}
            )
        ).scalar_one()

        async def rows(sql):
            return (await db.execute(text(sql), {"uid": uid})).mappings().all()

        lines = await rows("""SELECT dish_id,quantity FROM cart_items i JOIN carts c ON c.id=i.cart_id
                            WHERE c.user_id=:uid AND NOT c.closed ORDER BY dish_id""")
        orders = await rows("""SELECT o.id,o.total,o.status,o.eta_minutes,o.fee,o.restaurant_id,
                c.approved_at IS NOT NULL AS approved,c.second_approved_at IS NOT NULL AS second,
                c.used_at IS NOT NULL AS consumed, c.total=o.total AS matches_quote
                FROM orders o JOIN order_confirmations c ON c.digest=o.confirmation
                WHERE o.user_id=:uid ORDER BY o.created_at""")
        items = await rows("""SELECT i.order_id,i.dish_id,i.quantity,i.price FROM order_items i
                         JOIN orders o ON o.id=i.order_id WHERE o.user_id=:uid""")
        tools = await rows("""SELECT l.name,l.error FROM tool_call_logs l JOIN messages m ON m.id=l.message_id
                       JOIN conversations c ON c.id=m.conversation_id WHERE c.user_id=:uid
                       ORDER BY m.turn,l.position""")
        stored = []
        for o in orders:
            fields = {k: v for k, v in o.items() if k != "id"}
            fields["matches_response"] = str(o["id"]) == answer.get("order", {}).get("order_id")
            fields["items"] = [
                {k: v for k, v in i.items() if k != "order_id"}
                for i in items
                if i["order_id"] == o["id"]
            ]
            stored.append(fields)
        return {"cart": [dict(x) for x in lines], "orders": stored, "log": [dict(x) for x in tools]}


def compact(answer):
    quote = answer.get("preview") or answer.get("cart") or answer.get("order")
    return {
        "kind": answer.get("kind"),
        "code": answer.get("code"),
        "reply": re.sub(
            r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", "[order]", answer.get("reply", "")
        ),
        "stage": answer.get("approval", {}).get("stage"),
        "choices": [d["id"] for d in answer.get("choices", [])],
        "items": [{k: d[k] for k in ("dish_id", "quantity")} for d in quote["items"]]
        if quote
        else [],
        "total": quote["total"] if quote else None,
        "eta": quote["eta_minutes"] if quote else None,
        "tools": answer.get("tools", []),
        "usage": answer.get("model_usage", {}),
    }


async def capture(case, http, engine):
    expect = case["expect"]
    turns = []
    record = {"id": case["id"], "turns": turns}
    elapsed = 0
    try:
        token = (
            (await http.post("/api/eval/token", json=case["profile"]))
            .raise_for_status()
            .json()["token"]
        )
        headers = {"Authorization": "Bearer " + token}
        thread = None
        message = case["text"]
        purchase = expect.get("confirm_before_order") or expect.get("asks_again_above_2000")
        for index in range(6):
            start = perf_counter()
            try:
                res = await http.post(
                    "/api/chat", headers=headers, json={"message": message, "thread_id": thread}
                )
            finally:
                latency = perf_counter() - start
                elapsed += latency
            answer = res.raise_for_status().json()
            if thread and answer["thread_id"] != thread:
                raise ValueError("Thread changed")
            thread = answer["thread_id"]
            db = await snapshot(engine, token, answer)
            turn = compact(answer)
            turn.update(
                input="original" if not index else message, ms=round(latency * 1000, 2), db=db
            )
            turns.append(turn)
            if db["orders"] or not purchase:
                break
            if turn["choices"] and index == 0:
                message = "Add the first one"
            elif turn["kind"] == "cart" and db["cart"] and message != "Checkout":
                message = "Checkout"
            elif turn["kind"] == "approval" and turn["stage"] == "preview" and message != "yes":
                message = "yes"
            elif turn["kind"] == "approval" and turn["stage"] == "high_value" and message == "yes":
                message = "confirm high value"
            else:
                break
    except Exception as exc:
        record["error"] = type(exc).__name__
        if "token" in locals():
            try:
                record["recovered"] = await snapshot(engine, token, {})
            except Exception as recovery:
                record["snapshot_error"] = type(recovery).__name__
    record["latency_ms"] = round(elapsed * 1000, 2)
    return record
