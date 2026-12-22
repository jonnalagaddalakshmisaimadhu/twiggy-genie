"""Exercise the pinned official Inspector CLI as a separate client over real TCP."""

import asyncio
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "tools" / "inspector"
INSPECTOR = ROOT / "node_modules/@modelcontextprotocol/inspector/clients/launcher/build/index.js"


async def inspect_cli(base_url, headers, name=None, **args):
    cmd = [
        "node",
        "--import",
        (ROOT / "private-input.mjs").as_uri(),
        str(INSPECTOR),
        "--cli",
        base_url + "/mcp",
        "--transport",
        "http",
        "--format",
        "json",
        "--method",
        "tools/call" if name else "tools/list",
    ]
    if name:
        cmd.extend(["--tool-name", name])
    secrets = json.dumps(
        {"authorization": headers["Authorization"], "args": args if name else None}
    )
    # This smoke test only receives short-lived credentials for an isolated test database.
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "PATH",
            "SYSTEMROOT",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "HOME",
            "LOCALAPPDATA",
            "APPDATA",
            "WINDIR",
        }
    }
    run = await asyncio.to_thread(
        subprocess.run,
        cmd,
        input=secrets.encode(),
        capture_output=True,
        timeout=35,
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if run.returncode:
        safe = run.stderr.decode(errors="replace").replace(
            headers["Authorization"].split()[1], "[redacted]"
        )
        for key in ("confirmation_id", "challenge"):
            if key in args:
                safe = safe.replace(args[key], "[redacted]")
        pytest.fail(f"Inspector {name or 'tools/list'} exited {run.returncode}: {safe[:400]}")
    response = json.loads(run.stdout)["result"]
    if name:
        assert not response.get("isError"), name
        assert "structuredContent" in response, list(response)
        return response["structuredContent"]
    return response


async def test_inspector_checkout(base_url, remote_user, http):
    if not INSPECTOR.is_file():
        pytest.fail(
            "Install the pinned real client with npm ci --prefix tools/inspector --ignore-scripts"
        )
    headers = await remote_user(budget=500, allergens=["peanuts"])

    async def run(name=None, **values):
        result = await inspect_cli(base_url, headers, name, **values)
        print("Inspector OK", name or "tools/list")
        return result

    definitions = (await run())["tools"]
    assert len(definitions) == 13
    assert all(t.get("inputSchema") and t.get("outputSchema") for t in definitions)
    results = await run(
        "search_restaurants", query="Mysore Masala Dosa", min_spice=4, max_price=350
    )
    restaurant = next(r for r in results["restaurants"] if r["id"] == "R001")
    menu = await run("get_menu", restaurant_id=restaurant["id"])
    dish = next(d for d in menu["dishes"] if d["id"] == "D0001" and d["eligible"])
    added = await run("add_to_cart", dish_id=dish["id"], quantity=1)
    assert added == await run("view_cart")
    preview = await run("preview_order")
    assert (
        preview["total"] == 343 and preview["items"] == added["items"] and not preview["high_value"]
    )
    # The test harness supplies explicit consent only for this verified simulated preview.
    receipt = {"confirmation_id": preview["confirmation_id"]}
    assert not (await run("approve_order", **receipt))["second_approval_required"]
    order = await run("place_order", **receipt)
    assert order["status"] == "PLACED" and order["total"] == 343
    assert (await run("track_order", order_id=order["order_id"])) == order
    assert (await run("cancel_order", order_id=order["order_id"]))["status"] == "CANCELLED"
    history = (await http.get("/api/orders", headers=headers)).json()
    assert len(history) == 1 and history[0]["status"] == "CANCELLED"
    assert (await http.post("/api/auth/logout", headers=headers)).status_code == 204
