"""Explicit browser suite with the real API, MCP and a disposable PostgreSQL schema."""

import asyncio
import os
import shutil
import subprocess
from pathlib import Path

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


async def test_browser(moving, base_url):
    result = await asyncio.to_thread(
        subprocess.run,
        [shutil.which("node"), "node_modules/@playwright/test/cli.js", "test", "--reporter=list"],
        cwd=FRONTEND,
        env={**os.environ, "GENIE_API": base_url},
        capture_output=True,
        timeout=460,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    print(result.stdout.decode(errors="replace")[-3200:])
    if result.returncode:
        pytest.fail(result.stderr.decode(errors="replace")[-500:] or "Browser checks failed")
