"""Section 35-39 validation coverage (reputation, persistence, hardening)."""

from __future__ import annotations

import os
from pathlib import Path
import random
import shutil

from fastapi.testclient import TestClient

from backend.app.config import get_settings
from backend.app.database import get_connection
from backend.app.engine.between_seasons import decay_relationships
from backend.app.engine.mortality import get_mortality_probability
from backend.app.engine.reputation import calculate_veteran_threat_modifier
from backend.app.engine.season_manager import create_season, run_full_season
from backend.app.main import create_app
from backend.db import migrations as migrations_module
from backend.db.migrations import init_database


def _build_client(tmp_path: Path, *, producer_key: str = "dev-producer-key") -> TestClient:
    """Create a test client against an isolated DB and producer-key setting."""
    db_path = tmp_path / "section35_39.db"
    os.environ["DATABASE_PATH"] = str(db_path)
    os.environ["PRODUCER_API_KEY"] = producer_key
    get_settings.cache_clear()
    app = create_app()
    return TestClient(app)


def test_veteran_threat_dilution_and_relationship_decay_behaviors() -> None:
    """Core Section 35/36 math should preserve expected directional behavior."""
    solo_threat = calculate_veteran_threat_modifier({"threat_base": 80.0}, cast_veterans_count=1)
    all_stars_threat = calculate_veteran_threat_modifier({"threat_base": 80.0}, cast_veterans_count=14)
    assert solo_threat > all_stars_threat
    assert all_stars_threat > 0

    high_empathy = decay_relationships(
        {
            "personal_affinity": 60.0,
            "strategic_assessment": 60.0,
            "trust": 60.0,
            "empathy_a": 85.0,
            "empathy_b": 82.0,
            "loyalty_a": 50.0,
            "loyalty_b": 50.0,
        },
        years_apart=3,
    )
    low_empathy = decay_relationships(
        {
            "personal_affinity": 60.0,
            "strategic_assessment": 60.0,
            "trust": 60.0,
            "empathy_a": 30.0,
            "empathy_b": 28.0,
            "loyalty_a": 50.0,
            "loyalty_b": 50.0,
        },
        years_apart=3,
    )
    assert abs(high_empathy["personal_affinity"]) > abs(low_empathy["personal_affinity"])
    assert abs(high_empathy["strategic_assessment"]) < 60.0


def test_mortality_probability_tiers_interpolate_safely() -> None:
    """Section 37 mortality tiers should be monotonic and hit configured anchor points."""
    assert get_mortality_probability(25) == 0.0001
    assert get_mortality_probability(49) == 0.0005
    assert get_mortality_probability(59) == 0.0020
    assert get_mortality_probability(69) == 0.0080
    assert get_mortality_probability(79) == 0.0250
    assert get_mortality_probability(89) == 0.0800
    assert get_mortality_probability(99) == 0.2000
    assert get_mortality_probability(120) == 0.4000


def _season_signature(db_path: Path, *, seed: int) -> tuple[int | None, int | None, list[int | None], list[int | None]]:
    """Build deterministic signature for one fully simulated seeded season."""
    season = create_season(
        {
            "name": "Seed Signature",
            "houseguest_count": 10,
            "seed": seed,
            "finale_threshold": 2,
        },
        db_path=db_path,
        rng=random.Random(999),
    )
    finale = run_full_season(season, db_path=db_path)
    connection = get_connection(db_path=db_path)
    try:
        eviction_rows = connection.execute(
            """
            SELECT evicted_id
            FROM weeks
            WHERE season_id = ?
            ORDER BY week_number ASC;
            """,
            (season.id,),
        ).fetchall()
        hoh_rows = connection.execute(
            """
            SELECT c.winner_id
            FROM competitions c
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ? AND c.comp_type = 'hoh'
            ORDER BY w.week_number ASC, c.id ASC;
            """,
            (season.id,),
        ).fetchall()
    finally:
        connection.close()
    return (
        finale.get("winner_id"),
        finale.get("runner_up_id"),
        [row["evicted_id"] for row in eviction_rows],
        [row["winner_id"] for row in hoh_rows],
    )


def test_seeded_full_simulation_is_reproducible(tmp_path: Path) -> None:
    """Section 39.3: same seed should reproduce same season outcomes."""
    db_one = tmp_path / "section39_seed_one.db"
    db_two = tmp_path / "section39_seed_two.db"
    if db_one.exists():
        db_one.unlink()
    if db_two.exists():
        db_two.unlink()
    sig_one = _season_signature(db_one, seed=42)
    sig_two = _season_signature(db_two, seed=42)
    assert sig_one == sig_two


