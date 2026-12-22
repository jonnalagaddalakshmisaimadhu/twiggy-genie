import asyncio
import os
import socket
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, make_url, schema

from backend.app.config import Settings
from backend.app.main import create_app
from data.audit import inspect
from data.seed import archive_path, seed


class Clock:
    def __init__(self):
        self.time = datetime(2026, 12, 21, 7, 0, tzinfo=UTC)

    def __call__(self):
        return self.time

    def advance(self, seconds):
        self.time += timedelta(seconds=seconds)


@pytest.fixture(scope="session")
def catalog():
    return inspect(archive_path())


@pytest.fixture(scope="session")
async def engine(catalog):
    url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(".env").get("TEST_DATABASE_URL")
    if (
        not url
        or make_url(url).database != "twiggy_test"
        or url == Settings().database_url.get_secret_value()
    ):
        pytest.fail("Use a separate TEST_DATABASE_URL ending in /twiggy_test")
    db = Settings(database_url=url).engine()
    name = "test_" + uuid4().hex
    async with db.begin() as conn:
        await conn.execute(schema.CreateSchema(name))
    await db.dispose()

    @event.listens_for(db.sync_engine, "connect")
    def on_connect(connection, _):
        connection.run_async(lambda driver: driver.execute(f"SET search_path TO {name}"))

    def migrate(connection):
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

    try:
        async with db.begin() as conn:
            await conn.run_sync(migrate)
            await seed(conn, catalog)
        yield db
    finally:
        async with db.begin() as conn:
            await conn.execute(schema.DropSchema(name, cascade=True))
        await db.dispose()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def app(engine, clock, monkeypatch):
    monkeypatch.setattr(Settings, "engine", lambda self: engine)
    return create_app(Settings(), clock=clock, background=False)


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/") as c:
        yield c


@pytest.fixture
def profile():
    return {"diet": "veg", "allergens": [], "city": "Bengaluru"}


@pytest.fixture
def identity(client, profile):
    async def create(**changes):
        response = await client.post("eval/token", json=profile | changes)
        assert response.status_code == 200, response.text
        assert set(response.json()) == {"token"}
        return {"Authorization": "Bearer " + response.json()["token"]}

    return create


@pytest.fixture
async def user(client, identity):
    client.headers.update(await identity())
    return client


@pytest.fixture
def add(user):
    async def add_dish(dish_id="D0001", **values):
        return await user.post("cart/items", json={"dish_id": dish_id, **values})

    return add_dish


@pytest.fixture
def preview(user):
    async def make(approve=False, **limits):
        result = await user.post("orders/preview", json=limits)
        assert result.status_code == 200, result.text
        request = {"confirmation_id": result.json()["confirmation_id"]}
        if approve:
            assert (await user.post("orders/approve", json=request)).status_code == 200
        return request

    return make


@pytest.fixture
async def base_url(app):
    server = uvicorn.Server(
        uvicorn.Config(app, log_config=None, access_log=False, ws="none", lifespan="on")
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
            app.state.settings.genie_mcp_url = f"http://{host}:{port}/mcp"
            yield f"http://{host}:{port}"
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, 10)


@pytest.fixture
async def http(base_url):
    async with httpx.AsyncClient(base_url=base_url, trust_env=False, timeout=150) as client:
        yield client


@pytest.fixture
def remote_user(http, profile):
    async def create(**values):
        res = await http.post("/api/eval/token", json=profile | values)
        assert res.status_code == 200
        assert set(res.json()) == {"token"}
        return {"Authorization": "Bearer " + res.json()["token"]}

    return create
