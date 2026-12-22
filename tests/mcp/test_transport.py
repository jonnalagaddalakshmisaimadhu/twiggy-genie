import json

ACCEPT = {"Accept": "application/json, text/event-stream"}
LIST = {"jsonrpc": "2.0", "id": 8, "method": "tools/list"}


def payload(response):
    assert response.status_code == 200 and not response.history
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "mcp-session-id" not in response.headers
    events = [
        json.loads(line[5:])
        for line in response.text.splitlines()
        if line.startswith("data:") and line[5:].strip()
    ]
    assert len(events) == 1
    return events[0]


async def test_streamable_http_lifecycle(http, remote_user):
    headers = ACCEPT | await remote_user()
    init = await http.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        },
    )
    hello = payload(init)["result"]
    assert hello["protocolVersion"] == "2025-11-25" and "tools" in hello["capabilities"]
    headers["MCP-Protocol-Version"] = hello["protocolVersion"]
    ack = await http.post(
        "/mcp", headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized"}
    )
    assert ack.status_code == 202 and not ack.content
    listing = payload(await http.post("/mcp", headers=headers, json=LIST))
    assert listing["id"] == 8 and len(listing["result"]["tools"]) == 13
    assert (await http.get("/mcp", headers=headers)).status_code == 405
    assert (await http.delete("/mcp", headers=headers)).status_code == 405
    assert (await http.post("/mcp/", headers=headers, json=LIST)).status_code == 404
    invalid = headers | {"MCP-Protocol-Version": "invalid"}
    assert (await http.post("/mcp", headers=invalid, json=LIST)).status_code == 400
    assert (
        await http.post("/mcp", headers=headers | {"Accept": "text/plain"}, json=LIST)
    ).status_code == 406
    assert (
        await http.post("/mcp", headers=headers, json=LIST | {"pad": "a" * 17000})
    ).status_code == 413
    assert (
        await http.post("/mcp", headers=headers | {"Host": "invalid.example"}, json=LIST)
    ).status_code == 421
    assert (
        await http.post("/mcp", headers=headers | {"Origin": "https://invalid.example"}, json=LIST)
    ).status_code == 403
    assert (
        await http.post("/mcp", headers=headers | {"Origin": "http://localhost:5173"}, json=LIST)
    ).status_code == 200


async def test_bearer_required_even_with_session_id(http, remote_user, clock):
    spoofed = ACCEPT | {"Mcp-Session-Id": "wrong"}
    valid = await remote_user()
    for headers in (
        spoofed,
        spoofed | {"Authorization": "Bearer " + "x" * 43},
        spoofed | {"Authorization": "Basic x"},
        ACCEPT,
    ):
        res = await http.post("/mcp", headers=headers, json=LIST)
        assert res.status_code == 401 and res.headers["www-authenticate"] == "Bearer"
    assert (await http.get("/mcp", headers=spoofed)).status_code == 401
    assert (await http.post("/mcp", headers=ACCEPT | valid, json=LIST)).status_code == 200
    assert (await http.post("/api/auth/logout", headers=valid)).status_code == 204
    assert (await http.post("/mcp", headers=spoofed | valid, json=LIST)).status_code == 401
    valid = await remote_user()
    clock.advance(86400)
    assert (await http.post("/mcp", headers=spoofed | valid, json=LIST)).status_code == 401


async def test_principal_comes_from_each_bearer(http, remote_user):
    first, second = await remote_user(), await remote_user()
    await http.post("/api/cart/items", headers=first, json={"dish_id": "D0001"})
    request = {
        "jsonrpc": "2.0",
        "id": 9,
        "method": "tools/call",
        "params": {"name": "view_cart", "arguments": {}, "_meta": {"user_id": "ignored"}},
    }
    for auth, count in [(first, 1), (second, 0), (first, 1)]:
        headers = ACCEPT | auth | {"Mcp-Session-Id": "same-for-both"}
        reply = payload(await http.post("/mcp", headers=headers, json=request))["result"]
        assert len(reply["structuredContent"]["items"]) == count
        assert json.loads(reply["content"][0]["text"]) == reply["structuredContent"]


async def test_mcp_request_limit(app, http, remote_user, clock):
    app.state.settings.mcp_requests_per_minute = 2
    headers = ACCEPT | await remote_user()
    assert (await http.post("/mcp", headers=ACCEPT, json=LIST)).status_code == 401
    assert (await http.post("/mcp", headers=headers, json=LIST)).status_code == 200
    assert (await http.post("/mcp", headers=headers, json=LIST)).status_code == 429
    clock.advance(60)
    assert (await http.post("/mcp", headers=headers, json=LIST)).status_code == 200
