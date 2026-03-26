"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.routes_competition import router as competition_router
from backend.app.api.routes_houseguest import router as houseguest_router
from backend.app.api.routes_producer import router as producer_router
from backend.app.api.routes_relationship import router as relationship_router
from backend.app.api.routes_season import router as season_router
from backend.app.api.websocket import ConnectionManager, router as websocket_router
from backend.app.config import get_settings
from backend.db.migrations import init_database


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
    """Initialize database and app-scoped runtime state at startup."""
    settings = get_settings()
    init_database(str(Path(settings.database_path).expanduser().resolve()))
    app.state.connection_manager = ConnectionManager()
    yield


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

    app.include_router(season_router)
    app.include_router(houseguest_router)
    app.include_router(competition_router)
    app.include_router(relationship_router)
    app.include_router(producer_router)
    app.include_router(websocket_router)

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()

__all__ = ["app", "create_app"]