def test_rewind_guard_and_roster_archive_endpoints(tmp_path: Path) -> None:
    """Section 38/39 API behavior: rewind key guard + roster/archive availability."""
    client = _build_client(tmp_path, producer_key="rewind-key")
    producer_headers = {"X-Producer-Key": "rewind-key"}
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "Rewind/API", "houseguest_count": 12, "config": {"seed": 42}},
            headers=producer_headers,
        )
        assert create_response.status_code == 201
        season_id = int(create_response.json()["season"]["id"])

        for _ in range(3):
            advance = client.post(f"/api/seasons/{season_id}/advance", headers=producer_headers)
            assert advance.status_code == 200

        connection = get_connection(db_path=Path(os.environ["DATABASE_PATH"]))
        try:
            future_event_row = connection.execute(
                """
                SELECT e.id
                FROM events e
                INNER JOIN weeks w ON w.id = e.week_id
                WHERE w.season_id = ? AND w.week_number = 3
                ORDER BY e.id DESC
                LIMIT 1;
                """,
                (season_id,),
            ).fetchone()
            assert future_event_row is not None
            connection.execute(
                """
                INSERT INTO narrative_log (event_id, week_id, houseguest_id, narrative_type, content, source)
                VALUES (?, NULL, NULL, 'commentary', 'rewind_orphan_cleanup_probe', 'template');
                """,
                (int(future_event_row["id"]),),
            )
            connection.commit()
        finally:
            connection.close()

        no_key = client.post(f"/api/seasons/{season_id}/rewind/1")
        assert no_key.status_code == 403

        rewind = client.post(
            f"/api/seasons/{season_id}/rewind/1",
            headers=producer_headers,
        )
        assert rewind.status_code == 200
        assert int(rewind.json()["season"]["current_week"]) == 1

        connection = get_connection(db_path=Path(os.environ["DATABASE_PATH"]))
        try:
            future_week_count = int(
                connection.execute(
                    "SELECT COUNT(*) AS c FROM weeks WHERE season_id = ? AND week_number > 1;",
                    (season_id,),
                ).fetchone()["c"]
            )
            orphan_narrative_count = int(
                connection.execute(
                    "SELECT COUNT(*) AS c FROM narrative_log WHERE content = 'rewind_orphan_cleanup_probe';"
                ).fetchone()["c"]
            )
        finally:
            connection.close()
        assert future_week_count == 0
        assert orphan_narrative_count == 0

        end_season = client.post(f"/api/seasons/{season_id}/pacing/end-season", headers=producer_headers)
        assert end_season.status_code == 200
        assert end_season.json()["state"]["season"]["status"] == "complete"

        archive = client.get("/api/archive")
        assert archive.status_code == 200
        archive_ids = {int(item["season_id"]) for item in archive.json()["seasons"]}
        assert season_id in archive_ids

        archive_detail = client.get(f"/api/archive/{season_id}")
        assert archive_detail.status_code == 200
        assert len(archive_detail.json()["standings"]) == 12

        roster = client.get("/api/roster")
        assert roster.status_code == 200
        assert len(roster.json()["items"]) >= 12
        global_id = int(roster.json()["items"][0]["id"])

        roster_profile = client.get(f"/api/roster/{global_id}")
        assert roster_profile.status_code == 200
        assert "season_appearances" in roster_profile.json()


def test_season_lock_returns_conflict_when_already_held(tmp_path: Path) -> None:
    """Section 39.1 lock: advancing while season lock is held should return 409."""
    client = _build_client(tmp_path, producer_key="lock-key")
    producer_headers = {"X-Producer-Key": "lock-key"}
    with client:
        created = client.post(
            "/api/seasons",
            json={"name": "Lock Test", "houseguest_count": 12, "config": {}},
            headers=producer_headers,
        )
        assert created.status_code == 201
        season_id = int(created.json()["season"]["id"])

        class _AlwaysLocked:
            @staticmethod
            def locked() -> bool:
                return True

        client.app.state.season_locks = {season_id: _AlwaysLocked()}

        response = client.post(f"/api/seasons/{season_id}/advance", headers=producer_headers)
        assert response.status_code == 409

        producer_response = client.post(
            f"/api/seasons/{season_id}/producer/inject-twist",
            json={"twist_type": "double_eviction", "target_week": 2, "params": {}},
            headers=producer_headers,
        )
        assert producer_response.status_code == 409


