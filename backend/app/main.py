"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging
from pathlib import Path
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api.routes_archive import router as archive_router
from backend.app.engine.event_engine import load_event_template_library
from backend.app.api.routes_competition import router as competition_router
from backend.app.api.routes_houseguest import router as houseguest_router
from backend.app.api.routes_producer import router as producer_router
from backend.app.api.routes_relationship import router as relationship_router
from backend.app.api.routes_roster import router as roster_router
from backend.app.api.routes_season import router as season_router
from backend.app.api.websocket import ConnectionManager, router as websocket_router
from backend.app.config import get_settings
from backend.app.logging_utils import configure_logging
from backend.db.migrations import init_database

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
    """Initialize database and app-scoped runtime state at startup."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "backend_starting",
        extra={
            "context": {
                "database_path": str(Path(settings.database_path).expanduser().resolve()),
                "cors_origins": settings.cors_origins,
            }
        },
    )
    if not (settings.producer_api_key or "").strip():
        logger.warning(
            "producer_api_key_not_configured",
            extra={
                "context": {
                    "warning": "State-mutating season and producer routes will return 503 until PRODUCER_API_KEY is set."
                }
            },
        )
    init_database(str(Path(settings.database_path).expanduser().resolve()))
    # Validate the event template library once at startup so any authoring
    # mistakes are caught immediately, not buried in per-call hot-path errors.
    load_event_template_library()
    app.state.connection_manager = ConnectionManager()
    logger.info("backend_started")
    yield
    logger.info("backend_shutdown")


def create_app() -> FastAPI:
    """Create and configure the FastAPI app."""
    settings = get_settings()
    app = FastAPI(
        title="Big Brother Simulation API",
        description="REST and WebSocket interface for the Big Brother simulation engine.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        """Log request metadata and latency for every HTTP call."""
        started_at = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            elapsed_ms = (time.perf_counter() - started_at) * 1000.0
            logger.exception(
                "request_failed",
                extra={
                    "context": {
                        "method": request.method,
                        "path": request.url.path,
                        "query": str(request.url.query),
                        "duration_ms": round(elapsed_ms, 2),
                    }
                },
            )
            raise

        elapsed_ms = (time.perf_counter() - started_at) * 1000.0
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        logger.info(
            "request_completed",
            extra={
                "context": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": round(elapsed_ms, 2),
                }
            },
        )
        return response

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        """Normalize HTTPException responses into a predictable JSON shape."""
        logger.warning(
            "http_exception",
            extra={
                "context": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": exc.status_code,
                    "detail": exc.detail,
                }
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_type": "http_error"},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        """Normalize request validation failures."""
        logger.warning(
            "request_validation_failed",
            extra={
                "context": {
                    "method": request.method,
                    "path": request.url.path,
                    "errors": exc.errors(),
                }
            },
        )
        return JSONResponse(
            status_code=422,
            content={"detail": exc.errors(), "error_type": "validation_error"},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """Return a consistent 500 response while preserving structured logs."""
        logger.exception(
            "unhandled_exception",
            extra={
                "context": {
                    "method": request.method,
                    "path": request.url.path,
                }
            },
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error.", "error_type": "internal_error"},
        )

    app.include_router(season_router)
    app.include_router(houseguest_router)
    app.include_router(competition_router)
    app.include_router(relationship_router)
    app.include_router(producer_router)
    app.include_router(roster_router)
    app.include_router(archive_router)
    app.include_router(websocket_router)

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()

__all__ = ["app", "create_app"]
