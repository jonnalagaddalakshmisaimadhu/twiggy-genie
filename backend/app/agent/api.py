"""Authenticated chat turns, server-sent updates and owner-scoped resume."""

import asyncio
import json
import logging
from contextlib import suppress
from typing import Annotated
from uuid import UUID

from anyio import CancelScope
from fastapi import APIRouter, Depends, Query, Request
from sse_starlette import EventSourceResponse

from ..api import token
from ..config import Problem
from . import mcp_client, storage
from .graph import GENIE, Context
from .storage import Turn

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["Genie"])
Bearer = Annotated[str, Depends(token)]


async def run(state, value, c, emit):
    try:
        return await execute_turn(state, value, c, emit)
    except (asyncio.CancelledError, Exception):
        # A disconnected browser can immediately reload the thread. The DB lease
        # still has a deadline if the worker itself terminates during the turn.
        with CancelScope(shield=True):
            await storage.release(state, c)
        raise


async def execute_turn(state, value, c, emit):
    result = {
        "kind": "error",
        "code": "AGENT_ERROR",
        "reply": "I couldn't verify the result. Check your cart and orders before retrying.",
    }
    try:
        async with asyncio.timeout(state.settings.genie_timeout):
            async with mcp_client.connect(state.settings, value, c.logs, emit) as client:
                output = await GENIE.ainvoke(
                    {}, context=Context(c, client, state.settings), config={"recursion_limit": 9}
                )
                result = output["result"]
                if c.usage.get("fallback") == "catalog_search":
                    result["reply"] = (
                        "The language service is busy. Using catalog search only. "
                        + result["reply"]
                    )
    except Problem as exc:
        result = {"kind": "error", "code": exc.code, "reply": exc.message}
    except TimeoutError:
        result["code"] = "TURN_TIMEOUT"
    except Exception as exc:
        logger.error("genie_failure=%s", type(exc).__name__)
        if not c.logs:
            result["code"] = "MCP_UNAVAILABLE"
    if result["kind"] != "approval":
        c.next_pending = None
    return await storage.finish(state, value, c, result)


@router.post("")
async def chat(request: Request, data: Turn, value: Bearer):
    state = request.app.state
    c = await storage.claim(state, value, data)
    return await run(state, value, c, lambda name, event: None)


def event(name, data):
    return {"event": name, "data": json.dumps(data, ensure_ascii=False)}


@router.post("/stream")
async def stream(request: Request, data: Turn, value: Bearer):
    state = request.app.state
    c = await storage.claim(state, value, data)

    async def events():
        queue = asyncio.Queue()

        def emit(name, payload):
            queue.put_nowait((name, payload))

        async def generate():
            try:
                result = await run(state, value, c, emit)
                for part in result["reply"].splitlines(keepends=True):
                    emit("text", {"text": part})
                emit("done", result)
            except Exception:
                emit(
                    "error",
                    {"code": "TURN_FAILED", "message": "Reload this thread to check its status."},
                )

        task = asyncio.create_task(generate())
        try:
            yield event("thread", {"thread_id": str(c.id), "turn": c.number})
            while True:
                name, payload = await queue.get()
                yield event(name, payload)
                if name in {"done", "error"}:
                    break
        finally:
            with CancelScope(shield=True):
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    return EventSourceResponse(
        events(),
        sep="\n",
        ping=10,
        send_timeout=15,
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
    )


@router.get("")
async def conversations(request: Request, value: Bearer):
    return await storage.history(request.app.state, value)


@router.get("/{thread_id}")
async def thread(
    request: Request, value: Bearer, thread_id: UUID, before: int | None = Query(None, ge=1)
):
    return await storage.history(request.app.state, value, thread_id, before)
