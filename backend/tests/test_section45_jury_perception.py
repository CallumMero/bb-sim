"""Section 45 tests for jury perception evolution and finale voting."""

from __future__ import annotations

import json
from pathlib import Path
import random

from backend.app.database import get_connection, transaction
from backend.app.engine.jury_perception import apply_personality_decay
from backend.app.engine.season_manager import create_season, run_finale, run_next_week
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.db.migrations import init_database


def _active_count(connection, season_id: int) -> int:  # noqa: ANN001
    """Return active houseguest count for one season."""
    row = connection.execute(
        "SELECT COUNT(*) AS c FROM houseguests WHERE season_id = ? AND status = 'active';",
        (season_id,),
    ).fetchone()
    return int(row["c"])


def _jury_count(connection, season_id: int) -> int:  # noqa: ANN001
    """Return jury houseguest count for one season."""
    row = connection.execute(
        "SELECT COUNT(*) AS c FROM houseguests WHERE season_id = ? AND status = 'jury';",
        (season_id,),
    ).fetchone()
    return int(row["c"])


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Return a neutral full attribute set."""
    attributes: dict[AttributeName, Attribute] = {}
    for attribute_name in AttributeName:
        attributes[attribute_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=attribute_name,
            base_value=50,
            current_value=50.0,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(houseguest_id: int) -> Houseguest:
    """Return a simple juror fixture for direct decay tests."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=f"HG{houseguest_id}",
        age=28,
        hometown="Seattle, WA",
        occupation="Engineer",
        archetype="STRATEGIST",
        status=HouseguestStatus.JURY,
        attributes=_build_attribute_set(houseguest_id),
    )


def test_jury_perception_tables_exist_after_init(tmp_path: Path) -> None:
    """Schema/migrations should include jury_respect and jury_bitterness tables."""
    db_path = tmp_path / "section45_schema.db"
    init_database(str(db_path))

    connection = get_connection(db_path=db_path)
    try:
        tables = {
            str(row["name"])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table';").fetchall()
        }
    finally:
        connection.close()

    assert {"jury_respect", "jury_bitterness", "jury_votes"}.issubset(tables)


def test_weekly_hook_initializes_and_updates_jury_perception(tmp_path: Path) -> None:
    """After jurors exist, weekly loop should populate jury perception tables."""
    db_path = tmp_path / "section45_weekly.db"
    season = create_season(
        {"name": "Section 45 Weekly", "houseguest_count": 8, "jury_start": 7},
        db_path=db_path,
        rng=random.Random(4501),
    )

    run_next_week(season, db_path=db_path, rng=random.Random(4502))
    run_next_week(season, db_path=db_path, rng=random.Random(4503))

    connection = get_connection(db_path=db_path)
    try:
        juror_count = _jury_count(connection, season.id)
        respect_rows = connection.execute(
            "SELECT respect FROM jury_respect WHERE season_id = ?;",
            (season.id,),
        ).fetchall()
        bitterness_rows = connection.execute(
            "SELECT bitterness FROM jury_bitterness WHERE season_id = ?;",
            (season.id,),
        ).fetchall()
    finally:
        connection.close()

    assert juror_count >= 1
    assert len(respect_rows) > 0
    assert len(bitterness_rows) > 0
    assert all(0.0 <= float(row["respect"]) <= 100.0 for row in respect_rows)
    assert all(0.0 <= float(row["bitterness"]) <= 100.0 for row in bitterness_rows)


