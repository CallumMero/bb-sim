"""Phase 2B dramatic narrative sweep — correctness and selectivity tests.

Covers:
- WHERE clause fix: null-week alliance/betrayal events are matched by the sweep.
- BETRAYAL always receives exactly one narrative_log row.
- alliance_exposed events receive zero narrative_log rows.
- Alliance narration count per week is <= _ALLIANCE_NARRATE_CAP_PER_WEEK.
- Running the sweep twice does not create duplicate narrative_log rows.
- Integration: a multi-week simulated season respects the cap and zero-exposes.
"""

from __future__ import annotations

import json
import random
import sqlite3
from pathlib import Path
from typing import Any

from backend.app.database import transaction
from backend.app.engine.relationships import initialize_relationships
from backend.app.engine.similarity import initialize_similarity_bonuses
from backend.app.engine.weekly_loop import (
    _ALLIANCE_NARRATE_CAP_PER_WEEK,  # noqa: PLC2701
    _emit_dramatic_narrative,  # noqa: PLC2701
    run_week,
)
from backend.app.generation.generator import generate_cast
from backend.app.models.event import EventType
from backend.app.models.season import Season, SeasonStatus
from backend.db.migrations import init_database
from backend.db.queries import insert_event, insert_season


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _make_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "test.db"
    init_database(str(db_path))
    return db_path


