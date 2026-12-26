"""Container entry point. One migration/seed transaction, then one ASGI worker."""

import asyncio
import os
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path

import httpx
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text

from data.audit import inspect
from data.seed import seed

from .config import Settings
from .main import create_app
from .tables import dishes, restaurants
from .web import mount_frontend

ARCHIVE = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"


def validate_hosted(settings):
    if (
        not settings.render_external_hostname
        or not settings.allowed_origins
        or any(not origin.startswith("https://") for origin in settings.allowed_origins)
    ):
        raise RuntimeError("Configure Render's public hostname and explicit HTTPS ALLOWED_ORIGINS.")
    if (
        settings.genie_provider != "groq"
        or not settings.groq_api_key
        or not settings.groq_api_key.get_secret_value().strip()
        or not settings.genie_model.strip()
        or settings.genie_model.strip() == "qwen2.5:3b"
    ):
        raise RuntimeError("Set GENIE_PROVIDER=groq, GENIE_MODEL and GROQ_API_KEY for hosted chat.")


def migrate(connection):
    config = Config("alembic.ini")
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def catalog():
    if source := os.getenv("TWIGGY_ARCHIVE"):
        archive = Path(source)
    else:
        archive = BytesIO()
        async with (
            httpx.AsyncClient(timeout=25, trust_env=False) as client,
            client.stream("GET", ARCHIVE) as response,
        ):
            response.raise_for_status()
            async for block in response.aiter_bytes():
                if archive.tell() + len(block) > 1_000_000:
                    raise ValueError("Archive exceeds the reviewed size range")
                archive.write(block)
    with redirect_stdout(StringIO()):
        return inspect(archive)


async def bootstrap(engine):
    async with engine.begin() as db:
        await db.execute(text("SELECT pg_advisory_xact_lock(72044693061)"))
        await db.run_sync(migrate)
        counts = [
            await db.scalar(select(func.count()).select_from(t)) for t in (restaurants, dishes)
        ]
        if counts == [0, 0]:
            await seed(db, await catalog())
        elif counts != [120, 3000]:
            raise RuntimeError("Incomplete catalog. Review and repair it before startup.")


async def serve():
    settings = Settings()
    if os.getenv("RENDER") == "true":
        validate_hosted(settings)
        # The bundled UI can use MCP from the platform's own origin as well.
        origin = f"https://{settings.render_external_hostname.lower()}"
        if origin not in settings.allowed_origins:
            settings.allowed_origins.append(origin)
    app = create_app(settings)
    try:
        # Register the site last so API and MCP requests always reach their handlers.
        mount_frontend(app)
        await bootstrap(app.state.engine)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host="0.0.0.0",
                port=settings.port,
                ws="none",
                access_log=False,
                timeout_graceful_shutdown=12,
            )
        )
        await server.serve()
        if not server.started:
            raise RuntimeError("Web server startup failed")
    finally:
        await app.state.engine.dispose()


if __name__ == "__main__":
    asyncio.run(serve())
