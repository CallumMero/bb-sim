"""Integration tests for API sections 21-23."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.config import get_settings
from backend.app.main import create_app


def _build_client(tmp_path: Path) -> TestClient:
    """Create a TestClient bound to an isolated temporary SQLite path."""
    db_path = tmp_path / "api_test.db"
    os.environ["DATABASE_PATH"] = str(db_path)
    get_settings.cache_clear()
    app = create_app()
    return TestClient(app)


def test_season_endpoints_create_and_advance_three_weeks(tmp_path: Path) -> None:
    """Create season, advance 3 weeks, and verify returned structures remain consistent."""
    client = _build_client(tmp_path)
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "API Test Season", "houseguest_count": 14, "config": {}},
        )
        assert create_response.status_code == 201
        created_payload = create_response.json()
        season_id = int(created_payload["season"]["id"])
        assert len(created_payload["houseguests"]) == 14

        houseguests_response = client.get(f"/api/seasons/{season_id}/houseguests")
        assert houseguests_response.status_code == 200
        houseguests_payload = houseguests_response.json()
        assert len(houseguests_payload["houseguests"]) == 14

        for _ in range(3):
            advance_response = client.post(f"/api/seasons/{season_id}/advance")
            assert advance_response.status_code == 200
            week_payload = advance_response.json()
            assert week_payload["week"]["status"] == "complete"
            assert week_payload["week"]["hoh_id"] is not None
            assert week_payload["week"]["nominee_1_id"] is not None
            assert week_payload["week"]["nominee_2_id"] is not None
            assert week_payload["week"]["evicted_id"] is not None
            assert len(week_payload["competitions"]) >= 2

        state_response = client.get(f"/api/seasons/{season_id}")
        assert state_response.status_code == 200
        state_payload = state_response.json()
        assert int(state_payload["season"]["current_week"]) == 3

        competitions_response = client.get(f"/api/seasons/{season_id}/competitions")
        assert competitions_response.status_code == 200
        competitions = competitions_response.json()["competitions"]
        assert len(competitions) >= 6

        comp_detail_response = client.get(f"/api/seasons/{season_id}/competitions/{competitions[0]['id']}")
        assert comp_detail_response.status_code == 200
        comp_detail_payload = comp_detail_response.json()
        assert len(comp_detail_payload["entries"]) >= 2
        assert len(comp_detail_payload["probability_distribution"]) >= 2

        missing_response = client.get("/api/seasons/999999")
        assert missing_response.status_code == 404


def test_websocket_stream_orders_probability_before_result(tmp_path: Path) -> None:
    """WebSocket should receive probability_distribution before competition_result."""
    client = _build_client(tmp_path)
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "WS Test Season", "houseguest_count": 10, "config": {}},
        )
        assert create_response.status_code == 201
        season_id = int(create_response.json()["season"]["id"])

        event_types: list[str] = []
        with client.websocket_connect(f"/ws/seasons/{season_id}") as websocket:
            # Consume initial connection heartbeat.
            first = websocket.receive_json()
            event_types.append(first["type"])

            advance_response = client.post(f"/api/seasons/{season_id}/advance")
            assert advance_response.status_code == 200

            # Collect until week_complete.
            for _ in range(80):
                message = websocket.receive_json()
                event_type = str(message["type"])
                event_types.append(event_type)
                if event_type == "week_complete":
                    break

        assert "probability_distribution" in event_types
        assert "competition_result" in event_types
        assert event_types.index("probability_distribution") < event_types.index("competition_result")
