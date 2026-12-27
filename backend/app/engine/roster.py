"""Persistent global roster utilities for cross-season houseguest history."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from typing import Any, Mapping

from backend.app.database import get_connection, transaction
from backend.app.engine.aging import (
    calculate_age_decline,
    get_current_age,
    get_effective_attributes,
)
from backend.app.engine.personality_drift import sync_houseguest_attributes_to_global_baseline
from backend.app.models.attributes import ATTRIBUTE_CATEGORIES, AttributeCategory, AttributeName
from backend.app.models.houseguest import Houseguest


def _resolve_current_season_number(
    connection: sqlite3.Connection,
    current_season_number: int | None = None,
) -> int:
    """Resolve current universe season number for age-aware roster queries."""
    if current_season_number is not None:
        return max(1, int(current_season_number))

    active_row = connection.execute(
        """
        SELECT MAX(id) AS max_active_id
        FROM seasons
        WHERE status IN ('setup', 'active');
        """
    ).fetchone()
    if active_row and active_row["max_active_id"] is not None:
        return int(active_row["max_active_id"])

    complete_row = connection.execute(
        """
        SELECT MAX(id) AS max_complete_id
        FROM seasons
        WHERE status = 'complete';
        """
    ).fetchone()
    if complete_row and complete_row["max_complete_id"] is not None:
        return int(complete_row["max_complete_id"]) + 1
    return 1


def _safe_json_loads(payload: str | None, default: Any) -> Any:
    """Decode JSON text with a safe default fallback."""
    if not payload:
        return default
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return default


def _normalize_houseguest_payload(houseguest: Houseguest | Mapping[str, Any]) -> dict[str, Any]:
    """Normalize either model or row mapping into one dictionary."""
    if isinstance(houseguest, Houseguest):
        return {
            "id": houseguest.id,
            "name": houseguest.name,
            "age": houseguest.age,
            "hometown": houseguest.hometown,
            "occupation": houseguest.occupation,
            "archetype": houseguest.archetype,
            "global_houseguest_id": None,
        }
    global_houseguest_id = None
    if "global_houseguest_id" in houseguest and houseguest["global_houseguest_id"] is not None:
        global_houseguest_id = int(houseguest["global_houseguest_id"])
    return {
        "id": int(houseguest["id"]),
        "name": str(houseguest["name"]),
        "age": int(houseguest["age"]),
        "hometown": str(houseguest["hometown"]),
        "occupation": str(houseguest["occupation"]),
        "archetype": str(houseguest["archetype"]),
        "global_houseguest_id": global_houseguest_id,
    }


def _ensure_global_attributes(
    connection: sqlite3.Connection,
    *,
    global_houseguest_id: int,
    season_houseguest_id: int,
) -> None:
    """Ensure global attribute rows exist for a global houseguest identity."""
    existing_count = connection.execute(
        """
        SELECT COUNT(*) AS c
        FROM global_attributes
        WHERE global_houseguest_id = ?;
        """,
        (global_houseguest_id,),
    ).fetchone()["c"]
    if int(existing_count) > 0:
        return

    attribute_rows = connection.execute(
        """
        SELECT stat_name, base_value
        FROM attributes
        WHERE houseguest_id = ?
        ORDER BY stat_name ASC;
        """,
        (season_houseguest_id,),
    ).fetchall()
    for attribute_row in attribute_rows:
        stat_name = str(attribute_row["stat_name"])
        base_value = int(attribute_row["base_value"])
        connection.execute(
            """
            INSERT INTO global_attributes (global_houseguest_id, stat_name, prime_value, current_base)
            VALUES (?, ?, ?, ?);
            """,
            (global_houseguest_id, stat_name, base_value, base_value),
        )


def _register_houseguest_with_connection(
    connection: sqlite3.Connection,
    houseguest: Houseguest | Mapping[str, Any],
    *,
    season_id: int,
) -> int:
    """Register one season houseguest into the persistent global roster."""
    payload = _normalize_houseguest_payload(houseguest)
    season_houseguest_id = int(payload["id"])
    linked_global_id = payload["global_houseguest_id"]
    if linked_global_id is None:
        # A drafted veteran is already linked in SQLite. The season model
        # carries only its local ID, so recover that link before registering.
        saved = connection.execute(
            "SELECT global_houseguest_id FROM houseguests WHERE id = ? AND season_id = ?",
            (season_houseguest_id, season_id),
        ).fetchone()
        if saved is not None:
            linked_global_id = saved["global_houseguest_id"]

    if linked_global_id is not None:
        existing_global_row = connection.execute(
            """
            SELECT id
            FROM global_houseguests
            WHERE id = ?;
            """,
            (linked_global_id,),
        ).fetchone()
        if existing_global_row is not None:
            global_houseguest_id = int(existing_global_row["id"])
            connection.execute(
                """
                UPDATE global_houseguests
                SET name = ?,
                    archetype = ?,
                    hometown = ?,
                    occupation = ?,
                    status = 'active_in_season'
                WHERE id = ?;
                """,
                (
                    payload["name"],
                    payload["archetype"],
                    payload["hometown"],
                    payload["occupation"],
                    global_houseguest_id,
                ),
            )
            _ensure_global_attributes(
                connection,
                global_houseguest_id=global_houseguest_id,
                season_houseguest_id=season_houseguest_id,
            )
            connection.execute(
                """
                UPDATE houseguests
                SET global_houseguest_id = ?
                WHERE id = ?;
                """,
                (global_houseguest_id, season_houseguest_id),
            )
            return global_houseguest_id

    cursor = connection.execute(
        """
        INSERT INTO global_houseguests (
            name,
            original_season_id,
            birth_age,
            archetype,
            hometown,
            occupation,
            status,
            interests_json
        )
        VALUES (?, ?, ?, ?, ?, ?, 'active_in_season', '[]');
        """,
        (
            payload["name"],
            int(season_id),
            int(payload["age"]),
            payload["archetype"],
            payload["hometown"],
            payload["occupation"],
        ),
    )
    global_houseguest_id = int(cursor.lastrowid)
    _ensure_global_attributes(
        connection,
        global_houseguest_id=global_houseguest_id,
        season_houseguest_id=season_houseguest_id,
    )
    connection.execute(
        """
        UPDATE houseguests
        SET global_houseguest_id = ?
        WHERE id = ?;
        """,
        (global_houseguest_id, season_houseguest_id),
    )
    return global_houseguest_id


def register_houseguest(
    houseguest: Houseguest | Mapping[str, Any],
    season_id: int,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
) -> int:
    """Create or update a global houseguest identity and link season instance to it."""
    if connection is not None:
        return _register_houseguest_with_connection(connection, houseguest, season_id=season_id)
    with transaction(db_path=db_path) as managed_connection:
        return _register_houseguest_with_connection(managed_connection, houseguest, season_id=season_id)


def _parse_filter_int(filters: Mapping[str, Any], *keys: str) -> int | None:
    """Parse the first present integer-like filter key from a filter mapping."""
    for key in keys:
        if key in filters and filters[key] is not None:
            return int(filters[key])
    return None


def _parse_filter_set(filters: Mapping[str, Any], *keys: str) -> set[str] | None:
    """Parse the first present status/archetype style filter into a lowercase set."""
    for key in keys:
        if key not in filters or filters[key] is None:
            continue
        value = filters[key]
        if isinstance(value, (list, tuple, set)):
            return {str(item).strip().lower() for item in value if str(item).strip()}
        text = str(value).strip()
        if not text:
            return None
        return {chunk.strip().lower() for chunk in text.split(",") if chunk.strip()}
    return None


def _get_available_pool_with_connection(
    connection: sqlite3.Connection,
    filters: Mapping[str, Any] | None = None,
    *,
    current_season_number: int | None = None,
) -> list[dict[str, Any]]:
    """Return living and non-active global houseguests with optional filters."""
    applied_filters = dict(filters or {})
    status_filters = _parse_filter_set(applied_filters, "status", "statuses")
    archetype_filters = _parse_filter_set(applied_filters, "archetype", "archetypes")
    age_min = _parse_filter_int(applied_filters, "age_min", "min_age")
    age_max = _parse_filter_int(applied_filters, "age_max", "max_age")
    min_seasons_played = _parse_filter_int(applied_filters, "min_seasons_played", "season_count_min")
    max_seasons_played = _parse_filter_int(applied_filters, "max_seasons_played", "season_count_max")
    best_finish_max = _parse_filter_int(applied_filters, "best_finish_max", "best_finish")
    best_finish_min = _parse_filter_int(applied_filters, "best_finish_min")

    resolved_season_number = _resolve_current_season_number(connection, current_season_number)
    rows = connection.execute(
        """
        SELECT *
        FROM global_houseguests
        WHERE status <> 'deceased'
          AND status <> 'active_in_season'
        ORDER BY id ASC;
        """
    ).fetchall()

    pool: list[dict[str, Any]] = []
    for row in rows:
        current_age = get_current_age(row, resolved_season_number)
        row_payload = dict(row)
        row_payload["current_age"] = current_age

        if status_filters and str(row_payload["status"]).lower() not in status_filters:
            continue
        if archetype_filters and str(row_payload["archetype"]).lower() not in archetype_filters:
            continue
        if age_min is not None and current_age < age_min:
            continue
        if age_max is not None and current_age > age_max:
            continue

        seasons_played = int(row_payload.get("seasons_played", 0))
        if min_seasons_played is not None and seasons_played < min_seasons_played:
            continue
        if max_seasons_played is not None and seasons_played > max_seasons_played:
            continue

        best_finish = row_payload.get("best_finish")
        if best_finish_max is not None and (best_finish is None or int(best_finish) > best_finish_max):
            continue
        if best_finish_min is not None and (best_finish is None or int(best_finish) < best_finish_min):
            continue

        pool.append(row_payload)

    return pool


def get_available_pool(
    filters: Mapping[str, Any] | None = None,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
    current_season_number: int | None = None,
) -> list[dict[str, Any]]:
    """Query all living non-active houseguests with optional roster filters."""
    if connection is not None:
        return _get_available_pool_with_connection(
            connection,
            filters,
            current_season_number=current_season_number,
        )
    managed_connection = get_connection(db_path=db_path)
    try:
        return _get_available_pool_with_connection(
            managed_connection,
            filters,
            current_season_number=current_season_number,
        )
    finally:
        managed_connection.close()


def _extract_key_moments_by_houseguest(
    connection: sqlite3.Connection,
    season_id: int,
) -> dict[int, list[dict[str, Any]]]:
    """Build per-houseguest key-moment snapshots from season events."""
    event_rows = connection.execute(
        """
        SELECT id, week_id, day_number, event_type, description, involved_houseguests_json, data_json
        FROM events
        WHERE season_id = ?
        ORDER BY week_id ASC, day_number ASC, id ASC;
        """,
        (season_id,),
    ).fetchall()
    key_moments_by_houseguest: dict[int, list[dict[str, Any]]] = {}
    for event_row in event_rows:
        involved_ids = _safe_json_loads(str(event_row["involved_houseguests_json"]), [])
        if not isinstance(involved_ids, list):
            continue
        event_payload = {
            "event_id": int(event_row["id"]),
            "week_id": int(event_row["week_id"]) if event_row["week_id"] is not None else None,
            "day_number": int(event_row["day_number"]),
            "event_type": str(event_row["event_type"]),
            "description": str(event_row["description"]),
            "data": _safe_json_loads(str(event_row["data_json"]), {}),
        }
        for involved_id in involved_ids:
            houseguest_id = int(involved_id)
            key_moments_by_houseguest.setdefault(houseguest_id, []).append(event_payload)
    return key_moments_by_houseguest


def _extract_final_relationships_by_houseguest(
    connection: sqlite3.Connection,
    season_id: int,
) -> dict[int, list[dict[str, Any]]]:
    """Build per-houseguest final relationship snapshots for season archive rows."""
    houseguest_to_global = {
        int(row["id"]): (
            int(row["global_houseguest_id"]) if row["global_houseguest_id"] is not None else None
        )
        for row in connection.execute(
            """
            SELECT id, global_houseguest_id
            FROM houseguests
            WHERE season_id = ?;
            """,
            (season_id,),
        ).fetchall()
    }
    relationship_rows = connection.execute(
        """
        SELECT houseguest_a_id, houseguest_b_id, personal_affinity, strategic_assessment, trust
        FROM relationships
        WHERE season_id = ?
        ORDER BY houseguest_a_id ASC, houseguest_b_id ASC;
        """,
        (season_id,),
    ).fetchall()
    by_houseguest: dict[int, list[dict[str, Any]]] = {}
    for relationship_row in relationship_rows:
        source_id = int(relationship_row["houseguest_a_id"])
        target_id = int(relationship_row["houseguest_b_id"])
        by_houseguest.setdefault(source_id, []).append(
            {
                "target_houseguest_id": target_id,
                "target_global_houseguest_id": houseguest_to_global.get(target_id),
                "personal_affinity": float(relationship_row["personal_affinity"]),
                "strategic_assessment": float(relationship_row["strategic_assessment"]),
                "trust": float(relationship_row["trust"]),
            }
        )
    return by_houseguest


def _update_post_season_with_connection(connection: sqlite3.Connection, season_id: int) -> int:
    """Persist post-season cumulative global records and season appearance snapshots."""
    season_row = connection.execute(
        """
        SELECT id
        FROM seasons
        WHERE id = ?;
        """,
        (season_id,),
    ).fetchone()
    if season_row is None:
        raise ValueError(f"Season {season_id} not found.")

    participant_rows = connection.execute(
        """
        SELECT *
        FROM houseguests
        WHERE season_id = ?
        ORDER BY id ASC;
        """,
        (season_id,),
    ).fetchall()
    if not participant_rows:
        return 0

    key_moments_by_houseguest = _extract_key_moments_by_houseguest(connection, season_id)
    final_relationships_by_houseguest = _extract_final_relationships_by_houseguest(connection, season_id)
    comp_wins_rows = connection.execute(
        """
        SELECT c.winner_id, COUNT(*) AS wins
        FROM competitions c
        INNER JOIN weeks w ON w.id = c.week_id
        WHERE w.season_id = ? AND c.winner_id IS NOT NULL
        GROUP BY c.winner_id;
        """,
        (season_id,),
    ).fetchall()
    comp_wins_by_houseguest_id = {int(row["winner_id"]): int(row["wins"]) for row in comp_wins_rows}

    typed_win_rows = connection.execute(
        """
        SELECT c.winner_id, c.comp_type, COUNT(*) AS wins
        FROM competitions c
        INNER JOIN weeks w ON w.id = c.week_id
        WHERE w.season_id = ? AND c.winner_id IS NOT NULL AND c.comp_type IN ('hoh', 'veto')
        GROUP BY c.winner_id, c.comp_type;
        """,
        (season_id,),
    ).fetchall()
    hoh_wins_by_houseguest_id: dict[int, int] = {}
    veto_wins_by_houseguest_id: dict[int, int] = {}
    for typed_row in typed_win_rows:
        target = hoh_wins_by_houseguest_id if str(typed_row["comp_type"]) == "hoh" else veto_wins_by_houseguest_id
        target[int(typed_row["winner_id"])] = int(typed_row["wins"])

    season_week_row = connection.execute(
        "SELECT COALESCE(MAX(week_number), 0) AS total_weeks FROM weeks WHERE season_id = ?;",
        (season_id,),
    ).fetchone()
    total_season_weeks = int(season_week_row["total_weeks"]) if season_week_row is not None else 0

    for participant in participant_rows:
        participant_payload = dict(participant)
        global_houseguest_id = (
            int(participant_payload["global_houseguest_id"])
            if participant_payload.get("global_houseguest_id") is not None
            else register_houseguest(participant_payload, season_id, connection=connection)
        )

        season_houseguest_id = int(participant_payload["id"])
        comp_wins = int(comp_wins_by_houseguest_id.get(season_houseguest_id, 0))
        hoh_wins = int(hoh_wins_by_houseguest_id.get(season_houseguest_id, 0))
        veto_wins = int(veto_wins_by_houseguest_id.get(season_houseguest_id, 0))
        # Days-inside convention: 7 days per week present. Evictees count
        # weeks 1..eviction_week; finalists are credited the full season.
        eviction_week = participant_payload.get("eviction_week")
        weeks_present = int(eviction_week) if eviction_week is not None else total_season_weeks
        days_inside = max(0, weeks_present) * 7
        finish_position = (
            int(participant_payload["finish_position"])
            if participant_payload["finish_position"] is not None
            else None
        )
        was_jury = 1 if str(participant_payload["status"]) == "jury" else 0
        was_winner = 1 if finish_position == 1 else 0
        key_moments_json = json.dumps(key_moments_by_houseguest.get(season_houseguest_id, []))
        final_relationships_json = json.dumps(
            {
                "season_id": int(season_id),
                "relationships": final_relationships_by_houseguest.get(season_houseguest_id, []),
            }
        )

        existing_appearance = connection.execute(
            """
            SELECT id
            FROM season_appearances
            WHERE global_houseguest_id = ? AND season_id = ?;
            """,
            (global_houseguest_id, season_id),
        ).fetchone()
        if existing_appearance is None:
            connection.execute(
                """
                INSERT INTO season_appearances (
                    global_houseguest_id,
                    season_id,
                    age_at_entry,
                    finish_position,
                    comp_wins,
                    hoh_wins,
                    veto_wins,
                    days_inside,
                    was_jury,
                    was_winner,
                    key_moments_json,
                    final_relationships_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    global_houseguest_id,
                    int(season_id),
                    int(participant_payload["age"]),
                    finish_position,
                    comp_wins,
                    hoh_wins,
                    veto_wins,
                    days_inside,
                    was_jury,
                    was_winner,
                    key_moments_json,
                    final_relationships_json,
                ),
            )
        else:
            connection.execute(
                """
                UPDATE season_appearances
                SET age_at_entry = ?,
                    finish_position = ?,
                    comp_wins = ?,
                    hoh_wins = ?,
                    veto_wins = ?,
                    days_inside = ?,
                    was_jury = ?,
                    was_winner = ?,
                    key_moments_json = ?,
                    final_relationships_json = ?
                WHERE global_houseguest_id = ? AND season_id = ?;
                """,
                (
                    int(participant_payload["age"]),
                    finish_position,
                    comp_wins,
                    hoh_wins,
                    veto_wins,
                    days_inside,
                    was_jury,
                    was_winner,
                    key_moments_json,
                    final_relationships_json,
                    global_houseguest_id,
                    int(season_id),
                ),
            )

        connection.execute(
            """
            UPDATE global_houseguests
            SET seasons_played = (
                    SELECT COUNT(*)
                    FROM season_appearances
                    WHERE global_houseguest_id = ?
                ),
                best_finish = (
                    SELECT MIN(finish_position)
                    FROM season_appearances
                    WHERE global_houseguest_id = ?
                      AND finish_position IS NOT NULL
                ),
                total_comp_wins = (
                    SELECT COALESCE(SUM(comp_wins), 0)
                    FROM season_appearances
                    WHERE global_houseguest_id = ?
                ),
                total_hoh_wins = (
                    SELECT COALESCE(SUM(hoh_wins), 0)
                    FROM season_appearances
                    WHERE global_houseguest_id = ?
                ),
                total_veto_wins = (
                    SELECT COALESCE(SUM(veto_wins), 0)
                    FROM season_appearances
                    WHERE global_houseguest_id = ?
                ),
                best_season_hoh_wins = (
                    SELECT COALESCE(MAX(hoh_wins), 0)
                    FROM season_appearances
                    WHERE global_houseguest_id = ?
                ),
                best_season_veto_wins = (
                    SELECT COALESCE(MAX(veto_wins), 0)
                    FROM season_appearances
                    WHERE global_houseguest_id = ?
                ),
                total_days_inside = (
                    SELECT COALESCE(SUM(days_inside), 0)
                    FROM season_appearances
                    WHERE global_houseguest_id = ?
                ),
                total_wins = (
                    SELECT COUNT(*)
                    FROM season_appearances
                    WHERE global_houseguest_id = ? AND was_winner = 1
                ),
                status = CASE WHEN status = 'deceased' THEN status ELSE 'available' END
            WHERE id = ?;
            """,
            (
                global_houseguest_id,
                global_houseguest_id,
                global_houseguest_id,
                global_houseguest_id,
                global_houseguest_id,
                global_houseguest_id,
                global_houseguest_id,
                global_houseguest_id,
                global_houseguest_id,
                global_houseguest_id,
            ),
        )
        sync_houseguest_attributes_to_global_baseline(
            connection,
            global_houseguest_id=global_houseguest_id,
            season_houseguest_id=season_houseguest_id,
        )

    return len(participant_rows)


