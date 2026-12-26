"""Same-origin production build. Mount after all API and MCP routes."""

from pathlib import Path

from fastapi import FastAPI
from starlette.staticfiles import StaticFiles

from .main import create_app

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def mount_frontend(app: FastAPI) -> None:
    if not (DIST / "index.html").is_file():
        raise RuntimeError("Run npm run build --prefix frontend before serving the web UI.")
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")

    @app.middleware("http")
    async def browser_headers(request, call_next):
        response = await call_next(request)
        if request.url.path in {"/", "/index.html"}:
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; connect-src 'self'; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            )
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
        return response


def create_web_app() -> FastAPI:
    app = create_app()
    mount_frontend(app)
    return app
