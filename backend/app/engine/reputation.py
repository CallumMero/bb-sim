"""Veteran reputation and threat utilities for returning houseguests."""

from __future__ import annotations

import json
from math import sqrt
from pathlib import Path
import sqlite3
from typing import Any, Mapping, Sequence

from backend.app.database import get_connection, transaction
from backend.app.engine.relationships import update_relationship
from backend.app.models.attributes import AttributeName
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import RelationshipNetwork

_REPUTATION_MIN = 0.0
_REPUTATION_MAX = 100.0


def _mapping_get(payload: Mapping[str, Any], key: str, default: Any = None) -> Any:
    """Return key from dict-like payloads including sqlite3.Row."""
    if isinstance(payload, dict):
        return payload.get(key, default)
    try:
        value = payload[key]
    except (KeyError, IndexError, TypeError):
        return default
    return default if value is None else value


def _clamp_score(value: float, *, minimum: float = _REPUTATION_MIN, maximum: float = _REPUTATION_MAX) -> float:
    """Clamp floating-point scores to a configured range."""
    return max(minimum, min(maximum, value))


def _safe_json_list(payload: Any) -> list[Any]:
    """Normalize key-moment payloads into list form."""
    if isinstance(payload, list):
        return payload
    if payload is None:
        return []
    if isinstance(payload, str):
        try:
            decoded = json.loads(payload)
        except json.JSONDecodeError:
            return []
        return decoded if isinstance(decoded, list) else []
    return []


def calculate_reputation(
    global_houseguest: Mapping[str, Any],
    season_appearances: Sequence[Mapping[str, Any]],
) -> dict[str, float]:
    """Compute reputation dimensions from historical performance."""
    seasons_played = int(_mapping_get(global_houseguest, "seasons_played", len(season_appearances)))
    total_comp_wins = int(_mapping_get(global_houseguest, "total_comp_wins", 0))
    finish_positions = [
        int(appearance["finish_position"])
        for appearance in season_appearances
        if _mapping_get(appearance, "finish_position") is not None
    ]

    finish_component = 0.0
    for finish_position in finish_positions:
        if finish_position == 1:
            finish_component += 45.0
        elif finish_position <= 3:
            finish_component += 25.0
        elif finish_position <= 6:
            finish_component += 12.0
        else:
            finish_component += 4.0

    seasons_component = min(24.0, seasons_played * 6.0)
    comp_component = min(26.0, total_comp_wins * 2.1)

    strategic_flags = 0
    social_flags = 0
    for appearance in season_appearances:
        key_moments = _safe_json_list(
            _mapping_get(appearance, "key_moments_json") or _mapping_get(appearance, "key_moments")
        )
        for moment in key_moments:
            if not isinstance(moment, Mapping):
                continue
            event_type = str(moment.get("event_type", "")).lower()
            if "betray" in event_type or "blindside" in event_type:
                strategic_flags += 1
            if event_type in {"bonding", "alliance_formed", "jury_management"}:
                social_flags += 1

    strategic_component = min(22.0, strategic_flags * 2.75)
    social_component = min(20.0, social_flags * 2.0 + max(0, seasons_played - 1) * 1.5)

    threat_base = _clamp_score(finish_component + seasons_component + comp_component + (strategic_component * 0.8))
    strategic_reputation = _clamp_score(strategic_component + (finish_component * 0.35))
    social_reputation = _clamp_score(social_component + (seasons_component * 0.5))
    comp_reputation = _clamp_score(comp_component + max(0.0, (finish_component - 10.0) * 0.25))

    return {
        "threat_base": threat_base,
        "strategic_reputation": strategic_reputation,
        "social_reputation": social_reputation,
        "comp_reputation": comp_reputation,
    }


def calculate_veteran_threat_modifier(veteran: Mapping[str, Any], cast_veterans_count: int) -> float:
    """Apply veteran-density dilution to one veteran's threat score."""
    veteran_count = max(1, int(cast_veterans_count))
    base_threat = float(_mapping_get(veteran, "threat_base", 0.0))
    diluted = base_threat * (1.0 / sqrt(float(veteran_count)))
    return _clamp_score(diluted)