def update_post_season(
    season_id: int,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
) -> int:
    """Update global roster + appearance snapshots after a season completes."""
    if connection is not None:
        return _update_post_season_with_connection(connection, season_id)
    with transaction(db_path=db_path) as managed_connection:
        return _update_post_season_with_connection(managed_connection, season_id)


def _history_attribute_evolution(
    global_row: Mapping[str, Any],
    attribute_rows: list[sqlite3.Row],
    appearances: list[sqlite3.Row],
) -> list[dict[str, Any]]:
    """Build per-appearance age-adjusted attribute snapshots."""
    evolution: list[dict[str, Any]] = []
    birth_age = int(global_row["birth_age"])
    original_season_id = int(global_row["original_season_id"])
    prime_lookup = {AttributeName(str(row["stat_name"])): int(row["prime_value"]) for row in attribute_rows}

    for appearance in appearances:
        age_at_entry = int(appearance["age_at_entry"])
        simulated_season_number = original_season_id + max(0, age_at_entry - birth_age)
        decline_map = calculate_age_decline(global_row, current_season_number=simulated_season_number)
        snapshot: dict[str, int] = {}
        for stat_name, prime_value in prime_lookup.items():
            if ATTRIBUTE_CATEGORIES[stat_name] == AttributeCategory.PHYSICAL:
                snapshot[stat_name.value] = max(1, min(100, prime_value - int(decline_map[stat_name])))
            else:
                snapshot[stat_name.value] = prime_value
        evolution.append(
            {
                "season_id": int(appearance["season_id"]),
                "age_at_entry": age_at_entry,
                "attributes": snapshot,
            }
        )
    return evolution


