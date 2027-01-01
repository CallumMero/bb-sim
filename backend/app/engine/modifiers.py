"""Temporary modifier system for event-driven stat changes."""

from __future__ import annotations

from dataclasses import dataclass
from random import Random
import sqlite3
from typing import Sequence

from backend.app.engine.relationships import update_relationship
from backend.app.models.attributes import MAX_ATTRIBUTE_VALUE, MIN_ATTRIBUTE_VALUE, AttributeName
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest
from backend.app.models.modifier import Modifier
from backend.app.models.relationship import RelationshipNetwork


@dataclass(frozen=True)
class EventModifierApplication:
    """Represents all effects applied by one event modifier pass."""

    modifiers: list[Modifier]
    trust_updates: int


def _clamp_attribute_value(value: float) -> float:
    """Clamp to legal attribute bounds."""
    return max(MIN_ATTRIBUTE_VALUE, min(MAX_ATTRIBUTE_VALUE, value))


def _get_base_attribute_value(
    connection: sqlite3.Connection,
    houseguest_id: int,
    stat_name: AttributeName,
) -> float:
    """Return base attribute value for one houseguest/stat pair."""
    row = connection.execute(
        """
        SELECT base_value
        FROM attributes
        WHERE houseguest_id = ? AND stat_name = ?;
        """,
        (houseguest_id, stat_name.value),
    ).fetchone()
    if row is None:
        raise ValueError(f"Missing attribute row for houseguest={houseguest_id} stat={stat_name.value}")
    return float(row["base_value"])


def _sum_active_modifier_magnitudes(
    connection: sqlite3.Connection,
    houseguest_id: int,
    stat_name: AttributeName,
) -> float:
    """Return sum of active modifier magnitudes for one stat."""
    row = connection.execute(
        """
        SELECT COALESCE(SUM(magnitude), 0.0) AS total
        FROM modifiers
        WHERE houseguest_id = ?
          AND stat_name = ?
          AND days_remaining > 0;
        """,
        (houseguest_id, stat_name.value),
    ).fetchone()
    return float(row["total"]) if row is not None else 0.0


def _recalculate_current_attribute_value(
    connection: sqlite3.Connection,
    houseguest_id: int,
    stat_name: AttributeName,
) -> float:
    """Recompute and persist current_value based on base + active modifiers."""
    base_value = _get_base_attribute_value(connection, houseguest_id, stat_name)
    modifier_total = _sum_active_modifier_magnitudes(connection, houseguest_id, stat_name)
    updated_value = _clamp_attribute_value(base_value + modifier_total)
    connection.execute(
        """
        UPDATE attributes
        SET current_value = ?
        WHERE houseguest_id = ? AND stat_name = ?;
        """,
        (updated_value, houseguest_id, stat_name.value),
    )
    return updated_value


