"""FastAPI entrypoint for Twiggy Genie.

Serves:
- /health            Health check with DB/dataset diagnostics
- /api/...           REST Commerce API + auth + chat + eval token contract
- /mcp               Remote Streamable HTTP MCP server with Bearer auth
- /*                 Built React + TypeScript frontend static bundle (Phase 5)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings
from app.database import SessionLocal, init_db
from app.guardrails import TwiggyError
from app.mcp_server import build_authenticated_mcp_app
from app.models import Dish, Restaurant
from app.routes_api import router as api_router
from app.seed import get_dataset_source, seed_database

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("twiggy.main")

_mcp_holder: dict[str, ASGIApp | None] = {"app": None}


class _MCPDispatchMiddleware:
    """Route /mcp and /mcp/ directly to the authenticated MCP ASGI app without 307 redirects."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope.get("path", "") in ("/mcp", "/mcp/"):
            active_mcp = _mcp_holder["app"]
            if active_mcp is not None:
                await active_mcp(scope, receive, send)
                return
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        summary = seed_database(db)
    logger.info("Startup seed complete: %s", summary)
    if settings.environment.lower() == "production" and settings.jwt_secret_ephemeral:
        raise RuntimeError("JWT_SECRET must be set when ENVIRONMENT=production.")
    mcp_asgi, session_manager = build_authenticated_mcp_app()
    _mcp_holder["app"] = mcp_asgi
    async with session_manager.run():
        yield
    _mcp_holder["app"] = None


app = FastAPI(
    title="Twiggy Genie API",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Registered last so it runs first: intercepts /mcp and /mcp/ cleanly with zero redirect.
app.add_middleware(_MCPDispatchMiddleware)


@app.exception_handler(TwiggyError)
async def twiggy_error_handler(_request: Request, exc: TwiggyError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Invalid request payload.",
                "details": {"issues": exc.errors()[:5]},
            }
        },
    )


@app.exception_handler(Exception)
async def generic_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    # Never expose raw stack traces to evaluators/users.
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred."}},
    )


app.include_router(api_router)


from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


@app.get("/health", tags=["system"])
def health_check() -> dict:
    """Service health endpoint including catalog counts and active agent mode."""
    with SessionLocal() as db:
        restaurants_count = db.scalar(select(func.count()).select_from(Restaurant)) or 0
        dishes_count = db.scalar(select(func.count()).select_from(Dish)) or 0
    return {
        "status": "ok",
        "service": settings.app_name,
        "dataset_source": get_dataset_source(),
        "restaurants": restaurants_count,
        "dishes": dishes_count,
        "llm_configured": bool(settings.gemini_api_key),
    }


# Serve built React + TypeScript frontend as static files from the same origin.
_dist_dir = settings.frontend_dist_dir
if _dist_dir.exists():
    _assets_dir = _dist_dir / "assets"
    if _assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith(("api/", "mcp", "health")):
            raise TwiggyError("NOT_FOUND", f"Route '/{full_path}' not found.", status_code=404)
        candidate = (_dist_dir / full_path).resolve()
        # Path-traversal guard: only serve files strictly inside frontend/dist.
        if full_path and candidate.is_file() and str(candidate).startswith(str(_dist_dir.resolve())):
            return FileResponse(str(candidate))
        return FileResponse(str(_dist_dir / "index.html"))