def _get_houseguest_history_with_connection(
    connection: sqlite3.Connection,
    global_id: int,
    *,
    current_season_number: int | None = None,
) -> dict[str, Any]:
    """Return full cross-season profile/history for one global houseguest."""
    global_row = connection.execute(
        """
        SELECT *
        FROM global_houseguests
        WHERE id = ?;
        """,
        (global_id,),
    ).fetchone()
    if global_row is None:
        raise ValueError(f"Global houseguest {global_id} not found.")

    appearance_rows = connection.execute(
        """
        SELECT *
        FROM season_appearances
        WHERE global_houseguest_id = ?
        ORDER BY season_id ASC;
        """,
        (global_id,),
    ).fetchall()
    attribute_rows = connection.execute(
        """
        SELECT stat_name, prime_value, current_base
        FROM global_attributes
        WHERE global_houseguest_id = ?
        ORDER BY stat_name ASC;
        """,
        (global_id,),
    ).fetchall()

    resolved_season_number = _resolve_current_season_number(connection, current_season_number)
    current_age = get_current_age(global_row, resolved_season_number)
    key_moment_history: list[dict[str, Any]] = []
    relationship_history: list[dict[str, Any]] = []
    appearances: list[dict[str, Any]] = []
    for appearance_row in appearance_rows:
        key_moments = _safe_json_loads(str(appearance_row["key_moments_json"]), [])
        final_relationships = _safe_json_loads(str(appearance_row["final_relationships_json"]), {})
        appearance_payload = dict(appearance_row)
        appearance_payload["key_moments"] = key_moments
        appearance_payload["final_relationships"] = final_relationships
        appearances.append(appearance_payload)
        key_moment_history.append({"season_id": int(appearance_row["season_id"]), "moments": key_moments})
        relationship_history.append(
            {
                "season_id": int(appearance_row["season_id"]),
                "relationships": final_relationships,
            }
        )

    return {
        "global_houseguest": dict(global_row),
        "current_age": current_age,
        "attributes": [dict(row) for row in attribute_rows],
        "effective_attributes": get_effective_attributes(
            int(global_id),
            connection=connection,
            current_season_number=resolved_season_number,
        ),
        "season_appearances": appearances,
        "attribute_evolution": _history_attribute_evolution(global_row, attribute_rows, appearance_rows),
        "relationship_history": relationship_history,
        "key_moments": key_moment_history,
    }


