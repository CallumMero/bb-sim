"""Section 33 production-readiness checks."""

from __future__ import annotations

import os
from pathlib import Path
import time

from fastapi.testclient import TestClient

from backend.app.config import get_settings
from backend.app.main import create_app
from backend.app.database import get_connection
from backend.db.migrations import init_database


def _build_client(tmp_path: Path) -> TestClient:
    """Create a TestClient bound to an isolated temporary SQLite path."""
    db_path = tmp_path / "section33_test.db"
    os.environ["DATABASE_PATH"] = str(db_path)
    os.environ["PRODUCER_API_KEY"] = "section33-key"
    get_settings.cache_clear()
    app = create_app()
    return TestClient(app)


def test_error_responses_are_structured(tmp_path: Path) -> None:
    """404 and validation failures should return normalized error payloads."""
    client = _build_client(tmp_path)
    producer_headers = {"X-Producer-Key": "section33-key"}
    with client:
        missing = client.get("/api/seasons/999999")
        assert missing.status_code == 404
        missing_payload = missing.json()
        assert "detail" in missing_payload
        assert missing_payload["error_type"] == "http_error"

        invalid_create = client.post(
            "/api/seasons",
            json={"name": "Bad", "houseguest_count": -1, "config": {}},
            headers=producer_headers,
        )
        assert invalid_create.status_code == 422
        invalid_payload = invalid_create.json()
        assert "detail" in invalid_payload
        assert invalid_payload["error_type"] == "validation_error"


def test_fast_sim_full_season_under_30_seconds(tmp_path: Path) -> None:
    """Fast-sim full season pacing should stay under the Section 33 target."""
    client = _build_client(tmp_path)
    producer_headers = {"X-Producer-Key": "section33-key"}
    with client:
        created = client.post(
            "/api/seasons",
            json={"name": "Section 33 Fast Sim", "houseguest_count": 14, "config": {}},
            headers=producer_headers,
        )
        assert created.status_code == 201
        season_id = int(created.json()["season"]["id"])

        started_at = time.perf_counter()
        completed = client.post(f"/api/seasons/{season_id}/pacing/end-season", headers=producer_headers)
        elapsed_seconds = time.perf_counter() - started_at

        assert completed.status_code == 200
        payload = completed.json()
        assert payload["state"]["season"]["status"] == "complete"
        assert elapsed_seconds < 30


def test_added_performance_indexes_exist(tmp_path: Path) -> None:
    """Section 33 index additions should exist after DB initialization."""
    db_path = tmp_path / "section33_indexes.db"
    init_database(str(db_path))

    connection = get_connection(db_path=db_path)
    try:
        index_rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'index';
            """
        ).fetchall()
    finally:
        connection.close()

    index_names = {str(row["name"]) for row in index_rows}
    expected = {
        "idx_houseguests_season_status",
        "idx_relationships_season_houseguest_a",
        "idx_events_week_day",
        "idx_competitions_week_type",
        "idx_competition_entries_competition_rank",
        "idx_votes_week_id",
        "idx_weeks_season_week_number",
        "idx_narrative_log_week_id",
        "idx_alliances_season_status",
        "idx_alliance_members_alliance_left_week",
    }
    assert expected.issubset(index_names)


def test_missing_producer_key_configuration_fails_closed(tmp_path: Path) -> None:
    """Mutating routes should return 503 when PRODUCER_API_KEY is unset."""
    db_path = tmp_path / "section33_missing_key.db"
    os.environ["DATABASE_PATH"] = str(db_path)
    os.environ.pop("PRODUCER_API_KEY", None)
    get_settings.cache_clear()
    app = create_app()
    client = TestClient(app)
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "No Key Config", "houseguest_count": 12, "config": {}},
            headers={"X-Producer-Key": "placeholder"},
        )
        assert create_response.status_code == 503
