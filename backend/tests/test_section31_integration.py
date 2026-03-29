"""Section 31 end-to-end integration coverage."""

from __future__ import annotations

import os
from pathlib import Path
import time

from fastapi.testclient import TestClient

from backend.app.config import get_settings
from backend.app.main import create_app


def _build_client(tmp_path: Path) -> TestClient:
    """Create a TestClient bound to an isolated temporary SQLite path."""
    db_path = tmp_path / "section31_test.db"
    os.environ["DATABASE_PATH"] = str(db_path)
    os.environ["PRODUCER_API_KEY"] = "dev-producer-key"
    get_settings.cache_clear()
    app = create_app()
    return TestClient(app)


def _drain_until(websocket, stop_type: str, max_messages: int = 2000) -> list[str]:
    """Read websocket events until one target type appears (inclusive)."""
    event_types: list[str] = []
    for _ in range(max_messages):
        payload = websocket.receive_json()
        event_type = str(payload["type"])
        event_types.append(event_type)
        if event_type == stop_type:
            return event_types
    raise AssertionError(f"Did not receive '{stop_type}' within {max_messages} websocket messages.")


def _relationship_snapshot(items: list[dict[str, object]]) -> dict[tuple[int, int], tuple[float, float, float]]:
    """Build quick lookup for relationship value deltas."""
    return {
        (int(item["houseguest_a_id"]), int(item["houseguest_b_id"])): (
            float(item["personal_affinity"]),
            float(item["strategic_assessment"]),
            float(item["trust"]),
        )
        for item in items
    }


def test_section31_full_stack_flow_passes(tmp_path: Path) -> None:
    """Validate Section 31 flow: pacing, producer injection, websocket stream, replay, and finale."""
    client = _build_client(tmp_path)
    producer_headers = {"X-Producer-Key": "dev-producer-key"}
    with client:
        create_response = client.post(
            "/api/seasons",
            json={
                "name": "Section 31 E2E",
                "houseguest_count": 14,
                "config": {"twist_schedule": [{"type": "double_eviction", "week": 4, "params": {}}]},
            },
            headers=producer_headers,
        )
        assert create_response.status_code == 201
        season_id = int(create_response.json()["season"]["id"])

        houseguest_response = client.get(f"/api/seasons/{season_id}/houseguests", params={"mode": "production"})
        assert houseguest_response.status_code == 200
        houseguests = houseguest_response.json()["houseguests"]
        assert len(houseguests) == 14
        for houseguest in houseguests:
            assert str(houseguest["archetype"]).strip() != ""
            assert len(dict(houseguest["visible_attributes"])) >= 10

        baseline_relationships_response = client.get(f"/api/seasons/{season_id}/relationships")
        assert baseline_relationships_response.status_code == 200
        baseline_snapshot = _relationship_snapshot(baseline_relationships_response.json()["relationships"])

        all_ws_types: list[str] = []
        with client.websocket_connect(f"/ws/seasons/{season_id}") as websocket:
            first_message = websocket.receive_json()
            assert first_message["type"] == "simulation_started"
            all_ws_types.append(str(first_message["type"]))

            # Step-by-step week 1 through Next Event pacing.
            next_event_response = client.post(f"/api/seasons/{season_id}/pacing/next-event", headers=producer_headers)
            assert next_event_response.status_code == 200
            next_event_payload = next_event_response.json()
            week_one_detail = next_event_payload["week_detail"]
            assert week_one_detail["week"]["week_number"] == 1
            assert week_one_detail["week"]["status"] == "complete"
            assert len(week_one_detail["votes"]) > 0
            assert {"hoh", "veto"}.issubset({comp["comp_type"] for comp in week_one_detail["competitions"]})
            assert {"nomination", "veto_ceremony", "eviction"}.issubset(
                {event["event_type"] for event in week_one_detail["events"]}
            )

            week_one_ws_types = _drain_until(websocket, "week_complete")
            all_ws_types.extend(week_one_ws_types)
            assert "probability_distribution" in week_one_ws_types
            assert "competition_result" in week_one_ws_types
            assert week_one_ws_types.index("probability_distribution") < week_one_ws_types.index("competition_result")

            # Weeks 2-4 via End of Week pacing.
            for expected_week in (2, 3, 4):
                end_week_response = client.post(f"/api/seasons/{season_id}/pacing/end-week", headers=producer_headers)
                assert end_week_response.status_code == 200
                payload = end_week_response.json()
                assert payload["week"]["week_number"] == expected_week
                assert payload["week"]["status"] == "complete"
                all_ws_types.extend(_drain_until(websocket, "week_complete"))

            # Producer injects a new Double Eviction for next week.
            state_before_inject = client.get(f"/api/seasons/{season_id}").json()
            active_before = len(
                [houseguest for houseguest in state_before_inject["houseguests"] if houseguest["status"] == "active"]
            )
            target_week = int(state_before_inject["season"]["current_week"]) + 1
            inject_response = client.post(
                f"/api/seasons/{season_id}/producer/inject-twist",
                json={"twist_type": "double_eviction", "target_week": target_week, "params": {}},
                headers=producer_headers,
            )
            assert inject_response.status_code == 200

            injected_week_response = client.post(f"/api/seasons/{season_id}/pacing/end-week", headers=producer_headers)
            assert injected_week_response.status_code == 200
            injected_week_payload = injected_week_response.json()
            assert injected_week_payload["week"]["week_number"] == target_week
            assert bool(injected_week_payload["week"]["is_double_eviction"]) is True
            all_ws_types.extend(_drain_until(websocket, "week_complete"))

            state_after_inject_week = client.get(f"/api/seasons/{season_id}").json()
            active_after = len(
                [houseguest for houseguest in state_after_inject_week["houseguests"] if houseguest["status"] == "active"]
            )
            assert active_before - active_after == 2

            # Fast run remainder of season and verify season_complete stream + timing target.
            start = time.perf_counter()
            end_season_response = client.post(f"/api/seasons/{season_id}/pacing/end-season", headers=producer_headers)
            duration_seconds = time.perf_counter() - start
            assert end_season_response.status_code == 200
            assert duration_seconds < 60

            all_ws_types.extend(_drain_until(websocket, "season_complete"))

        end_season_payload = end_season_response.json()
        assert end_season_payload["mode"] == "end_season"
        assert end_season_payload["state"]["season"]["status"] == "complete"
        assert end_season_payload["finale"]["winner_id"] is not None
        assert len(end_season_payload["finale"]["jury_votes"]) > 0

        # Timeline/replay checks.
        weeks_response = client.get(f"/api/seasons/{season_id}/weeks")
        assert weeks_response.status_code == 200
        weeks = weeks_response.json()["weeks"]
        assert len(weeks) >= 5
        week_one_replay = client.get(f"/api/seasons/{season_id}/weeks/1")
        assert week_one_replay.status_code == 200
        week_one_replay_payload = week_one_replay.json()
        assert len(week_one_replay_payload["events"]) > 0
        assert len(week_one_replay_payload["competitions"]) >= 2
        assert len(week_one_replay_payload["votes"]) > 0

        # Relationship web data should evolve over weekly events.
        relationships_after_response = client.get(f"/api/seasons/{season_id}/relationships")
        assert relationships_after_response.status_code == 200
        after_snapshot = _relationship_snapshot(relationships_after_response.json()["relationships"])
        assert any(after_snapshot[key] != baseline_snapshot[key] for key in baseline_snapshot.keys())

        # Diary room/confessional presence.
        narrative_response = client.get(f"/api/seasons/{season_id}/narrative")
        assert narrative_response.status_code == 200
        narrative_entries = narrative_response.json()["narrative"]
        assert len(narrative_entries) > 0
        assert any(entry["narrative_type"] == "confessional" for entry in narrative_entries)

        # Season stats API payloads contain real data.
        competitions_response = client.get(f"/api/seasons/{season_id}/competitions")
        assert competitions_response.status_code == 200
        assert len(competitions_response.json()["competitions"]) > 0
        assert len(relationships_after_response.json()["relationships"]) > 0

        required_ws_types = {
            "simulation_started",
            "week_started",
            "probability_distribution",
            "competition_result",
            "nomination",
            "veto_ceremony",
            "vote_cast",
            "eviction",
            "social_event",
            "confessional",
            "alliance_event",
            "modifier_applied",
            "week_complete",
            "season_complete",
        }
        assert required_ws_types.issubset(set(all_ws_types))
        assert "twist_activated" in set(all_ws_types)