def _load_modifier_by_id(connection: sqlite3.Connection, modifier_id: int) -> Modifier:
    """Load one modifier row by id."""
    row = connection.execute(
        """
        SELECT *
        FROM modifiers
        WHERE id = ?;
        """,
        (modifier_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"Modifier id {modifier_id} not found.")
    return Modifier(
        id=int(row["id"]),
        houseguest_id=int(row["houseguest_id"]),
        source_event_id=int(row["source_event_id"]) if row["source_event_id"] is not None else None,
        stat_name=AttributeName(str(row["stat_name"])),
        magnitude=float(row["magnitude"]),
        duration_days=int(row["duration_days"]),
        days_remaining=int(row["days_remaining"]),
        decay_per_day=float(row["decay_per_day"]),
    )


def calculate_adaptability_decay_modifier(houseguest: Houseguest | float) -> float:
    """Return decay multiplier based on adaptability (higher = faster recovery)."""
    adaptability_value = (
        houseguest.attributes.get(AttributeName.ADAPTABILITY).effective_value
        if isinstance(houseguest, Houseguest)
        else float(houseguest)
    )
    return 1.0 + 0.008 * (min(100.0, max(1.0, adaptability_value)) - 50.0)


def _get_adaptability_value(connection: sqlite3.Connection, houseguest_id: int) -> float:
    """Fetch current adaptability value for one houseguest from attributes table."""
    row = connection.execute(
        """
        SELECT current_value
        FROM attributes
        WHERE houseguest_id = ? AND stat_name = ?;
        """,
        (houseguest_id, AttributeName.ADAPTABILITY.value),
    ).fetchone()
    if row is None:
        return 50.0
    return float(row["current_value"])


def apply_modifier(
    houseguest_id: int,
    stat_name: AttributeName,
    magnitude: float,
    duration_days: int,
    source_event_id: int | None,
    *,
    connection: sqlite3.Connection,
) -> Modifier:
    """Insert a modifier row and immediately update attribute current value."""
    if duration_days <= 0:
        raise ValueError("duration_days must be greater than zero.")
    decay_per_day = magnitude / float(duration_days)

    cursor = connection.execute(
        """
        INSERT INTO modifiers (
            houseguest_id, source_event_id, stat_name, magnitude, duration_days, days_remaining, decay_per_day
        )
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        (houseguest_id, source_event_id, stat_name.value, magnitude, duration_days, duration_days, decay_per_day),
    )
    modifier_id = int(cursor.lastrowid)
    _recalculate_current_attribute_value(connection, houseguest_id, stat_name)
    return _load_modifier_by_id(connection, modifier_id)


def get_active_modifiers(
    houseguest_id: int,
    *,
    connection: sqlite3.Connection,
) -> list[Modifier]:
    """Return all active modifiers for one houseguest."""
    rows = connection.execute(
        """
        SELECT *
        FROM modifiers
        WHERE houseguest_id = ?
          AND days_remaining > 0
        ORDER BY id ASC;
        """,
        (houseguest_id,),
    ).fetchall()
    return [
        Modifier(
            id=int(row["id"]),
            houseguest_id=int(row["houseguest_id"]),
            source_event_id=int(row["source_event_id"]) if row["source_event_id"] is not None else None,
            stat_name=AttributeName(str(row["stat_name"])),
            magnitude=float(row["magnitude"]),
            duration_days=int(row["duration_days"]),
            days_remaining=int(row["days_remaining"]),
            decay_per_day=float(row["decay_per_day"]),
        )
        for row in rows
    ]


def tick_modifiers(
    all_modifiers: Sequence[Modifier],
    *,
    connection: sqlite3.Connection,
) -> list[Modifier]:
    """
    Advance modifiers by one simulated day.

    - Decrements days_remaining.
    - Applies decay using adaptability multiplier.
    - Removes expired modifiers.
    - Recomputes affected attributes.
    """
    affected_pairs: set[tuple[int, AttributeName]] = set()
    for modifier in all_modifiers:
        if not modifier.is_active:
            continue
        adaptability_value = _get_adaptability_value(connection, modifier.houseguest_id)
        decay_multiplier = calculate_adaptability_decay_modifier(adaptability_value)
        new_days_remaining = modifier.days_remaining - 1

        if new_days_remaining <= 0:
            connection.execute("DELETE FROM modifiers WHERE id = ?;", (modifier.id,))
            affected_pairs.add((modifier.houseguest_id, modifier.stat_name))
            continue

        # At average adaptability this is linear. Fractional remaining time
        # keeps both buffs and penalties on their original side of zero.
        fraction = new_days_remaining / modifier.days_remaining
        new_magnitude = modifier.magnitude * fraction**decay_multiplier
        connection.execute(
            """
            UPDATE modifiers
            SET magnitude = ?,
                days_remaining = ?
            WHERE id = ?;
            """,
            (new_magnitude, new_days_remaining, modifier.id),
        )
        affected_pairs.add((modifier.houseguest_id, modifier.stat_name))

    for houseguest_id, stat_name in affected_pairs:
        _recalculate_current_attribute_value(connection, houseguest_id, stat_name)

    if not affected_pairs:
        return []

    houseguest_ids = {houseguest_id for houseguest_id, _ in affected_pairs}
    still_active: list[Modifier] = []
    for houseguest_id in sorted(houseguest_ids):
        still_active.extend(get_active_modifiers(houseguest_id, connection=connection))
    return still_active


def _normalize_event_type(event: Event) -> str:
    """Return normalized event type string."""
    if isinstance(event.event_type, EventType):
        return event.event_type.value
    return str(event.event_type).strip().lower()


def apply_event_modifiers(
    event: Event,
    *,
    connection: sqlite3.Connection,
    rng: Random,
    relationships: RelationshipNetwork | None = None,
) -> EventModifierApplication:
    """
    Apply event-driven modifiers.

    Current roadmap-aligned implementation supports BLINDSIDED-style events
    (directly or via betrayal + blindside flag).
    """
    event_type = _normalize_event_type(event)
    applied_modifiers: list[Modifier] = []
    trust_updates = 0

    is_blindside = event_type == "blindsided" or (
        event_type == EventType.BETRAYAL.value and bool(event.data.get("is_blindside", False))
    )
    if not is_blindside:
        return EventModifierApplication(modifiers=applied_modifiers, trust_updates=trust_updates)

    target_id = event.data.get("blindsided_houseguest_id")
    if target_id is None and event.involved_houseguests:
        target_id = event.involved_houseguests[0]
    if target_id is None:
        return EventModifierApplication(modifiers=applied_modifiers, trust_updates=trust_updates)

    duration_days = int(event.data.get("duration_days", rng.randint(2, 3)))
    applied_modifiers.append(
        apply_modifier(
            houseguest_id=int(target_id),
            stat_name=AttributeName.COMPOSURE,
            magnitude=-15.0,
            duration_days=duration_days,
            source_event_id=event.id,
            connection=connection,
        )
    )
    applied_modifiers.append(
        apply_modifier(
            houseguest_id=int(target_id),
            stat_name=AttributeName.FOCUS,
            magnitude=-10.0,
            duration_days=duration_days,
            source_event_id=event.id,
            connection=connection,
        )
    )

    if relationships is not None:
        trust_target_ids = [int(houseguest_id) for houseguest_id in event.data.get("trust_targets", [])]
        for other_id in trust_target_ids:
            if other_id == int(target_id):
                continue
            update_relationship(
                int(target_id),
                other_id,
                "trust",
                -10.0,
                relationships=relationships,
                connection=connection,
                season_id=event.season_id,
                week_id=event.week_id,
                day_number=event.day_number,
                reason="blindsided_trust_hit",
                source_event_type=event_type,
            )
            trust_updates += 1

    return EventModifierApplication(modifiers=applied_modifiers, trust_updates=trust_updates)


__all__ = [
    "EventModifierApplication",
    "apply_event_modifiers",
    "apply_modifier",
    "calculate_adaptability_decay_modifier",
    "get_active_modifiers",
    "tick_modifiers",
]
