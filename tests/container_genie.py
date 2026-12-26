"""Opt-in Docker smoke test, no production credentials or persistent volumes."""

import json
import os
import re
import secrets
import subprocess
import time
from uuid import uuid4

import httpx
import pytest


def docker(*args, env=None):
    return subprocess.check_output(["docker", *args], text=True, env=env, timeout=100).strip()


@pytest.fixture
def container():
    name = "genie-check-" + uuid4().hex[:10]
    api = name + "-api"
    db = name + "-db"
    password = secrets.token_urlsafe(32)
    origin = "https://genie-check.vercel.app"
    settings = {
        "POSTGRES_PASSWORD": password,
        "DATABASE_URL": f"postgresql://postgres:{password}@{db}:5432/postgres",
        "RENDER_EXTERNAL_HOSTNAME": "genie-check.onrender.com",
        "ALLOWED_ORIGINS": json.dumps([origin]),
        "PORT": "10765",
        "STATUS_SECONDS": "2",
    }
    env = {**os.environ, **settings}
    docker("network", "create", name)
    started = []
    try:
        docker(
            "run",
            "--rm",
            "-d",
            "--network",
            name,
            "--name",
            db,
            "-e",
            "POSTGRES_PASSWORD",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "postgres:17-alpine",
            env=env,
        )
        started.append(db)
        for _ in range(35):
            if not subprocess.call(
                ["docker", "exec", db, "pg_isready", "-U", "postgres", "-h", "127.0.0.1"],
                stdout=subprocess.DEVNULL,
            ):
                break
            time.sleep(0.5)
        docker(
            "run",
            "--rm",
            "-d",
            "--network",
            name,
            "--name",
            api,
            "-p",
            "127.0.0.1::10765",
            *[v for k in settings if k != "POSTGRES_PASSWORD" for v in ("-e", k)],
            "twiggy-genie:verify",
            env=env,
        )
        started.append(api)

        def ready():
            for _ in range(90):
                try:
                    address = docker("port", api, "10765/tcp")
                    base = "http://" + address
                    result = httpx.get(base + "/ready", trust_env=False, timeout=2)
                    if result.status_code == 200:
                        assert result.json() == {
                            "status": "ready",
                            "restaurants": 120,
                            "dishes": 3000,
                        }
                        return base
                except (httpx.HTTPError, subprocess.CalledProcessError):
                    if not docker("ps", "--filter", "name=" + api, "--format", "{{.Names}}"):
                        pytest.fail("API exited during startup")
                time.sleep(0.5)
            pytest.fail("Container failed readiness")

        yield api, db, origin, ready
    finally:
        for service in reversed(started):
            if docker("ps", "--filter", "name=" + service, "--format", "{{.Names}}"):
                docker("stop", "--time", "3", service)
        docker("network", "rm", name)


def test_container(container):
    api, db, origin, ready = container
    base = ready()
    headers = {"Origin": origin, "Host": "genie-check.onrender.com"}
    with httpx.Client(base_url=base, headers=headers, trust_env=False, timeout=20) as client:
        home = client.get("/").raise_for_status()
        assert "Twiggy Genie" in home.text
        assert "connect-src 'self';" in home.headers["content-security-policy"]
        assert home.headers["x-frame-options"] == "DENY"
        assert client.get("/index.html").headers["referrer-policy"] == "no-referrer"
        assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', home.text)
        assert {url.rsplit(".", 1)[1] for url in assets} >= {"css", "js"}
        for url in assets:
            asset = client.get(url).raise_for_status()
            assert "onrender.com" not in asset.text
        for path in ("/.env", "/package.json", "/api/missing"):
            assert client.get(path).status_code == 404
        assert client.get("/api/cart").status_code == 401
        for path in ("/api/chat/stream", "/api/live", "/mcp"):
            p = client.options(
                path,
                headers={
                    "Access-Control-Request-Method": "GET" if path.endswith("live") else "POST",
                    "Access-Control-Request-Headers": "authorization,content-type,mcp-protocol-version",
                },
            )
            assert p.status_code == 200 and p.headers["access-control-allow-origin"] == origin
        profile = {"city": "Bengaluru", "diet": "veg", "allergens": []}
        t = client.post("/api/eval/token", json=profile).raise_for_status().json()["token"]
        client.headers["Authorization"] = "Bearer " + t
        mcp = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert mcp.status_code == 200 and mcp.headers["x-accel-buffering"] == "no"
        listing = next(
            json.loads(s[5:])
            for s in mcp.text.splitlines()
            if s.startswith("data:") and s[5:].strip()
        )
        assert len(listing["result"]["tools"]) == 13
        with client.stream("GET", "/api/live") as live:
            assert live.headers["access-control-allow-origin"] == origin
            assert live.headers["x-accel-buffering"] == "no"
            assert next(live.iter_lines()) == "event: snapshot"

        def turn(message, thread=None):
            with client.stream(
                "POST", "/api/chat/stream", json={"message": message, "thread_id": thread}
            ) as r:
                assert "no-transform" in r.headers["cache-control"]
                lines = r.iter_lines()
                assert next(lines) == "event: thread"
                frames = [json.loads(s[5:]) for s in lines if s.startswith("data:")]
                return frames[-1]

        assert turn("Show my cart")["kind"] == "cart"
        found = client.get("/api/restaurants?limit=20").raise_for_status().json()["restaurants"]
        if not found:
            pytest.skip("Run during Bengaluru restaurant service hours for order progression")
        dish = found[0]["matching_dishes"][0]["id"]
        preview = turn("Order " + dish)
        assert preview["kind"] == "approval" and client.get("/api/orders").json() == []
        order = turn("Yes", preview["thread_id"])["order"]
        assert order["status"] == "PLACED"
        docker("restart", "--time", "2", api)
        client.base_url = ready()
        for _ in range(22):
            status = docker(
                "exec", db, "psql", "-U", "postgres", "-Atc", "SELECT status FROM orders"
            )
            if status == "DELIVERED":
                break
            time.sleep(0.5)
        assert status == "DELIVERED"
        assert client.get("/api/orders").json()[0]["order_id"] == order["order_id"]
        assert client.post("/api/auth/logout").status_code == 204
        assert client.get("/api/cart").status_code == 401
