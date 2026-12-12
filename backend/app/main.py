"""CodeDoctor AI FastAPI application."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, db
from .routers import ai, analysis, builds, conversion, preview, projects, system

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("codedoctor")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.ensure_dirs()
    db.init_db()
    if config.SECRET == "dev-only-change-me" and config.ENV != "development":
        log.warning("CODEDOCTOR_SECRET is still the development default; set a strong secret before production use.")
    log.info("CodeDoctor AI ready — data directory: %s", config.DATA_DIR)
    yield


app = FastAPI(
    title="CodeDoctor AI",
    description="Universal code analyzer, AI fixer, converter, mobile preview and real APK builder.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_and_auth(request: Request, call_next):
    if config.API_TOKEN and request.url.path.startswith("/api"):
        if request.url.path != "/api/health":
            authorization = request.headers.get("authorization", "")
            query_token = request.query_params.get("access_token", "")
            preview_cookie = request.cookies.get("codedoctor_preview", "")
            is_asset = "/raw/" in request.url.path
            authorized = (
                authorization == f"Bearer {config.API_TOKEN}"
                or query_token == config.API_TOKEN
                or (is_asset and preview_cookie == config.API_TOKEN)
            )
            if not authorized:
                return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


for router in (system.router, projects.router, analysis.router, conversion.router, ai.router, preview.router, builds.router):
    app.include_router(router)


@app.exception_handler(ValueError)
async def value_error_handler(_request: Request, exc: ValueError):
    return JSONResponse({"detail": {"code": "invalid_request", "message": str(exc)}}, status_code=400)


FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets = FRONTEND_DIST / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        if full_path.startswith(("api/", "docs", "openapi.json", "ws/")):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        candidate = (FRONTEND_DIST / full_path).resolve()
        if FRONTEND_DIST.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        index = FRONTEND_DIST / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse({"detail": "Frontend build not found"}, status_code=404)
