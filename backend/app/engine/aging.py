"""Persistent-universe aging and age-based attribute decline utilities."""

from __future__ import annotations

from pathlib import Path
import sqlite3
from typing import Any, Mapping

from backend.app.database import get_connection, transaction
from backend.app.models.attributes import ATTRIBUTE_CATEGORIES, AttributeCategory, AttributeName

_MIN_ATTRIBUTE_VALUE = 1
_MAX_ATTRIBUTE_VALUE = 100

_PHYSICAL_STATS: frozenset[AttributeName] = frozenset(
    {
        AttributeName.STRENGTH,
        AttributeName.ENDURANCE,
        AttributeName.AGILITY,
        AttributeName.STAMINA,
    }
)

_SLIGHTLY_IMPROVING_STRATEGIC_STATS: frozenset[AttributeName] = frozenset(
    {
        AttributeName.GAME_AWARENESS,
        AttributeName.PERCEPTIVENESS,
        AttributeName.ADAPTABILITY,
        AttributeName.COMPOSURE,
        AttributeName.EMPATHY,
    }
)

_SLIGHTLY_IMPROVING_SOCIAL_STATS: frozenset[AttributeName] = frozenset(
    {
        AttributeName.CHARISMA,
        AttributeName.PERSUASION,
        AttributeName.DECEPTIVENESS,
    }
)


def _clamp_attribute_value(value: int) -> int:
    """Clamp integer attribute values to the allowed simulation bounds."""
    return max(_MIN_ATTRIBUTE_VALUE, min(_MAX_ATTRIBUTE_VALUE, value))


def _resolve_current_season_number(
    connection: sqlite3.Connection,
    current_season_number: int | None = None,
) -> int:
    """Resolve the current universe season number for age calculations."""
    if current_season_number is not None:
        return max(1, int(current_season_number))

    active_row = connection.execute(
        """
        SELECT MAX(id) AS max_active_id
        FROM seasons
        WHERE status IN ('setup', 'active');
        """
    ).fetchone()
    max_active_id = int(active_row["max_active_id"]) if active_row and active_row["max_active_id"] is not None else None
    if max_active_id is not None:
        return max_active_id

    complete_row = connection.execute(
        """
        SELECT MAX(id) AS max_complete_id
        FROM seasons
        WHERE status = 'complete';
        """
    ).fetchone()
    max_complete_id = (
        int(complete_row["max_complete_id"])
        if complete_row and complete_row["max_complete_id"] is not None
        else None
    )
    if max_complete_id is None:
        return 1
    return max_complete_id + 1


def get_current_age(global_houseguest: Mapping[str, Any], current_season_number: int) -> int:
    """Return current age from birth_age plus seasons elapsed since origin season."""
    birth_age = int(global_houseguest["birth_age"])
    original_season_number = int(global_houseguest["original_season_id"])
    elapsed = max(0, int(current_season_number) - original_season_number)
    return max(1, birth_age + elapsed)


def _physical_decline_for_age(current_age: int) -> dict[AttributeName, int]:
    """Return cumulative physical decline from prime values at a given age."""
    decline_by_stat = {stat_name: 0 for stat_name in _PHYSICAL_STATS}
    if current_age <= 30:
        return decline_by_stat

    for age_year in range(31, current_age + 1):
        if age_year <= 39:
            yearly_decline = 2  # 30-39: aligns with -1..-3 range midpoint.
        elif age_year <= 49:
            yearly_decline = 3  # 40-49: aligns with -2..-4 range midpoint.
        elif age_year <= 59:
            yearly_decline = 4  # 50-59: aligns with -3..-5 range midpoint.
        else:
            yearly_decline = 5  # 60+: aligns with -4..-6 range midpoint.

        for stat_name in _PHYSICAL_STATS:
            decline_by_stat[stat_name] += yearly_decline
            if stat_name == AttributeName.STAMINA and age_year >= 50:
                # Roadmap calls out stamina as the most heavily impacted stat in older tiers.
                decline_by_stat[stat_name] += 1

    return decline_by_stat


