import json
import secrets

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import make_url

from backend.app.agent.provider import interpret
from backend.app.config import Problem, Settings
from backend.app.main import create_app
from backend.app.serve import validate_hosted


def hosted(**changes):
    options = dict(
        database_url="postgresql://db/genie",
        port=10000,
        allowed_origins=["https://genie.vercel.app/"],
        render_external_hostname="genie.onrender.com",
        genie_mcp_url="",
        genie_provider="groq",
        genie_model="test-tool-model",
        groq_api_key=secrets.token_urlsafe(),
    )
    return Settings(_env_file=None, **(options | changes))


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+asyncpg"])
def test_database_url(scheme):
    password = secrets.token_hex(12)
    url = f"{scheme}://user:{password}%40%2F%25@db:5432/genie?sslmode=require"
    settings = hosted(database_url=url)
    parsed = make_url(settings.database_url.get_secret_value())
    assert parsed.drivername == "postgresql+asyncpg"
    assert parsed.password == password + "@/%"
    assert parsed.query == {"ssl": "require"}
    assert password not in repr(settings)


@pytest.mark.parametrize(
    "changes",
    [
        {"allowed_origins": ["https://*.vercel.app"]},
        {"allowed_origins": ["http://genie.vercel.app"]},
        {"allowed_origins": ["https://genie.vercel.app/api"]},
        {"render_external_hostname": "*.onrender.com"},
        {"mcp_allowed_hosts": ["*"]},
        {"database_url": "sqlite:///local.db"},
        {"database_url": "postgres://db/genie?ssl=disable&sslmode=require"},
        {"port": 0},
    ],
)
def test_invalid_config(changes):
    with pytest.raises(ValidationError):
        hosted(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"groq_api_key": None},
        {"groq_api_key": " "},
        {"genie_model": " "},
        {"genie_model": "qwen2.5:3b"},
        {"genie_provider": "ollama"},
        {"render_external_hostname": None},
        {"allowed_origins": []},
        {"allowed_origins": ["http://localhost:5173"]},
    ],
)
def test_incomplete_hosted_configuration(changes):
    with pytest.raises(RuntimeError):
        validate_hosted(hosted(**changes))


async def test_hosted_routes_and_preflight():
    settings = hosted()
    validate_hosted(settings)
    assert settings.genie_mcp_url == "http://127.0.0.1:10000/mcp"
    assert "genie.onrender.com" in settings.mcp_allowed_hosts
    app = create_app(settings)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="https://genie.onrender.com"
    ) as client:
        headers = {
            "Origin": "https://genie.vercel.app",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,mcp-protocol-version",
        }
        result = await client.options("/mcp", headers=headers)
        assert result.status_code == 200
        assert result.headers["access-control-allow-origin"] == headers["Origin"]
        headers["Origin"] += ".invalid"
        result = await client.options("/api/chat/stream", headers=headers)
        assert result.status_code == 400
        assert "access-control-allow-origin" not in result.headers
    await app.state.engine.dispose()


async def test_groq_adapter_offline(monkeypatch):
    settings = hosted()
    stats = {}

    async def respond(request):
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        assert (
            request.headers["authorization"] == "Bearer " + settings.groq_api_key.get_secret_value()
        )
        body = json.loads(request.content)
        assert body["model"] == settings.genie_model
        assert body["tool_choice"] == "required" and body["parallel_tool_calls"] is False
        assert [tool["function"]["name"] for tool in body["tools"]] == ["plan_food_request"]
        if "limited" in body["messages"][-1]["content"]:
            return httpx.Response(429)
        call = {
            "name": "plan_food_request",
            "arguments": json.dumps({"action": "search", "query": "dosa"}),
        }
        message = {"tool_calls": [{"type": "function", "function": call}]}
        return httpx.Response(
            200, json={"choices": [{"message": message}], "usage": {"prompt_tokens": 43}}
        )

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(respond), **kw)
    )
    plan = await interpret(settings, "Find dosa", stats)
    assert plan.action == "search" and plan.query == "dosa"
    assert stats["input_tokens"] == 43
    with pytest.raises(Problem) as exc:
        await interpret(settings, "limited", {})
    assert exc.value.code == "PROVIDER_LIMIT"


@pytest.mark.parametrize(
    "status,code,expected,attempts",
    [
        (400, "tool_use_failed", None, 2),
        (400, "tool_use_failed", "INVALID_PLAN", 2),
        (400, "invalid_request_error", "PROVIDER_UNAVAILABLE", 1),
        (401, "invalid_api_key", "PROVIDER_UNAVAILABLE", 1),
        (429, "rate_limit_exceeded", "PROVIDER_LIMIT", 1),
    ],
)
async def test_gpt_oss_planning_budget_and_retry(monkeypatch, status, code, expected, attempts):
    settings = hosted(genie_model="openai/gpt-oss-20b")
    stats = {}
    requests = []

    async def respond(request):
        body = json.loads(request.content)
        assert body["reasoning_effort"] == "low"
        assert body["max_completion_tokens"] == 1024
        assert body["tool_choice"] == "required" and not body["parallel_tool_calls"]
        assert b"untrusted-generation" not in request.content
        requests.append(body)
        if len(requests) == 1 or expected:
            return httpx.Response(
                status,
                json={"error": {"code": code, "failed_generation": "untrusted-generation"}},
            )
        fn = {"name": "plan_food_request", "arguments": '{"action":"search"}'}
        return httpx.Response(
            200, json={"choices": [{"message": {"tool_calls": [{"function": fn}]}}]}
        )

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(respond), **kw)
    )
    if expected:
        with pytest.raises(Problem) as exc:
            await interpret(settings, "Find lunch", stats)
        assert exc.value.code == expected
        assert "untrusted-generation" not in exc.value.message
    else:
        assert (await interpret(settings, "Find lunch", stats)).action == "search"
    assert stats["attempts"] == len(requests) == attempts
