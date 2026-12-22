import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@pytest.fixture
def connect(base_url, remote_user):
    @asynccontextmanager
    async def client(headers=None, **profile):
        headers = headers or await remote_user(**profile)
        async with httpx.AsyncClient(headers=headers, trust_env=False, timeout=10) as transport:
            async with streamable_http_client(base_url + "/mcp", http_client=transport) as (
                reader,
                writer,
                session_id,
            ):
                async with ClientSession(reader, writer) as session:
                    hello = await session.initialize()
                    assert hello.serverInfo.name == "twiggy-genie"
                    assert hello.capabilities.tools is not None
                    assert session_id() is None
                    yield session

    return client


@pytest.fixture
def call():
    async def execute(session, name, *, error=None, **args):
        async with asyncio.timeout(10):
            result = await session.call_tool(name, args)
        data = result.structuredContent
        assert data is not None, name
        if error:
            assert result.isError and data["error"]["code"] == error, (name, data.get("error"))
        else:
            assert not result.isError, (name, data.get("error"))
        return data

    return execute
