"""API router exports."""

from backend.app.api.routes_archive import router as archive_router
from backend.app.api.routes_competition import router as competition_router
from backend.app.api.routes_houseguest import router as houseguest_router
from backend.app.api.routes_producer import router as producer_router
from backend.app.api.routes_relationship import router as relationship_router
from backend.app.api.routes_roster import router as roster_router
from backend.app.api.routes_season import router as season_router
from backend.app.api.websocket import ConnectionManager, router as websocket_router

__all__ = [
    "ConnectionManager",
    "archive_router",
    "competition_router",
    "houseguest_router",
    "producer_router",
    "relationship_router",
    "roster_router",
    "season_router",
    "websocket_router",
]
