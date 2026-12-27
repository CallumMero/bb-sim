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
    os.environ["PRODUCER_API_KEY"] = "api-test-key"
    get_settings.cache_clear()
    app = create_app()
    return TestClient(app)


def test_season_endpoints_create_and_advance_three_weeks(tmp_path: Path) -> None:
    """Create season, advance 3 weeks, and verify returned structures remain consistent."""
    client = _build_client(tmp_path)
    producer_headers = {"X-Producer-Key": "api-test-key"}
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "API Test Season", "houseguest_count": 14, "config": {}},
            headers=producer_headers,
        )
        assert create_response.status_code == 201
        created_payload = create_response.json()
        season_id = int(created_payload["season"]["id"])
        assert len(created_payload["houseguests"]) == 14

        houseguests_response = client.get(f"/api/seasons/{season_id}/houseguests")
        assert houseguests_response.status_code == 200
        houseguests_payload = houseguests_response.json()
        assert len(houseguests_payload["houseguests"]) == 14
        for guest in created_payload["houseguests"]:
            assert guest["secondary_archetype"] and guest["secondary_archetype"] != guest["archetype"]
        labels = {g["id"]: g["secondary_archetype"] for g in created_payload["houseguests"]}
        assert labels == {g["id"]: g["secondary_archetype"] for g in houseguests_payload["houseguests"]}
        first = created_payload["houseguests"][0]["id"]
        profile = client.get(f"/api/seasons/{season_id}/houseguests/{first}").json()
        assert profile["houseguest"]["secondary_archetype"] == labels[first]

        for _ in range(3):
            advance_response = client.post(f"/api/seasons/{season_id}/advance", headers=producer_headers)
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


def test_create_season_accepts_only_classic_cast_sizes(tmp_path: Path) -> None:
    """Classic is 12 to 18 houseguests; other sizes are refused before anything is written."""
    client = _build_client(tmp_path)
    headers = {"X-Producer-Key": "api-test-key"}

    def create(count: int):
        body = {"name": f"Cast of {count}", "houseguest_count": count, "config": {}}
        return client.post("/api/seasons", json=body, headers=headers)

    with client:
        for count in (11, 19):
            assert create(count).status_code == 422
        assert client.get("/api/seasons").json()["seasons"] == []
        for count in (12, 18):
            created = create(count)
            assert created.status_code == 201
            assert len(created.json()["houseguests"]) == count


def test_websocket_announces_an_advance_without_results(tmp_path: Path) -> None:
    """Viewers hear that the season moved, in order, and nothing about what happened."""
    client = _build_client(tmp_path)
    producer_headers = {"X-Producer-Key": "api-test-key"}
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "WS Test Season", "houseguest_count": 12, "config": {}},
            headers=producer_headers,
        )
        assert create_response.status_code == 201
        season_id = int(create_response.json()["season"]["id"])

        with client.websocket_connect(f"/ws/seasons/{season_id}") as websocket:
            websocket.receive_json()  # Connection confirmation.
            advance_response = client.post(f"/api/seasons/{season_id}/advance", headers=producer_headers)
            assert advance_response.status_code == 200
            messages = [websocket.receive_json() for _ in range(3)]

        assert [message["type"] for message in messages] == [
            "simulation_started",
            "simulation_finished",
            "cursor_changed",
        ]
        assert messages[-1]["data"] == {"viewing": advance_response.json()["viewing"]}


def test_mutating_season_endpoints_require_producer_key(tmp_path: Path) -> None:
    """Season mutating routes should reject missing producer keys."""
    client = _build_client(tmp_path)
    with client:
        missing_key_create = client.post(
            "/api/seasons",
            json={"name": "Missing Key", "houseguest_count": 12, "config": {}},
        )
        assert missing_key_create.status_code == 403


def test_websocket_client_messages_are_ack_only_and_rate_limited(tmp_path: Path) -> None:
    """Client websocket messages should return acks/errors and not rebroadcast payloads."""
    client = _build_client(tmp_path)
    producer_headers = {"X-Producer-Key": "api-test-key"}
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "WS Client Message Test", "houseguest_count": 12, "config": {}},
            headers=producer_headers,
        )
        assert create_response.status_code == 201
        season_id = int(create_response.json()["season"]["id"])

        with client.websocket_connect(f"/ws/seasons/{season_id}") as websocket:
            connected = websocket.receive_json()
            assert connected["type"] == "simulation_started"

            websocket.send_text('{"action":"ping"}')
            ack = websocket.receive_json()
            assert ack["type"] == "client_ack"
            assert ack["data"]["action"] == "ping"

            websocket.send_text("too-fast")
            rate_limited = websocket.receive_json()
            assert rate_limited["type"] == "client_error"
            assert rate_limited["data"]["reason"] == "rate_limited"
