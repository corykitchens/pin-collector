"""FastAPI application: /api routes plus the built React app on the same origin."""

import logging
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.deps import csrf_protect, require_session
from app.api.routes import artists, auth, data, displays, health, media, photos, pins, places, stats, terms
from app.core.config import get_settings
from app.core.errors import install_error_handlers

log = logging.getLogger("pin_collector")

# So the PWA manifest is served with the right type.
mimetypes.add_type("application/manifest+json", ".webmanifest")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Housekeeping: drop expired sessions at startup. Never block startup on it.
    try:
        from app.api.routes.auth import purge_expired_sessions
        from app.db.session import get_sessionmaker

        with get_sessionmaker()() as db:
            purge_expired_sessions(db)
            db.commit()
    except Exception as exc:  # pragma: no cover
        log.warning("Session cleanup skipped: %s", exc)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Pin Collector API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    install_error_handlers(app)

    api = APIRouter(prefix="/api")

    # Public: health and login (login is still CSRF-protected).
    api.include_router(health.router)
    api.include_router(auth.router)

    # Everything else requires a signed-in session and passes the CSRF check.
    protected = APIRouter(dependencies=[Depends(csrf_protect), Depends(require_session)])
    for router in (
        pins.router,
        photos.router,
        media.router,
        artists.router,
        terms.categories_router,
        terms.themes_router,
        places.locations_router,
        places.events_router,
        displays.router,
        stats.router,
        data.router,
    ):
        protected.include_router(router)
    api.include_router(protected)
    app.include_router(api)

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_not_found(path: str) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": "Not found", "code": "not_found", "fields": {}})

    _mount_frontend(app, settings.static_dir)
    return app


def _mount_frontend(app: FastAPI, static_dir: Path) -> None:
    """Serve the Vite build. Unknown paths get index.html so client-side routes work."""
    index = static_dir / "index.html"
    if not index.is_file():
        return  # development: the Vite dev server serves the frontend
    assets = static_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")
    root = static_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = (static_dir / path).resolve()
        if path and candidate.is_file() and root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


app = create_app()
