import asyncio
import logging
import time
from collections import Counter
from contextlib import asynccontextmanager, suppress
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.routing import Route

from .agent.api import router as chat_router
from .api import router
from .config import Problem, Settings, utcnow
from .mcp.server import Endpoint
from .services.orders import simulate

logger = logging.getLogger(__name__)


def error(status, code, message):
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers={"WWW-Authenticate": "Bearer"} if status == 401 else {},
    )


class BodyLimit:
    """Cap both chunked and length-delimited bodies before JSON parsing."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        buf = bytearray()
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            buf.extend(msg.get("body", b""))
            if len(buf) > 16384:
                return await error(413, "TOO_LARGE", "Maximum body size is 16 KiB.")(
                    scope, receive, send
                )
            if not msg.get("more_body"):
                break
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(buf), "more_body": False}

        await self.app(scope, replay, send)


def create_app(
    settings: Settings | None = None, *, clock=utcnow, background: bool = True
) -> FastAPI:
    settings = settings or Settings()
    engine = settings.engine()
    mcp_endpoint = Endpoint()

    @asynccontextmanager
    async def lifespan(app):
        worker = asyncio.create_task(simulate(engine, clock)) if background else None
        try:
            async with mcp_endpoint.run(settings):
                yield
        finally:
            if worker:
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker
            await engine.dispose()

    app = FastAPI(title="Twiggy Commerce", lifespan=lifespan, redirect_slashes=False)
    app.state.engine = engine
    app.state.settings = settings
    app.state.clock = clock
    app.include_router(router)
    app.include_router(chat_router)
    app.router.routes.append(Route("/mcp", mcp_endpoint, name="mcp"))
    app.add_middleware(BodyLimit)
    buckets = Counter()
    window = 0

    @app.middleware("http")
    async def protect(request: Request, call_next):
        nonlocal window
        start = time.monotonic()
        request_id = uuid4().hex
        path = request.url.path
        minute = int(clock().timestamp() // 60)
        if window != minute:
            buckets.clear()
            window = minute
        limits = {
            "/api/auth/login": 30,
            "/api/auth/signup": 30,
            "/api/eval/token": 150,
            "/api/groups": 30,
            "/api/groups/join": 60,
            "/api/chat": 120,
            "/api/chat/stream": 120,
            "/mcp": settings.mcp_requests_per_minute,
        }
        if request.method == "POST" and path in limits:
            key = (request.client.host if request.client else "unknown", path)
            buckets[key] += 1
            if buckets[key] > limits[path]:
                return error(429, "RATE_LIMIT", "Retry in one minute.")
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error("request_id=%s exception=%s", request_id, type(exc).__name__)
            response = error(500, "INTERNAL_ERROR", "Request failed. Please retry.")
        if response.headers.get("content-type", "").startswith("text/event-stream"):
            response.headers["Cache-Control"] = "no-store, no-transform"
            response.headers["X-Accel-Buffering"] = "no"
        else:
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        logger.info(
            "request_id=%s status=%d elapsed_ms=%.1f",
            request_id,
            response.status_code,
            (time.monotonic() - start) * 1000,
        )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "MCP-Protocol-Version",
            "Mcp-Session-Id",
            "Last-Event-ID",
        ],
        expose_headers=[
            "X-Request-ID",
            "MCP-Protocol-Version",
            "Mcp-Session-Id",
            "WWW-Authenticate",
        ],
    )

    @app.exception_handler(Problem)
    async def domain_error(request, exc):
        return error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Avoid reflecting passwords, prompt text, tokens and arbitrary field names.
        return error(422, "INVALID_INPUT", "Check the fields and types in the API schema.")

    return app
