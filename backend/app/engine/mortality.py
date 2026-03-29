"""Between-season mortality checks for the persistent universe."""

from __future__ import annotations

from pathlib import Path
from random import Random
import sqlite3
from typing import Any, Mapping, Sequence

from backend.app.database import transaction
from backend.app.engine.aging import get_current_age

_MORTALITY_POINTS: tuple[tuple[int, float], ...] = (
    (0, 0.0001),
    (39, 0.0001),
    (49, 0.0005),
    (59, 0.0020),
    (69, 0.0080),
    (79, 0.0250),
    (89, 0.0800),
    (99, 0.2000),
    (120, 0.4000),
)


def _mapping_get(payload: Mapping[str, Any], key: str, default: Any = None) -> Any:
    """Return key from dict-like payloads including sqlite3.Row."""
    if isinstance(payload, dict):
        return payload.get(key, default)
    try:
        value = payload[key]
    except (KeyError, IndexError, TypeError):
        return default
    return default if value is None else value


def get_mortality_probability(age: int) -> float:
    """Return annual mortality probability using tiered interpolation."""
    age_value = max(0, int(age))
    if age_value <= _MORTALITY_POINTS[0][0]:
        return _MORTALITY_POINTS[0][1]

    for index in range(1, len(_MORTALITY_POINTS)):
        low_age, low_prob = _MORTALITY_POINTS[index - 1]
        high_age, high_prob = _MORTALITY_POINTS[index]
        if age_value <= high_age:
            if high_age == low_age:
                return high_prob
            ratio = (age_value - low_age) / float(high_age - low_age)
            return low_prob + ((high_prob - low_prob) * ratio)

    return _MORTALITY_POINTS[-1][1]


def process_death(
    global_houseguest: Mapping[str, Any],
    season_number: int,
    *,
    connection: sqlite3.Connection,
) -> dict[str, Any]:
    """Persist one death result and apply partner widowhood side effects."""
    global_houseguest_id = int(global_houseguest["id"])
    age_at_death = get_current_age(global_houseguest, int(season_number))
    showmance_partner_id = (
        int(global_houseguest["showmance_partner_id"])
        if _mapping_get(global_houseguest, "showmance_partner_id") is not None
        else None
    )

    connection.execute(
        """
        UPDATE global_houseguests
        SET status = 'deceased',
            deceased_at_season = ?,
            deceased_at_age = ?,
            showmance_partner_id = NULL,
            showmance_status = NULL
        WHERE id = ?;
        """,
        (int(season_number), age_at_death, global_houseguest_id),
    )

    if showmance_partner_id is not None:
        connection.execute(
            """
            UPDATE global_houseguests
            SET showmance_partner_id = NULL,
                showmance_status = 'widowed'
            WHERE id = ?;
            """,
            (showmance_partner_id,),
        )
        connection.execute(
            """
            UPDATE global_attributes
            SET prime_value = MIN(100, prime_value + 15),
                current_base = MIN(100, current_base + 15)
            WHERE global_houseguest_id = ? AND stat_name = 'empathy';
            """,
            (showmance_partner_id,),
        )

    return {
        "global_houseguest_id": global_houseguest_id,
        "deceased_at_season": int(season_number),
        "deceased_at_age": age_at_death,
        "showmance_partner_id": showmance_partner_id,
    }


def _run_mortality_check_with_connection(
    connection: sqlite3.Connection,
    all_global_houseguests: Sequence[Mapping[str, Any]] | None,
    current_season_number: int,
    *,
    rng: Random | None = None,
) -> list[dict[str, Any]]:
    """Execute one annual mortality pass for all living houseguests."""
    random_generator = rng or Random()
    if all_global_houseguests is None:
        rows = connection.execute(
            """
            SELECT *
            FROM global_houseguests
            WHERE status <> 'deceased'
            ORDER BY id ASC;
            """
        ).fetchall()
        global_houseguests: Sequence[Mapping[str, Any]] = rows
    else:
        global_houseguests = all_global_houseguests

    deceased: list[dict[str, Any]] = []
    for global_houseguest in global_houseguests:
        if str(_mapping_get(global_houseguest, "status", "available")) == "deceased":
            continue
        age = get_current_age(global_houseguest, int(current_season_number))
        probability = get_mortality_probability(age)
        if random_generator.random() >= probability:
            continue
        deceased.append(process_death(global_houseguest, current_season_number, connection=connection))

    return deceased


def run_mortality_check(
    all_global_houseguests: Sequence[Mapping[str, Any]] | None,
    current_season_number: int,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
    rng: Random | None = None,
) -> list[dict[str, Any]]:
    """Public mortality-check entrypoint for one universe-year tick."""
    if connection is not None:
        return _run_mortality_check_with_connection(
            connection,
            all_global_houseguests,
            current_season_number,
            rng=rng,
        )

    with transaction(db_path=db_path) as managed_connection:
        return _run_mortality_check_with_connection(
            managed_connection,
            all_global_houseguests,
            current_season_number,
            rng=rng,
        )


def run_mortality_check_for_universe(
    current_season_number: int,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
    rng: Random | None = None,
) -> list[dict[str, Any]]:
    """Convenience wrapper that loads all living globals before mortality rolls."""
    return run_mortality_check(
        all_global_houseguests=None,
        current_season_number=current_season_number,
        db_path=db_path,
        connection=connection,
        rng=rng,
    )


__all__ = [
    "get_mortality_probability",
    "process_death",
    "run_mortality_check",
    "run_mortality_check_for_universe",
]
