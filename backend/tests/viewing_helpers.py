"""Shared pieces for the viewing tests: an app client per database and raw-table oracles."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
from typing import Any

from fastapi.testclient import TestClient
import httpx

from backend.app.config import get_settings
from backend.app.database import get_connection
from backend.app.engine.season_manager import create_season
from backend.app.main import create_app
from backend.tests.season_helpers import play, play_out

HEADERS = {"X-Producer-Key": "viewing-key"}
CONTROLS = ("next-event", "next-competition", "next-ceremony", "end-day", "end-week", "skip-weeks", "end-season")


@contextmanager
def app_client(db_path: Path) -> Iterator[TestClient]:
    """Start a brand new app process state on a database."""
    previous = {key: os.environ.get(key) for key in ("DATABASE_PATH", "PRODUCER_API_KEY")}
    os.environ.update(DATABASE_PATH=str(db_path), PRODUCER_API_KEY=HEADERS["X-Producer-Key"])
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            yield client
    finally:
        for key, value in previous.items():
            os.environ.pop(key, None) if value is None else os.environ.__setitem__(key, value)
        get_settings.cache_clear()


def press(client: TestClient, season_id: int, control: str, **body: Any) -> httpx.Response:
    return client.post(f"/api/seasons/{season_id}/pacing/{control}", headers=HEADERS, json=body)


def new_season(db_path: Path, cast: int, seed: int) -> int:
    return create_season({"houseguest_count": cast, "seed": seed}, db_path=db_path).id


def simulate(db_path: Path, season_id: int, stages: int | None = None) -> None:
    """Simulate ahead of the viewer without touching the cursor."""
    if stages is None:
        play_out(db_path, season_id)
    else:
        play(db_path, stages, season_id)


def copy_database(source: Path, target: Path) -> Path:
    """Copy a database including its write-ahead log."""
    with closing(sqlite3.connect(source)) as reader, closing(sqlite3.connect(target)) as writer:
        reader.backup(writer)
    return target


def rows(db_path: Path, query: str, *parameters: Any) -> list[dict[str, Any]]:
    with closing(get_connection(db_path)) as connection:
        return [dict(row) for row in connection.execute(query, parameters)]


__all__ = [
    "CONTROLS",
    "HEADERS",
    "app_client",
    "copy_database",
    "new_season",
    "press",
    "rows",
    "simulate",
]