def test_apply_personality_decay_reduces_bitterness_and_reverts_respect() -> None:
    """Personality decay should reduce bitterness and move respect toward neutral."""
    juror = _build_houseguest(1)
    juror.attributes.get(AttributeName.EMPATHY).base_value = 85
    juror.attributes.get(AttributeName.EMPATHY).current_value = 85.0
    juror.attributes.get(AttributeName.COMPOSURE).base_value = 80
    juror.attributes.get(AttributeName.COMPOSURE).current_value = 80.0
    juror.attributes.get(AttributeName.PERCEPTIVENESS).base_value = 75
    juror.attributes.get(AttributeName.PERCEPTIVENESS).current_value = 75.0

    new_respect, new_bitterness = apply_personality_decay(
        juror=juror,
        respect=80.0,
        bitterness=70.0,
    )
    assert new_bitterness < 70.0
    assert abs(new_respect - 50.0) < abs(80.0 - 50.0)


def test_finale_uses_jury_perception_ticket_distribution_and_logs_votes(tmp_path: Path) -> None:
    """Finale should respect juror perception tables and persist ticket distributions."""
    db_path = tmp_path / "section45_finale.db"
    season = create_season(
        {
            "name": "Section 45 Finale",
            "houseguest_count": 8,
            "jury_start": 7,
            "finale_threshold": 2,
        },
        db_path=db_path,
        rng=random.Random(4511),
    )

    while True:
        connection = get_connection(db_path=db_path)
        try:
            active_count = _active_count(connection, season.id)
        finally:
            connection.close()
        if active_count <= 2:
            break
        run_next_week(season, db_path=db_path, rng=random.Random(4512 + active_count))

    connection = get_connection(db_path=db_path)
    try:
        finalists = [
            int(row["id"])
            for row in connection.execute(
                "SELECT id FROM houseguests WHERE season_id = ? AND status = 'active' ORDER BY id ASC;",
                (season.id,),
            ).fetchall()
        ]
        jurors = [
            int(row["id"])
            for row in connection.execute(
                "SELECT id FROM houseguests WHERE season_id = ? AND status = 'jury' ORDER BY id ASC;",
                (season.id,),
            ).fetchall()
        ]
    finally:
        connection.close()

    assert len(finalists) == 2
    assert len(jurors) > 0
    preferred_finalist = finalists[0]
    other_finalist = finalists[1]

    with transaction(db_path=db_path) as connection:
        connection.execute("DELETE FROM jury_respect WHERE season_id = ?;", (season.id,))
        connection.execute("DELETE FROM jury_bitterness WHERE season_id = ?;", (season.id,))
        for juror_id in jurors:
            connection.execute(
                """
                INSERT INTO jury_respect (season_id, juror_id, finalist_id, respect, last_updated_week)
                VALUES (?, ?, ?, 95, ?), (?, ?, ?, 10, ?);
                """,
                (
                    season.id,
                    juror_id,
                    preferred_finalist,
                    max(1, season.current_week),
                    season.id,
                    juror_id,
                    other_finalist,
                    max(1, season.current_week),
                ),
            )
            connection.execute(
                """
                INSERT INTO jury_bitterness (season_id, juror_id, finalist_id, bitterness, last_updated_week)
                VALUES (?, ?, ?, 5, ?), (?, ?, ?, 90, ?);
                """,
                (
                    season.id,
                    juror_id,
                    preferred_finalist,
                    max(1, season.current_week),
                    season.id,
                    juror_id,
                    other_finalist,
                    max(1, season.current_week),
                ),
            )

    finale_result = run_finale(season, db_path=db_path, rng=random.Random(4522))
    assert int(finale_result["winner_id"]) == preferred_finalist

    connection = get_connection(db_path=db_path)
    try:
        vote_rows = connection.execute(
            """
            SELECT juror_id, probability_distribution_json
            FROM jury_votes
            WHERE season_id = ?
            ORDER BY juror_id ASC;
            """,
            (season.id,),
        ).fetchall()
    finally:
        connection.close()

    assert len(vote_rows) == len(jurors)
    for row in vote_rows:
        distribution = json.loads(str(row["probability_distribution_json"]))
        probability_by_finalist = {int(item["houseguest_id"]): float(item["probability"]) for item in distribution}
        assert probability_by_finalist[preferred_finalist] > probability_by_finalist[other_finalist]