def apply_reputation_to_initial_relationships(
    veteran: Houseguest,
    all_houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork,
    *,
    cast_veterans_count: int,
    veteran_reputation: Mapping[str, Any],
    connection: sqlite3.Connection | None = None,
    season_id: int | None = None,
    day_number: int = 1,
) -> dict[int, float]:
    """Shift strategic assessment toward a veteran based on perceived threat."""
    threat_modifier = calculate_veteran_threat_modifier(veteran_reputation, cast_veterans_count)
    base_shift = max(0.0, threat_modifier / 4.0)  # Winner-tier vets land near +15..+25 pre-awareness scaling.
    applied: dict[int, float] = {}

    for houseguest in all_houseguests:
        if houseguest.id == veteran.id:
            continue
        awareness = houseguest.attributes.get(AttributeName.GAME_AWARENESS).effective_value
        awareness_factor = 0.55 + (awareness / 100.0)  # 0.55..1.55
        shift = _clamp_score(base_shift * awareness_factor, minimum=0.0, maximum=30.0)
        applied[houseguest.id] = shift
        update_relationship(
            houseguest.id,
            veteran.id,
            "strategic_assessment",
            shift,
            relationships=relationships,
            connection=connection,
            season_id=season_id,
            day_number=day_number,
            reason="veteran_reputation_threat",
            source_event_type="season_setup",
        )
    return applied


def apply_alliance_magnet_effect(
    veteran: Houseguest,
    rookies: Sequence[Houseguest],
    *,
    relationships: RelationshipNetwork | None = None,
    connection: sqlite3.Connection | None = None,
    season_id: int | None = None,
    day_number: int = 1,
) -> dict[int, float]:
    """Return and optionally apply rookie alliance-attraction bonuses toward veterans."""
    charisma = veteran.attributes.get(AttributeName.CHARISMA).effective_value
    bonuses: dict[int, float] = {}
    for rookie in rookies:
        rookie_awareness = rookie.attributes.get(AttributeName.GAME_AWARENESS).effective_value
        attraction = 0.12 + (charisma / 240.0) + ((100.0 - rookie_awareness) / 300.0)
        bonuses[rookie.id] = min(0.95, attraction)
        if relationships is not None:
            update_relationship(
                rookie.id,
                veteran.id,
                "strategic_assessment",
                bonuses[rookie.id] * 8.0,
                relationships=relationships,
                connection=connection,
                season_id=season_id,
                day_number=day_number,
                reason="veteran_alliance_magnet",
                source_event_type="season_setup",
            )
    return bonuses


def apply_confidence_modifier(
    veteran: Houseguest,
    *,
    season_appearances: Sequence[Mapping[str, Any]],
    connection: sqlite3.Connection | None = None,
) -> dict[str, float]:
    """Apply/return confidence modifiers from veteran historical performance."""
    finish_positions = [
        int(appearance["finish_position"])
        for appearance in season_appearances
        if _mapping_get(appearance, "finish_position") is not None
    ]
    seasons_played = len(season_appearances)
    best_finish = min(finish_positions) if finish_positions else None
    worst_finish = max(finish_positions) if finish_positions else None

    composure_delta = 0.0
    focus_delta = 0.0
    adaptability_delta = 0.0

    if best_finish == 1:
        composure_delta += 7.0
        focus_delta += 4.0
    elif best_finish is not None and best_finish <= 3:
        composure_delta += 4.5
        focus_delta += 2.5

    if worst_finish is not None and worst_finish >= 10:
        composure_delta -= 4.0

    if seasons_played > 0:
        adaptability_delta += min(20.0, seasons_played * 3.0)

    updates = {
        AttributeName.COMPOSURE.value: composure_delta,
        AttributeName.FOCUS.value: focus_delta,
        AttributeName.ADAPTABILITY.value: adaptability_delta,
    }

    if connection is not None:
        for stat_name, delta in updates.items():
            if delta == 0:
                continue
            connection.execute(
                """
                UPDATE attributes
                SET current_value = MIN(100, MAX(1, current_value + ?))
                WHERE houseguest_id = ? AND stat_name = ?;
                """,
                (delta, veteran.id, stat_name),
            )
    return updates


