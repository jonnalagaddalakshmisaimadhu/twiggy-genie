import json
from zipfile import ZipFile

import pytest

from scripts.package_vercel import ROOT, package

ORIGIN = "https://twiggy-genie-api-sv1b.onrender.com"


def test_submission_routes_and_static_bundle(tmp_path):
    config = (ROOT / "frontend/vercel.json").read_bytes()
    (tmp_path / "vercel.json").write_bytes(config)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(ORIGIN)
    (dist / "app.js").write_text("export {}")
    target = tmp_path / "site.zip"
    package(tmp_path, target)
    with ZipFile(target) as archive:
        assert set(archive.namelist()) == {"index.html", "app.js", "vercel.json"}
        static = json.loads(archive.read("vercel.json"))
    assert set(static) == {"headers", "rewrites"}
    assert static["headers"] == json.loads(config)["headers"]
    assert static["rewrites"] == [
        {"source": path, "destination": ORIGIN + path}
        for path in ("/mcp", "/api/:path*", "/ready", "/health")
    ]


def test_reject_wrong_build_or_unexpected_files(tmp_path):
    (tmp_path / "vercel.json").write_bytes((ROOT / "frontend/vercel.json").read_bytes())
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("local")
    target = tmp_path / "site.zip"
    with pytest.raises(ValueError, match="VITE_API_ORIGIN"):
        package(tmp_path, target)
    (dist / "index.html").write_text(ORIGIN)
    (dist / ".env").touch()
    with pytest.raises(ValueError, match="Unexpected file"):
        package(tmp_path, target)
    assert not target.exists()
