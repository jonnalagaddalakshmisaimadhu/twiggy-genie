"""Explicit browser suite with the real API, MCP and a disposable PostgreSQL schema."""

import asyncio
import json
import os
import shutil
import subprocess
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from backend.app.web import mount_frontend

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"


@pytest.fixture
async def moving(clock, app):
    mount_frontend(app)
    app.state.settings.status_seconds = 5

    async def advance():
        while True:
            await asyncio.sleep(1)
            clock.advance(1)

    task = asyncio.create_task(advance())
    yield
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


async def playwright(base_url, web):
    result = await asyncio.to_thread(
        subprocess.run,
        [shutil.which("node"), "node_modules/@playwright/test/cli.js", "test", "--reporter=list"],
        cwd=FRONTEND,
        env={**os.environ, "GENIE_API": base_url, "GENIE_WEB": web},
        capture_output=True,
        timeout=460,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    print(result.stdout.decode(errors="replace")[-3200:])
    if result.returncode:
        pytest.fail(result.stderr.decode(errors="replace")[-500:] or "Browser checks failed")


async def test_browser(moving, base_url):
    await playwright(base_url, base_url)


async def test_split_browser(moving, base_url, app, tmp_path):
    """No reverse proxy. Real browser preflights must reach a different origin."""
    headers = json.loads((FRONTEND / "vercel.json").read_text())["headers"][0]["headers"]

    class Static(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def end_headers(self):
            for entry in headers:
                self.send_header(entry["key"], entry["value"])
            super().end_headers()

    await asyncio.to_thread(
        subprocess.run,
        [shutil.which("node"), "node_modules/vite/bin/vite.js", "build", "--outDir", str(tmp_path)],
        env={**os.environ, "VITE_API_ORIGIN": base_url},
        cwd=FRONTEND,
        check=True,
        timeout=90,
    )
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Static, directory=str(tmp_path))) as server:
        web = f"http://127.0.0.1:{server.server_port}"
        app.state.settings.allowed_origins.append(web)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            await playwright(base_url, web)
        finally:
            server.shutdown()
            worker.join()
