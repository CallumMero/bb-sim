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
    with client:
        create_response = client.post(
            "/api/seasons",
            json={"name": "Rewind/API", "houseguest_count": 8, "config": {"seed": 42}},
        )
        assert create_response.status_code == 201
        season_id = int(create_response.json()["season"]["id"])

        for _ in range(3):
            advance = client.post(f"/api/seasons/{season_id}/advance")
            assert advance.status_code == 200

        no_key = client.post(f"/api/seasons/{season_id}/rewind/1")
        assert no_key.status_code == 403

        rewind = client.post(
            f"/api/seasons/{season_id}/rewind/1",
            headers={"X-Producer-Key": "rewind-key"},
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
        finally:
            connection.close()
        assert future_week_count == 0

        end_season = client.post(f"/api/seasons/{season_id}/pacing/end-season")
        assert end_season.status_code == 200
        assert end_season.json()["state"]["season"]["status"] == "complete"

        archive = client.get("/api/archive")
        assert archive.status_code == 200
        archive_ids = {int(item["season_id"]) for item in archive.json()["seasons"]}
        assert season_id in archive_ids

        archive_detail = client.get(f"/api/archive/{season_id}")
        assert archive_detail.status_code == 200
        assert len(archive_detail.json()["standings"]) == 8

        roster = client.get("/api/roster")
        assert roster.status_code == 200
        assert len(roster.json()["items"]) >= 8
        global_id = int(roster.json()["items"][0]["id"])

        roster_profile = client.get(f"/api/roster/{global_id}")
        assert roster_profile.status_code == 200
        assert "season_appearances" in roster_profile.json()


def test_season_lock_returns_conflict_when_already_held(tmp_path: Path) -> None:
    """Section 39.1 lock: advancing while season lock is held should return 409."""
    client = _build_client(tmp_path, producer_key="lock-key")
    with client:
        created = client.post("/api/seasons", json={"name": "Lock Test", "houseguest_count": 8, "config": {}})
        assert created.status_code == 201
        season_id = int(created.json()["season"]["id"])

        class _AlwaysLocked:
            @staticmethod
            def locked() -> bool:
                return True

        client.app.state.season_locks = {season_id: _AlwaysLocked()}

        response = client.post(f"/api/seasons/{season_id}/advance")
        assert response.status_code == 409

        producer_response = client.post(
            f"/api/seasons/{season_id}/producer/inject-twist",
            json={"twist_type": "double_eviction", "target_week": 2, "params": {}},
            headers={"X-Producer-Key": "lock-key"},
        )
        assert producer_response.status_code == 409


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