def _load_global_and_appearances(
    connection: sqlite3.Connection,
    global_houseguest_id: int,
) -> tuple[sqlite3.Row | None, list[sqlite3.Row]]:
    """Load one global houseguest and all appearance rows."""
    global_row = connection.execute(
        """
        SELECT *
        FROM global_houseguests
        WHERE id = ?;
        """,
        (global_houseguest_id,),
    ).fetchone()
    appearances = connection.execute(
        """
        SELECT *
        FROM season_appearances
        WHERE global_houseguest_id = ?
        ORDER BY season_id ASC;
        """,
        (global_houseguest_id,),
    ).fetchall()
    return global_row, appearances


def _upsert_reputation_score(
    connection: sqlite3.Connection,
    *,
    global_houseguest_id: int,
    season_id: int,
    score: Mapping[str, float],
) -> None:
    """Insert or update one persistent reputation score row."""
    connection.execute(
        """
        INSERT INTO reputation_scores (
            global_houseguest_id,
            threat_base,
            strategic_reputation,
            social_reputation,
            comp_reputation,
            updated_after_season_id
        )
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(global_houseguest_id)
        DO UPDATE SET
            threat_base = excluded.threat_base,
            strategic_reputation = excluded.strategic_reputation,
            social_reputation = excluded.social_reputation,
            comp_reputation = excluded.comp_reputation,
            updated_after_season_id = excluded.updated_after_season_id,
            created_at = CURRENT_TIMESTAMP;
        """,
        (
            global_houseguest_id,
            float(score["threat_base"]),
            float(score["strategic_reputation"]),
            float(score["social_reputation"]),
            float(score["comp_reputation"]),
            season_id,
        ),
    )


def _update_reputation_scores_with_connection(connection: sqlite3.Connection, season_id: int) -> int:
    """Recalculate and persist reputation scores for one season's participants."""
    participant_rows = connection.execute(
        """
        SELECT DISTINCT global_houseguest_id
        FROM houseguests
        WHERE season_id = ? AND global_houseguest_id IS NOT NULL;
        """,
        (season_id,),
    ).fetchall()
    updated = 0
    for participant_row in participant_rows:
        global_houseguest_id = int(participant_row["global_houseguest_id"])
        global_row, appearances = _load_global_and_appearances(connection, global_houseguest_id)
        if global_row is None:
            continue
        score = calculate_reputation(global_row, appearances)
        _upsert_reputation_score(
            connection,
            global_houseguest_id=global_houseguest_id,
            season_id=season_id,
            score=score,
        )
        updated += 1
    return updated


def update_reputation_scores_for_season(
    season_id: int,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
) -> int:
    """Public entrypoint to persist reputation updates for a completed season."""
    if connection is not None:
        return _update_reputation_scores_with_connection(connection, season_id)
    with transaction(db_path=db_path) as managed_connection:
        return _update_reputation_scores_with_connection(managed_connection, season_id)


def load_reputation_for_global_houseguest(
    global_houseguest_id: int,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
) -> dict[str, float]:
    """Load or derive one global houseguest reputation profile."""
    owns_connection = connection is None
    managed_connection = connection or get_connection(db_path=db_path)
    try:
        row = managed_connection.execute(
            """
            SELECT threat_base, strategic_reputation, social_reputation, comp_reputation
            FROM reputation_scores
            WHERE global_houseguest_id = ?;
            """,
            (global_houseguest_id,),
        ).fetchone()
        if row is not None:
            return {
                "threat_base": float(row["threat_base"]),
                "strategic_reputation": float(row["strategic_reputation"]),
                "social_reputation": float(row["social_reputation"]),
                "comp_reputation": float(row["comp_reputation"]),
            }
        global_row, appearances = _load_global_and_appearances(managed_connection, global_houseguest_id)
        if global_row is None:
            return {
                "threat_base": 0.0,
                "strategic_reputation": 0.0,
                "social_reputation": 0.0,
                "comp_reputation": 0.0,
            }
        return calculate_reputation(global_row, appearances)
    finally:
        if owns_connection:
            managed_connection.close()


__all__ = [
    "apply_alliance_magnet_effect",
    "apply_confidence_modifier",
    "apply_reputation_to_initial_relationships",
    "calculate_reputation",
    "calculate_veteran_threat_modifier",
    "load_reputation_for_global_houseguest",
    "update_reputation_scores_for_season",
]