def get_houseguest_history(
    global_id: int,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
    current_season_number: int | None = None,
) -> dict[str, Any]:
    """Return full persistent profile/history for one global houseguest."""
    if connection is not None:
        return _get_houseguest_history_with_connection(
            connection,
            global_id,
            current_season_number=current_season_number,
        )
    managed_connection = get_connection(db_path=db_path)
    try:
        return _get_houseguest_history_with_connection(
            managed_connection,
            global_id,
            current_season_number=current_season_number,
        )
    finally:
        managed_connection.close()


def _get_deceased_with_connection(
    connection: sqlite3.Connection,
    *,
    current_season_number: int | None = None,
) -> list[dict[str, Any]]:
    """Return deceased global houseguests for memorial/archive views."""
    resolved_season_number = _resolve_current_season_number(connection, current_season_number)
    rows = connection.execute(
        """
        SELECT *
        FROM global_houseguests
        WHERE status = 'deceased'
        ORDER BY deceased_at_season ASC, id ASC;
        """
    ).fetchall()
    payload: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["current_age"] = (
            int(row["deceased_at_age"])
            if row["deceased_at_age"] is not None
            else get_current_age(row, resolved_season_number)
        )
        payload.append(item)
    return payload


def get_deceased(
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
    current_season_number: int | None = None,
) -> list[dict[str, Any]]:
    """Return all deceased houseguests from the persistent global roster."""
    if connection is not None:
        return _get_deceased_with_connection(
            connection,
            current_season_number=current_season_number,
        )
    managed_connection = get_connection(db_path=db_path)
    try:
        return _get_deceased_with_connection(
            managed_connection,
            current_season_number=current_season_number,
        )
    finally:
        managed_connection.close()


__all__ = [
    "get_available_pool",
    "get_deceased",
    "get_houseguest_history",
    "register_houseguest",
    "update_post_season",
]