def test_force_nomination_validates_inputs_and_still_allows_valid_payload(tmp_path: Path) -> None:
    """Producer forced nominations should validate identity/season/week constraints."""
    client = _build_client(tmp_path, producer_key="force-key")
    producer_headers = {"X-Producer-Key": "force-key"}
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "Force Nomination Validation", "houseguest_count": 12, "config": {"seed": 7}},
            headers=producer_headers,
        )
        assert create_response.status_code == 201
        season_payload = create_response.json()
        season_id = int(season_payload["season"]["id"])
        active_ids = [int(hg["id"]) for hg in season_payload["houseguests"]]
        assert len(active_ids) >= 3

        same_role = client.post(
            f"/api/seasons/{season_id}/producer/force-nomination",
            json={"hoh_id": active_ids[0], "nominee_1_id": active_ids[0], "nominee_2_id": active_ids[1]},
            headers=producer_headers,
        )
        assert same_role.status_code == 422

        missing_id = client.post(
            f"/api/seasons/{season_id}/producer/force-nomination",
            json={"hoh_id": active_ids[0], "nominee_1_id": active_ids[1], "nominee_2_id": 999_999},
            headers=producer_headers,
        )
        assert missing_id.status_code == 404

        non_future_week = client.post(
            f"/api/seasons/{season_id}/producer/force-nomination",
            json={
                "week_number": 0,
                "hoh_id": active_ids[0],
                "nominee_1_id": active_ids[1],
                "nominee_2_id": active_ids[2],
            },
            headers=producer_headers,
        )
        assert non_future_week.status_code == 422

        valid_payload = client.post(
            f"/api/seasons/{season_id}/producer/force-nomination",
            json={"hoh_id": active_ids[0], "nominee_1_id": active_ids[1], "nominee_2_id": active_ids[2]},
            headers=producer_headers,
        )
        assert valid_payload.status_code == 200
        forced_nomination = valid_payload.json()["forced_nomination"]
        assert int(forced_nomination["hoh_id"]) == active_ids[0]
        assert int(forced_nomination["nominee_1_id"]) == active_ids[1]
        assert int(forced_nomination["nominee_2_id"]) == active_ids[2]


def test_malformed_config_json_is_handled_without_500s(tmp_path: Path) -> None:
    """Season/producers routes should safely handle malformed persisted config JSON."""
    client = _build_client(tmp_path, producer_key="config-key")
    producer_headers = {"X-Producer-Key": "config-key"}
    with client:
        created = client.post(
            "/api/seasons",
            json={"name": "Malformed Config", "houseguest_count": 12, "config": {}},
            headers=producer_headers,
        )
        assert created.status_code == 201
        season_id = int(created.json()["season"]["id"])

        connection = get_connection(db_path=Path(os.environ["DATABASE_PATH"]))
        try:
            connection.execute(
                "UPDATE seasons SET config_json = ? WHERE id = ?;",
                ("{bad-json", season_id),
            )
            connection.commit()
        finally:
            connection.close()

        seasons_response = client.get("/api/seasons")
        assert seasons_response.status_code == 200
        matching = [row for row in seasons_response.json()["seasons"] if int(row["id"]) == season_id]
        assert matching
        assert matching[0]["config"] == {}

        season_response = client.get(f"/api/seasons/{season_id}")
        assert season_response.status_code == 200
        season_config = season_response.json()["season"]["config"]
        assert isinstance(season_config, dict)
        assert int(season_config["seed"]) == int(season_config["rng_seed"])

        producer_response = client.post(
            f"/api/seasons/{season_id}/producer/inject-twist",
            json={"twist_type": "double_eviction", "target_week": 2, "params": {}},
            headers=producer_headers,
        )
        assert producer_response.status_code == 200


def test_completed_season_cannot_be_advanced_or_rerun(tmp_path: Path) -> None:
    """Completed seasons should reject additional weekly/full run commands."""
    client = _build_client(tmp_path, producer_key="complete-key")
    producer_headers = {"X-Producer-Key": "complete-key"}
    with client:
        created = client.post(
            "/api/seasons",
            json={"name": "Complete Guard", "houseguest_count": 12, "config": {"seed": 42}},
            headers=producer_headers,
        )
        assert created.status_code == 201
        season_id = int(created.json()["season"]["id"])

        end_season = client.post(f"/api/seasons/{season_id}/pacing/end-season", headers=producer_headers)
        assert end_season.status_code == 200
        assert end_season.json()["state"]["season"]["status"] == "complete"

        advance_again = client.post(f"/api/seasons/{season_id}/advance", headers=producer_headers)
        assert advance_again.status_code == 409

        run_full_again = client.post(f"/api/seasons/{season_id}/run-full", headers=producer_headers)
        assert run_full_again.status_code == 409


def test_numbered_sql_migrations_apply_forward_versions(tmp_path: Path) -> None:
    """Section 39.5: init_database should apply new higher-numbered migration files."""
    db_path = tmp_path / "migration_upgrade.db"
    custom_migrations = tmp_path / "migrations"
    custom_migrations.mkdir(parents=True, exist_ok=True)

    for migration_file in migrations_module.MIGRATIONS_DIR.glob("*.sql"):
        shutil.copy2(migration_file, custom_migrations / migration_file.name)
    (custom_migrations / "900_add_test_flag.sql").write_text(
        "ALTER TABLE seasons ADD COLUMN test_flag INTEGER NOT NULL DEFAULT 0;",
        encoding="utf-8",
    )

    original_dir = migrations_module.MIGRATIONS_DIR
    migrations_module.MIGRATIONS_DIR = custom_migrations
    try:
        init_database(str(db_path))
    finally:
        migrations_module.MIGRATIONS_DIR = original_dir

    connection = get_connection(db_path=db_path)
    try:
        columns = {
            str(row["name"])
            for row in connection.execute("PRAGMA table_info('seasons');").fetchall()
        }
        version = int(connection.execute("SELECT version FROM schema_version WHERE id = 1;").fetchone()["version"])
    finally:
        connection.close()

    assert "test_flag" in columns
    assert version >= 900