def test_section31_all_pacing_controls_smoke(tmp_path: Path) -> None:
    """Smoke all pacing endpoints so UI control buttons map to live backend behavior."""
    client = _build_client(tmp_path)
    producer_headers = {"X-Producer-Key": "dev-producer-key"}
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "Section 31 Pacing Smoke", "houseguest_count": 10, "config": {}},
            headers=producer_headers,
        )
        assert create_response.status_code == 201
        season_id = int(create_response.json()["season"]["id"])

        next_event = client.post(f"/api/seasons/{season_id}/pacing/next-event", headers=producer_headers)
        assert next_event.status_code == 200
        assert next_event.json()["mode"] == "next_event"

        next_competition = client.post(f"/api/seasons/{season_id}/pacing/next-competition", headers=producer_headers)
        assert next_competition.status_code == 200
        assert next_competition.json()["mode"] == "next_competition"

        next_ceremony = client.post(f"/api/seasons/{season_id}/pacing/next-ceremony", headers=producer_headers)
        assert next_ceremony.status_code == 200
        assert next_ceremony.json()["mode"] == "next_ceremony"

        end_day = client.post(f"/api/seasons/{season_id}/pacing/end-day", headers=producer_headers)
        assert end_day.status_code == 200
        assert end_day.json()["mode"] == "end_day"

        end_week = client.post(f"/api/seasons/{season_id}/pacing/end-week", headers=producer_headers)
        assert end_week.status_code == 200
        assert end_week.json()["week"]["status"] == "complete"

        skip_weeks = client.post(
            f"/api/seasons/{season_id}/pacing/skip-weeks",
            json={"count": 2},
            headers=producer_headers,
        )
        assert skip_weeks.status_code == 200
        assert skip_weeks.json()["mode"] == "skip_weeks"
        assert len(skip_weeks.json()["weeks"]) == 2

        end_season = client.post(f"/api/seasons/{season_id}/pacing/end-season", headers=producer_headers)
        assert end_season.status_code == 200
        assert end_season.json()["mode"] == "end_season"
        assert end_season.json()["state"]["season"]["status"] == "complete"
