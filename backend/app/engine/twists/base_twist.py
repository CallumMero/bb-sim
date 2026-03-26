"""Base contract for all twist implementations."""

from __future__ import annotations

from abc import ABC, abstractmethod
import json
from random import Random
import sqlite3
from typing import Any

from backend.app.models.relationship import RelationshipNetwork
from backend.app.models.season import Season
from backend.app.models.week import Week


class BaseTwist(ABC):
    """Abstract base class used by all twist modules."""

    twist_type: str

    @abstractmethod
    def activate(
        self,
        season: Season,
        week: Week,
        *,
        connection: sqlite3.Connection,
        rng: Random,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Activate the twist for a target week."""

    @abstractmethod
    def resolve(
        self,
        season: Season,
        week: Week,
        *,
        relationships: RelationshipNetwork,
        connection: sqlite3.Connection,
        rng: Random,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Resolve twist outcomes once the relevant phase has occurred."""

    @abstractmethod
    def get_description(self) -> str:
        """Return a concise human-readable description."""

    def _persist_season_config(self, season: Season, connection: sqlite3.Connection) -> None:
        """Persist the mutated in-memory season config to SQLite."""
        connection.execute(
            """
            UPDATE seasons
            SET config_json = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (json.dumps(season.config), season.id),
        )
