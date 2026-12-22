"""Exercise a real Uvicorn listener against the private test schema."""

import asyncio
import socket
from uuid import UUID

import httpx
import uvicorn
from sqlalchemy import select

from backend.app.main import create_app
from backend.app.tables import orders


async def test_loopback_http_and_unattended_progress(app, engine, clock, profile):
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(app.state.settings, clock=clock),
            log_config=None,
            access_log=False,
            ws="none",
            lifespan="on",
        )
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host, port = sock.getsockname()
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    if task.done():
                        await task
                        raise AssertionError("Uvicorn stopped before startup")
                    await asyncio.sleep(0.02)
            async with httpx.AsyncClient(
                base_url=f"http://{host}:{port}", trust_env=False
            ) as client:
                assert (await client.get("/ready")).status_code == 200
                res = await client.post(
                    "/api/eval/token", json=profile | {"budget": 500, "allergens": ["peanuts"]}
                )
                assert res.status_code == 200 and set(res.json()) == {"token"}
                client.headers["Authorization"] = "Bearer " + res.json()["token"]
                assert (await client.get("/api/profile")).json()["allergens"] == ["peanut"]
                assert (
                    await client.post("/api/cart/items", json={"dish_id": "D0001"})
                ).status_code == 200
                receipt = (await client.post("/api/orders/preview", json={})).json()
                ticket = {"confirmation_id": receipt["confirmation_id"]}
                assert (await client.post("/api/orders/approve", json=ticket)).status_code == 200
                placed = await client.post("/api/orders", json=ticket)
                assert placed.status_code == 201
                order_id = UUID(placed.json()["order_id"])
                clock.advance(240)
                # Inspect persistence directly, without a tracking call advancing the order.
                async with asyncio.timeout(8):
                    while True:
                        async with engine.connect() as db:
                            status = await db.scalar(
                                select(orders.c.status).where(orders.c.id == order_id)
                            )
                        if status == "DELIVERED":
                            break
                        await asyncio.sleep(0.1)
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, 10)