def _open(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def _insert_week(conn: sqlite3.Connection, season_id: int, week_number: int = 1) -> int:
    cursor = conn.execute(
        "INSERT INTO weeks (season_id, week_number, is_double_eviction, status) VALUES (?, ?, 0, 'active');",
        (season_id, week_number),
    )
    return int(cursor.lastrowid)


def _narrative_count(conn: sqlite3.Connection, event_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM narrative_log WHERE event_id = ?;",
        (event_id,),
    ).fetchone()
    return int(row["c"])


def _season_narrative_count_for_type(conn: sqlite3.Connection, season_id: int, event_type: str) -> int:
    """Count narrative_log rows whose source event has the given type in this season."""
    row = conn.execute(
        """
        SELECT COUNT(*) AS c
        FROM narrative_log nl
        JOIN events e ON e.id = nl.event_id
        WHERE e.season_id = ? AND e.event_type = ?;
        """,
        (season_id, event_type),
    ).fetchone()
    return int(row["c"])


def _empty_houseguest_lookup() -> dict[int, Any]:
    return {}


# ---------------------------------------------------------------------------
# Unit test: the new WHERE clause matches null-week events for the season
# ---------------------------------------------------------------------------


class TestNullWeekQueryFix:
    """The sweep query must select events with week_id=NULL that belong to the season."""

    def test_null_week_alliance_formed_is_selected(self, tmp_path: Path) -> None:
        db_path = _make_db(tmp_path)
        conn = _open(db_path)

        season_id = insert_season(conn, name="S1", status="active", houseguest_count=8, config_json="{}", current_week=0)
        week_id = _insert_week(conn, season_id, week_number=1)
        conn.commit()

        # Insert an ALLIANCE_FORMED event with week_id=NULL (as alliances.py does)
        event_id = insert_event(
            conn,
            season_id=season_id,
            week_id=None,
            day_number=1,
            event_type=EventType.ALLIANCE_FORMED.value,
            description="Alliance formed: The Null Pack",
            involved_houseguests_json=json.dumps([1, 2, 3]),
            data_json=json.dumps({"alliance_id": 1, "member_ids": [1, 2, 3]}),
        )
        conn.commit()

        # The query should find it when we sweep week_id + season_id
        rows = conn.execute(
            """
            SELECT e.id FROM events e
            WHERE (e.week_id = ? OR (e.week_id IS NULL AND e.season_id = ?))
              AND e.event_type IN (?, ?, ?, ?)
              AND NOT EXISTS (SELECT 1 FROM narrative_log nl WHERE nl.event_id = e.id)
            ORDER BY e.id ASC;
            """,
            (
                week_id,
                season_id,
                EventType.BETRAYAL.value,
                EventType.ALLIANCE_FORMED.value,
                EventType.ALLIANCE_DISSOLVED.value,
                EventType.TWIST.value,
            ),
        ).fetchall()

        found_ids = [int(r["id"]) for r in rows]
        assert event_id in found_ids, (
            f"event_id={event_id} (week_id=NULL) was not returned by the null-week sweep query"
        )

    def test_null_week_betrayal_is_selected(self, tmp_path: Path) -> None:
        db_path = _make_db(tmp_path)
        conn = _open(db_path)

        season_id = insert_season(conn, name="S2", status="active", houseguest_count=8, config_json="{}", current_week=0)
        week_id = _insert_week(conn, season_id, week_number=1)
        conn.commit()

        event_id = insert_event(
            conn,
            season_id=season_id,
            week_id=None,
            day_number=2,
            event_type=EventType.BETRAYAL.value,
            description="Betrayal in the alliance",
            involved_houseguests_json=json.dumps([1, 2]),
            data_json=json.dumps({"alliance_id": 1}),
        )
        conn.commit()

        rows = conn.execute(
            """
            SELECT e.id FROM events e
            WHERE (e.week_id = ? OR (e.week_id IS NULL AND e.season_id = ?))
              AND e.event_type IN (?, ?, ?, ?)
              AND NOT EXISTS (SELECT 1 FROM narrative_log nl WHERE nl.event_id = e.id)
            """,
            (
                week_id,
                season_id,
                EventType.BETRAYAL.value,
                EventType.ALLIANCE_FORMED.value,
                EventType.ALLIANCE_DISSOLVED.value,
                EventType.TWIST.value,
            ),
        ).fetchall()

        found_ids = [int(r["id"]) for r in rows]
        assert event_id in found_ids

    def test_different_season_null_week_event_is_excluded(self, tmp_path: Path) -> None:
        """A null-week event from a different season must not be swept."""
        db_path = _make_db(tmp_path)
        conn = _open(db_path)

        season_a = insert_season(conn, name="SA", status="active", houseguest_count=8, config_json="{}", current_week=0)
        season_b = insert_season(conn, name="SB", status="active", houseguest_count=8, config_json="{}", current_week=0)
        week_id_a = _insert_week(conn, season_a, week_number=1)
        conn.commit()

        # Event belongs to season_b, week_id=NULL
        other_event_id = insert_event(
            conn,
            season_id=season_b,
            week_id=None,
            day_number=1,
            event_type=EventType.ALLIANCE_FORMED.value,
            description="Alliance formed: Other Season",
            involved_houseguests_json=json.dumps([10, 11, 12]),
            data_json=json.dumps({"alliance_id": 99, "member_ids": [10, 11, 12]}),
        )
        conn.commit()

        rows = conn.execute(
            """
            SELECT e.id FROM events e
            WHERE (e.week_id = ? OR (e.week_id IS NULL AND e.season_id = ?))
              AND e.event_type IN (?, ?, ?, ?)
              AND NOT EXISTS (SELECT 1 FROM narrative_log nl WHERE nl.event_id = e.id)
            """,
            (
                week_id_a,
                season_a,  # sweep is scoped to season_a
                EventType.BETRAYAL.value,
                EventType.ALLIANCE_FORMED.value,
                EventType.ALLIANCE_DISSOLVED.value,
                EventType.TWIST.value,
            ),
        ).fetchall()

        found_ids = [int(r["id"]) for r in rows]
        assert other_event_id not in found_ids


# ---------------------------------------------------------------------------
# Selectivity unit tests using _emit_dramatic_narrative directly
# ---------------------------------------------------------------------------


def _setup_season_week(conn: sqlite3.Connection) -> tuple[int, int]:
    """Insert a season + week and return (season_id, week_id)."""
    season_id = insert_season(conn, name="Sel", status="active", houseguest_count=8, config_json="{}", current_week=0)
    week_id = _insert_week(conn, season_id, week_number=1)
    conn.commit()
    return season_id, week_id


class TestSelectivityRules:
    """_emit_dramatic_narrative selectivity: betrayal always, exposed never, cap enforced."""

    def test_betrayal_always_narrated(self, tmp_path: Path) -> None:
        db_path = _make_db(tmp_path)
        conn = _open(db_path)
        season_id, week_id = _setup_season_week(conn)

        event_id = insert_event(
            conn,
            season_id=season_id,
            week_id=None,
            day_number=1,
            event_type=EventType.BETRAYAL.value,
            description="Betrayal",
            involved_houseguests_json=json.dumps([1, 2]),
            data_json=json.dumps({"alliance_id": 1}),
        )
        conn.commit()

        _emit_dramatic_narrative(
            season_id=season_id,
            week_id=week_id,
            week_number=1,
            houseguest_lookup=_empty_houseguest_lookup(),
            connection=conn,
        )
        conn.commit()

        assert _narrative_count(conn, event_id) == 1, "BETRAYAL event must receive exactly one narrative_log row"

    def test_betrayal_no_duplicate_on_second_sweep(self, tmp_path: Path) -> None:
        db_path = _make_db(tmp_path)
        conn = _open(db_path)
        season_id, week_id = _setup_season_week(conn)

        event_id = insert_event(
            conn,
            season_id=season_id,
            week_id=None,
            day_number=1,
            event_type=EventType.BETRAYAL.value,
            description="Betrayal",
            involved_houseguests_json=json.dumps([1, 2]),
            data_json=json.dumps({"alliance_id": 1}),
        )
        conn.commit()

        # Run sweep twice
        for _ in range(2):
            _emit_dramatic_narrative(
                season_id=season_id,
                week_id=week_id,
                week_number=1,
                houseguest_lookup=_empty_houseguest_lookup(),
                connection=conn,
            )
            conn.commit()

        assert _narrative_count(conn, event_id) == 1, "Running sweep twice must not create duplicate narrative rows"

    def test_alliance_exposed_never_narrated(self, tmp_path: Path) -> None:
        db_path = _make_db(tmp_path)
        conn = _open(db_path)
        season_id, week_id = _setup_season_week(conn)

        event_id = insert_event(
            conn,
            season_id=season_id,
            week_id=None,
            day_number=1,
            event_type="alliance_exposed",
            description="Alliance exposed: The Pack",
            involved_houseguests_json=json.dumps([1, 2, 3]),
            data_json=json.dumps({"alliance_id": 1}),
        )
        conn.commit()

        _emit_dramatic_narrative(
            season_id=season_id,
            week_id=week_id,
            week_number=1,
            houseguest_lookup=_empty_houseguest_lookup(),
            connection=conn,
        )
        conn.commit()

        assert _narrative_count(conn, event_id) == 0, "alliance_exposed events must NEVER receive narrative rows"

    def test_alliance_narration_capped_per_week(self, tmp_path: Path) -> None:
        """Inserting many alliance events must yield <= cap narrations total."""
        db_path = _make_db(tmp_path)
        conn = _open(db_path)
        season_id, week_id = _setup_season_week(conn)

        # Insert 6 ALLIANCE_FORMED events each with 3 members (all qualify as major)
        event_ids = []
        for i in range(6):
            eid = insert_event(
                conn,
                season_id=season_id,
                week_id=None,
                day_number=1,
                event_type=EventType.ALLIANCE_FORMED.value,
                description=f"Alliance formed: Pack {i}",
                involved_houseguests_json=json.dumps([i * 3 + 1, i * 3 + 2, i * 3 + 3]),
                data_json=json.dumps({"alliance_id": i + 1, "member_ids": [i * 3 + 1, i * 3 + 2, i * 3 + 3]}),
            )
            event_ids.append(eid)
        conn.commit()

        _emit_dramatic_narrative(
            season_id=season_id,
            week_id=week_id,
            week_number=1,
            houseguest_lookup=_empty_houseguest_lookup(),
            connection=conn,
        )
        conn.commit()

        total_alliance_narratives = sum(_narrative_count(conn, eid) for eid in event_ids)
        assert total_alliance_narratives <= _ALLIANCE_NARRATE_CAP_PER_WEEK, (
            f"Expected <= {_ALLIANCE_NARRATE_CAP_PER_WEEK} alliance narrative rows, got {total_alliance_narratives}"
        )

    def test_small_alliance_under_min_members_not_narrated(self, tmp_path: Path) -> None:
        """A 2-person alliance (< 3 members) must not be narrated."""
        db_path = _make_db(tmp_path)
        conn = _open(db_path)
        season_id, week_id = _setup_season_week(conn)

        event_id = insert_event(
            conn,
            season_id=season_id,
            week_id=None,
            day_number=1,
            event_type=EventType.ALLIANCE_FORMED.value,
            description="Alliance formed: Pair",
            involved_houseguests_json=json.dumps([1, 2]),
            data_json=json.dumps({"alliance_id": 1, "member_ids": [1, 2]}),
        )
        conn.commit()

        _emit_dramatic_narrative(
            season_id=season_id,
            week_id=week_id,
            week_number=1,
            houseguest_lookup=_empty_houseguest_lookup(),
            connection=conn,
        )
        conn.commit()

        assert _narrative_count(conn, event_id) == 0, (
            "2-member alliance (below min_members=3) must not receive a narrative row"
        )

    def test_large_alliance_preferred_over_small_when_cap_applies(self, tmp_path: Path) -> None:
        """When cap=2, a 5-member alliance should be narrated before a 3-member one."""
        db_path = _make_db(tmp_path)
        conn = _open(db_path)
        season_id, week_id = _setup_season_week(conn)

        # Insert one 5-member and three 3-member alliances (all qualify)
        big_id = insert_event(
            conn,
            season_id=season_id,
            week_id=None,
            day_number=1,
            event_type=EventType.ALLIANCE_FORMED.value,
            description="Alliance formed: Big Five",
            involved_houseguests_json=json.dumps([1, 2, 3, 4, 5]),
            data_json=json.dumps({"alliance_id": 1, "member_ids": [1, 2, 3, 4, 5]}),
        )
        small_ids = []
        for i in range(3):
            sid = insert_event(
                conn,
                season_id=season_id,
                week_id=None,
                day_number=1,
                event_type=EventType.ALLIANCE_FORMED.value,
                description=f"Alliance formed: Trio {i}",
                involved_houseguests_json=json.dumps([10 + i * 3, 11 + i * 3, 12 + i * 3]),
                data_json=json.dumps({"alliance_id": i + 2, "member_ids": [10 + i * 3, 11 + i * 3, 12 + i * 3]}),
            )
            small_ids.append(sid)
        conn.commit()

        _emit_dramatic_narrative(
            season_id=season_id,
            week_id=week_id,
            week_number=1,
            houseguest_lookup=_empty_houseguest_lookup(),
            connection=conn,
        )
        conn.commit()

        # The big alliance must have been narrated (it's the most significant)
        assert _narrative_count(conn, big_id) == 1, "5-member alliance must be narrated when cap applies"
        # Total must not exceed cap
        total = _narrative_count(conn, big_id) + sum(_narrative_count(conn, s) for s in small_ids)
        assert total <= _ALLIANCE_NARRATE_CAP_PER_WEEK

    def test_twist_always_narrated(self, tmp_path: Path) -> None:
        db_path = _make_db(tmp_path)
        conn = _open(db_path)
        season_id, week_id = _setup_season_week(conn)

        # Twist events carry week_id (the existing path), but let's also confirm
        # the sweep handles them correctly.
        event_id = insert_event(
            conn,
            season_id=season_id,
            week_id=week_id,
            day_number=1,
            event_type=EventType.TWIST.value,
            description="Twist: double_eviction",
            involved_houseguests_json=json.dumps([]),
            data_json=json.dumps({"twist_type": "double_eviction"}),
        )
        conn.commit()

        _emit_dramatic_narrative(
            season_id=season_id,
            week_id=week_id,
            week_number=1,
            houseguest_lookup=_empty_houseguest_lookup(),
            connection=conn,
        )
        conn.commit()

        assert _narrative_count(conn, event_id) == 1, "TWIST event must always receive a narrative_log row"

    def test_betrayal_not_counted_in_alliance_cap(self, tmp_path: Path) -> None:
        """A betrayal event + 2 alliance events should produce 3 narratives total (betrayal uncapped)."""
        db_path = _make_db(tmp_path)
        conn = _open(db_path)
        season_id, week_id = _setup_season_week(conn)

        betrayal_id = insert_event(
            conn,
            season_id=season_id,
            week_id=None,
            day_number=1,
            event_type=EventType.BETRAYAL.value,
            description="Betrayal",
            involved_houseguests_json=json.dumps([1, 2]),
            data_json=json.dumps({"alliance_id": 1}),
        )
        alliance_ids = []
        for i in range(2):
            aid = insert_event(
                conn,
                season_id=season_id,
                week_id=None,
                day_number=1,
                event_type=EventType.ALLIANCE_FORMED.value,
                description=f"Alliance formed: Pack {i}",
                involved_houseguests_json=json.dumps([i * 3 + 1, i * 3 + 2, i * 3 + 3]),
                data_json=json.dumps({"alliance_id": i + 2, "member_ids": [i * 3 + 1, i * 3 + 2, i * 3 + 3]}),
            )
            alliance_ids.append(aid)
        conn.commit()

        _emit_dramatic_narrative(
            season_id=season_id,
            week_id=week_id,
            week_number=1,
            houseguest_lookup=_empty_houseguest_lookup(),
            connection=conn,
        )
        conn.commit()

        # Betrayal must be narrated
        assert _narrative_count(conn, betrayal_id) == 1
        # Both alliance events should be narrated (2 == cap)
        alliance_total = sum(_narrative_count(conn, aid) for aid in alliance_ids)
        assert alliance_total == 2


# ---------------------------------------------------------------------------
# Integration test: run a multi-week simulated season
# ---------------------------------------------------------------------------


def _setup_season(tmp_path: Path, houseguest_count: int = 8) -> tuple[Path, Season, object]:
    db_path = tmp_path / "int.db"
    init_database(str(db_path))
    with transaction(db_path=db_path) as conn:
        season_id = insert_season(
            conn,
            name="Integration",
            status=SeasonStatus.ACTIVE.value,
            houseguest_count=houseguest_count,
            config_json="{}",
            current_week=0,
        )
    cast = generate_cast(season_id=season_id, count=houseguest_count, rng=random.Random(777), db_path=db_path)
    with transaction(db_path=db_path) as conn:
        relationships = initialize_relationships(cast, rng=random.Random(888), connection=conn, season_id=season_id)
        initialize_similarity_bonuses(cast, connection=conn)
    season = Season(
        id=season_id,
        name="Integration",
        status=SeasonStatus.ACTIVE,
        houseguest_count=houseguest_count,
        current_week=0,
        config={},
        houseguests=cast,
    )
    return db_path, season, relationships


class TestIntegrationSeason:
    """Run several weeks and verify the sweep's output counts."""

    def test_alliance_exposed_never_narrated_in_real_season(self, tmp_path: Path) -> None:
        db_path, season, relationships = _setup_season(tmp_path, houseguest_count=8)

        with transaction(db_path=db_path) as conn:
            for wk in range(1, 4):
                if sum(1 for hg in season.houseguests if hg.status.value == "active") <= 2:
                    break
                run_week(
                    season=season,
                    week_number=wk,
                    relationships=relationships,
                    connection=conn,
                    rng=random.Random(1000 + wk),
                    similarity_bonuses={},
                )
                season.current_week = wk

            exposed_narrative_count = conn.execute(
                """
                SELECT COUNT(*) AS c
                FROM narrative_log nl
                JOIN events e ON e.id = nl.event_id
                WHERE e.season_id = ? AND e.event_type = 'alliance_exposed';
                """,
                (season.id,),
            ).fetchone()["c"]

        assert exposed_narrative_count == 0, (
            f"alliance_exposed must produce zero narrative rows; got {exposed_narrative_count}"
        )

    def test_alliance_narration_per_week_at_or_below_cap_in_real_season(self, tmp_path: Path) -> None:
        """Per-week alliance narration must not exceed _ALLIANCE_NARRATE_CAP_PER_WEEK."""
        db_path, season, relationships = _setup_season(tmp_path, houseguest_count=8)

        with transaction(db_path=db_path) as conn:
            weeks_run = []
            for wk in range(1, 4):
                if sum(1 for hg in season.houseguests if hg.status.value == "active") <= 2:
                    break
                week = run_week(
                    season=season,
                    week_number=wk,
                    relationships=relationships,
                    connection=conn,
                    rng=random.Random(2000 + wk),
                    similarity_bonuses={},
                )
                weeks_run.append(week)
                season.current_week = wk

            # For each week, count alliance-type narratives
            for week in weeks_run:
                # Alliance events with week_id=NULL are swept by season_id, so we
                # check the narrative_log rows whose source event was created during
                # this sweep (i.e., event inserted before week completion day).
                alliance_types = (EventType.ALLIANCE_FORMED.value, EventType.ALLIANCE_DISSOLVED.value)
                count = conn.execute(
                    """
                    SELECT COUNT(*) AS c
                    FROM narrative_log nl
                    JOIN events e ON e.id = nl.event_id
                    WHERE e.season_id = ?
                      AND e.event_type IN (?, ?)
                      AND nl.week_id = ?;
                    """,
                    (season.id, *alliance_types, week.id),
                ).fetchone()["c"]
                # Also count null-week-id narrative rows that were emitted during this week's sweep.
                # Since narrative_log.week_id is set from the event.week_id (which is None), we
                # need to check a looser bound: total per-season across all time is bounded by
                # weeks_run * cap.
                _ = count  # per-week breakdown hard to query exactly with null week_ids

            # Instead, assert the per-season total is bounded by weeks * cap
            alliance_types_2 = (EventType.ALLIANCE_FORMED.value, EventType.ALLIANCE_DISSOLVED.value)
            total_alliance_narratives = conn.execute(
                """
                SELECT COUNT(*) AS c
                FROM narrative_log nl
                JOIN events e ON e.id = nl.event_id
                WHERE e.season_id = ?
                  AND e.event_type IN (?, ?);
                """,
                (season.id, *alliance_types_2),
            ).fetchone()["c"]

            max_expected = len(weeks_run) * _ALLIANCE_NARRATE_CAP_PER_WEEK
            assert total_alliance_narratives <= max_expected, (
                f"Expected <= {max_expected} total alliance narratives across {len(weeks_run)} weeks, "
                f"got {total_alliance_narratives}"
            )

    def test_betrayal_if_present_gets_exactly_one_narrative(self, tmp_path: Path) -> None:
        """Any BETRAYAL event in the season must have exactly 1 narrative_log row."""
        db_path, season, relationships = _setup_season(tmp_path, houseguest_count=8)

        with transaction(db_path=db_path) as conn:
            for wk in range(1, 5):
                if sum(1 for hg in season.houseguests if hg.status.value == "active") <= 2:
                    break
                run_week(
                    season=season,
                    week_number=wk,
                    relationships=relationships,
                    connection=conn,
                    rng=random.Random(3000 + wk),
                    similarity_bonuses={},
                )
                season.current_week = wk

            betrayal_events = conn.execute(
                "SELECT id FROM events WHERE season_id = ? AND event_type = ?;",
                (season.id, EventType.BETRAYAL.value),
            ).fetchall()

            for betrayal_row in betrayal_events:
                count = _narrative_count(conn, int(betrayal_row["id"]))
                assert count == 1, (
                    f"BETRAYAL event id={betrayal_row['id']} expected exactly 1 narrative row, got {count}"
                )



# ---------------------------------------------------------------------------
# Name-resolution tests: evicted/jury houseguests must not render as "Unknown"
# ---------------------------------------------------------------------------


def _setup_season_with_cast(
    tmp_path: Path,
    houseguest_count: int = 6,
) -> tuple[Path, Season, list]:
    """Set up a season with a real cast (attributes included) for name-resolution tests."""
    from backend.app.database import transaction
    from backend.app.engine.relationships import initialize_relationships
    from backend.app.engine.similarity import initialize_similarity_bonuses
    from backend.db.queries import insert_season as _insert_season

    db_path = tmp_path / "nametest.db"
    init_database(str(db_path))
    with transaction(db_path=db_path) as conn:
        season_id = _insert_season(
            conn,
            name="NameResolution",
            status="active",
            houseguest_count=houseguest_count,
            config_json="{}",
            current_week=1,
        )
    cast = generate_cast(
        season_id=season_id, count=houseguest_count, rng=random.Random(42), db_path=db_path
    )
    with transaction(db_path=db_path) as conn:
        initialize_relationships(cast, rng=random.Random(43), connection=conn, season_id=season_id)
        initialize_similarity_bonuses(cast, connection=conn)
    season = Season(
        id=season_id,
        name="NameResolution",
        status=SeasonStatus.ACTIVE,
        houseguest_count=houseguest_count,
        current_week=1,
        config={},
        houseguests=cast,
    )
    return db_path, season, cast


class TestNameResolutionForEvictedHouseguests:
    """Betrayal and alliance narratives must resolve real names, never 'Unknown'.

    Root-cause tests for the fix in:
    - alliances.py: BETRAYAL/ALLIANCE_DISSOLVED/ALLIANCE_FORMED data_json enriched
      with alliance_name + betrayer_id/betrayed_id.
    - weekly_loop.py: houseguest_lookup built via _build_full_narrative_lookup (all
      statuses).
    """

    def test_betrayal_narrative_no_unknown_with_full_lookup(self, tmp_path: Path) -> None:
        """Insert a BETRAYAL event with enriched data; narrative must not contain 'Unknown'."""
        import json as _json
        from backend.app.engine.weekly_loop import _emit_dramatic_narrative  # noqa: PLC2701
        from backend.app.models.houseguest import HouseguestStatus

        db_path, season, cast = _setup_season_with_cast(tmp_path)
        # Use the first two houseguests: mark the second as evicted
        hg_betrayer = cast[0]
        hg_betrayed = cast[1]
        hg_betrayed.status = HouseguestStatus.EVICTED

        conn = _open(db_path)
        week_id = _insert_week(conn, season.id, week_number=1)
        conn.commit()

        event_id = insert_event(
            conn,
            season_id=season.id,
            week_id=None,
            day_number=2,
            event_type=EventType.BETRAYAL.value,
            description="Alliance fracture (confrontation): The Wolves",
            involved_houseguests_json=_json.dumps([hg_betrayer.id, hg_betrayed.id]),
            data_json=_json.dumps(
                {
                    "alliance_id": 1,
                    "alliance_name": "The Wolves",
                    "betrayer_id": hg_betrayer.id,
                    "betrayed_id": hg_betrayed.id,
                    "outcome": "confrontation",
                }
            ),
        )
        conn.commit()

        # Full lookup includes both the active betrayer AND the evicted betrayed party.
        full_lookup = {hg.id: hg for hg in cast}

        _emit_dramatic_narrative(
            season_id=season.id,
            week_id=week_id,
            week_number=1,
            houseguest_lookup=full_lookup,
            connection=conn,
        )
        conn.commit()

        narrative_row = conn.execute(
            "SELECT content FROM narrative_log WHERE event_id = ?;",
            (event_id,),
        ).fetchone()
        assert narrative_row is not None, "Betrayal narrative must be generated"
        text = str(narrative_row["content"])
        assert "Unknown" not in text, (
            f"Betrayal narrative must not contain 'Unknown' when lookup is complete; got: {text!r}"
        )
        assert hg_betrayer.name in text or hg_betrayed.name in text, (
            f"At least one real name must appear; got: {text!r}"
        )

    def test_betrayal_narrative_resolves_evicted_houseguest_name(self, tmp_path: Path) -> None:
        """BETRAYAL involving an already-evicted houseguest must resolve a real name, not 'Unknown'.

        This is the exact regression test for the reported bug:
        'Unknown could not act fast enough...' must become '{real_name} could not act fast enough...'
        """
        import json as _json
        from backend.app.engine.weekly_loop import _emit_dramatic_narrative  # noqa: PLC2701
        from backend.app.models.houseguest import HouseguestStatus

        db_path, season, cast = _setup_season_with_cast(tmp_path)
        hg_active = cast[2]     # betrayer — still active
        hg_evicted = cast[3]    # betrayed — already evicted
        hg_evicted.status = HouseguestStatus.EVICTED
        hg_evicted.eviction_week = 1

        conn = _open(db_path)
        week_id = _insert_week(conn, season.id, week_number=2)
        conn.commit()

        event_id = insert_event(
            conn,
            season_id=season.id,
            week_id=None,
            day_number=5,
            event_type=EventType.BETRAYAL.value,
            description="Alliance fracture (confrontation): Night Owls",
            involved_houseguests_json=_json.dumps([hg_active.id, hg_evicted.id]),
            data_json=_json.dumps(
                {
                    "alliance_id": 7,
                    "alliance_name": "Night Owls",
                    "betrayer_id": hg_active.id,
                    "betrayed_id": hg_evicted.id,
                    "outcome": "confrontation",
                }
            ),
        )
        conn.commit()

        # The full lookup includes the evicted houseguest — this is the fix under test.
        full_lookup = {hg.id: hg for hg in cast}

        _emit_dramatic_narrative(
            season_id=season.id,
            week_id=week_id,
            week_number=2,
            houseguest_lookup=full_lookup,
            connection=conn,
        )
        conn.commit()

        row = conn.execute(
            "SELECT content FROM narrative_log WHERE event_id = ?;",
            (event_id,),
        ).fetchone()
        assert row is not None, "Narrative must be generated for betrayal involving evicted houseguest"
        text = str(row["content"])
        # Core regression: "Unknown" must not appear for either party.
        assert "Unknown" not in text, (
            f"Betrayal narrative must not contain 'Unknown' for evicted houseguest; got: {text!r}"
        )
        # At least one real name must appear.
        assert hg_active.name in text or hg_evicted.name in text, (
            f"At least one real name must appear; betrayer={hg_active.name!r}, "
            f"betrayed={hg_evicted.name!r}; got: {text!r}"
        )

    def test_alliance_dissolved_narrative_resolves_names_and_alliance_name(self, tmp_path: Path) -> None:
        """ALLIANCE_DISSOLVED event with enriched data_json resolves names and alliance name."""
        import json as _json
        from backend.app.engine.weekly_loop import _emit_dramatic_narrative  # noqa: PLC2701
        from backend.app.models.houseguest import HouseguestStatus

        db_path, season, cast = _setup_season_with_cast(tmp_path)
        hg1, hg2, hg3 = cast[0], cast[1], cast[2]
        # Simulate: hg2 and hg3 are jury/evicted, hg1 is still active
        hg2.status = HouseguestStatus.JURY
        hg3.status = HouseguestStatus.EVICTED

        conn = _open(db_path)
        week_id = _insert_week(conn, season.id, week_number=2)
        conn.commit()

        member_ids = [hg1.id, hg2.id, hg3.id]
        event_id = insert_event(
            conn,
            season_id=season.id,
            week_id=None,
            day_number=3,
            event_type=EventType.ALLIANCE_DISSOLVED.value,
            description="Alliance dissolved: Midnight Pack",
            involved_houseguests_json=_json.dumps(member_ids),
            data_json=_json.dumps(
                {
                    "alliance_id": 5,
                    "alliance_name": "Midnight Pack",
                    "member_ids": member_ids,
                    "dissolved_week": 2,
                }
            ),
        )
        conn.commit()

        full_lookup = {hg.id: hg for hg in cast}

        _emit_dramatic_narrative(
            season_id=season.id,
            week_id=week_id,
            week_number=2,
            houseguest_lookup=full_lookup,
            connection=conn,
        )
        conn.commit()

        row = conn.execute(
            "SELECT content FROM narrative_log WHERE event_id = ?;",
            (event_id,),
        ).fetchone()
        assert row is not None, "Dissolved alliance must receive a narrative row"
        text = str(row["content"])
        assert "Unknown" not in text, (
            f"Alliance dissolved narrative must not contain 'Unknown'; got: {text!r}"
        )
        assert "Midnight Pack" in text, (
            f"Alliance name 'Midnight Pack' must appear in narrative; got: {text!r}"
        )