def _experience_gain_for_age(stat_name: AttributeName, current_age: int) -> int:
    """Return non-physical experience gain used for effective veteran attributes."""
    if current_age < 50:
        return 0

    decades_since_50 = ((current_age - 50) // 10) + 1

    if stat_name == AttributeName.GAME_AWARENESS:
        # +1 per decade from 50+, reflecting veteran game memory.
        return min(10, decades_since_50)
    if stat_name in _SLIGHTLY_IMPROVING_STRATEGIC_STATS:
        return min(6, max(0, decades_since_50 - 1))
    if stat_name in _SLIGHTLY_IMPROVING_SOCIAL_STATS and current_age >= 60:
        return min(4, max(1, decades_since_50 - 1))
    return 0


def calculate_age_decline(
    global_houseguest: Mapping[str, Any],
    *,
    current_season_number: int,
) -> dict[AttributeName, int]:
    """Return per-stat cumulative decline from prime for the current age."""
    current_age = get_current_age(global_houseguest, current_season_number)
    decline_by_stat = {attribute_name: 0 for attribute_name in AttributeName}
    decline_by_stat.update(_physical_decline_for_age(current_age))
    return decline_by_stat


def _age_all_houseguests_with_connection(
    connection: sqlite3.Connection,
    *,
    current_season_number: int | None,
) -> int:
    """Apply age decline to all living global houseguests and persist current_base."""
    resolved_season_number = _resolve_current_season_number(connection, current_season_number)
    houseguest_rows = connection.execute(
        """
        SELECT id, birth_age, original_season_id, status
        FROM global_houseguests
        WHERE status <> 'deceased'
        ORDER BY id ASC;
        """
    ).fetchall()

    for row in houseguest_rows:
        global_houseguest_id = int(row["id"])
        declines = calculate_age_decline(row, current_season_number=resolved_season_number)
        attribute_rows = connection.execute(
            """
            SELECT stat_name, prime_value
            FROM global_attributes
            WHERE global_houseguest_id = ?
            ORDER BY stat_name ASC;
            """,
            (global_houseguest_id,),
        ).fetchall()
        for attribute_row in attribute_rows:
            stat_name = AttributeName(str(attribute_row["stat_name"]))
            prime_value = int(attribute_row["prime_value"])
            current_base = prime_value
            if ATTRIBUTE_CATEGORIES[stat_name] == AttributeCategory.PHYSICAL:
                current_base = _clamp_attribute_value(prime_value - int(declines[stat_name]))
            connection.execute(
                """
                UPDATE global_attributes
                SET current_base = ?
                WHERE global_houseguest_id = ? AND stat_name = ?;
                """,
                (current_base, global_houseguest_id, stat_name.value),
            )

    return len(houseguest_rows)


def age_all_houseguests(
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
    current_season_number: int | None = None,
) -> int:
    """Advance the universe by one year worth of age effects for all living houseguests."""
    if connection is not None:
        return _age_all_houseguests_with_connection(
            connection,
            current_season_number=current_season_number,
        )
    with transaction(db_path=db_path) as managed_connection:
        return _age_all_houseguests_with_connection(
            managed_connection,
            current_season_number=current_season_number,
        )


def _load_global_houseguest_row(
    connection: sqlite3.Connection,
    global_houseguest: Mapping[str, Any] | int,
) -> sqlite3.Row:
    """Resolve a global houseguest row from either mapping input or id input."""
    if isinstance(global_houseguest, Mapping):
        global_houseguest_id = int(global_houseguest["id"])
    else:
        global_houseguest_id = int(global_houseguest)

    row = connection.execute(
        """
        SELECT *
        FROM global_houseguests
        WHERE id = ?;
        """,
        (global_houseguest_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"Global houseguest {global_houseguest_id} not found.")
    return row


def _get_effective_attributes_with_connection(
    connection: sqlite3.Connection,
    global_houseguest: Mapping[str, Any] | int,
    *,
    current_season_number: int | None,
) -> dict[str, int]:
    """Return effective attributes for one global houseguest at current universe age."""
    global_row = _load_global_houseguest_row(connection, global_houseguest)
    resolved_season_number = _resolve_current_season_number(connection, current_season_number)
    current_age = get_current_age(global_row, resolved_season_number)

    attribute_rows = connection.execute(
        """
        SELECT stat_name, prime_value, current_base
        FROM global_attributes
        WHERE global_houseguest_id = ?
        ORDER BY stat_name ASC;
        """,
        (int(global_row["id"]),),
    ).fetchall()
    effective: dict[str, int] = {}
    for row in attribute_rows:
        stat_name = AttributeName(str(row["stat_name"]))
        prime_value = int(row["prime_value"])
        current_base = int(row["current_base"])

        if ATTRIBUTE_CATEGORIES[stat_name] == AttributeCategory.PHYSICAL:
            effective_value = _clamp_attribute_value(current_base)
        else:
            effective_value = _clamp_attribute_value(prime_value + _experience_gain_for_age(stat_name, current_age))
        effective[stat_name.value] = effective_value
    return effective


def get_effective_attributes(
    global_houseguest: Mapping[str, Any] | int,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
    current_season_number: int | None = None,
) -> dict[str, int]:
    """Return effective age-adjusted attributes for one global houseguest."""
    if connection is not None:
        return _get_effective_attributes_with_connection(
            connection,
            global_houseguest,
            current_season_number=current_season_number,
        )

    managed_connection = get_connection(db_path=db_path)
    try:
        return _get_effective_attributes_with_connection(
            managed_connection,
            global_houseguest,
            current_season_number=current_season_number,
        )
    finally:
        managed_connection.close()


__all__ = [
    "age_all_houseguests",
    "calculate_age_decline",
    "get_current_age",
    "get_effective_attributes",
]
