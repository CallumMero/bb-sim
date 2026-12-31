"""Weekly personality drift engine and persistence helpers."""

from __future__ import annotations

from collections import defaultdict
import json
from random import Random
import sqlite3

from backend.app.engine.emotion_regulation import current_composure
from backend.app.engine.modifiers import get_active_modifiers
from backend.app.models.attributes import AttributeName, MAX_ATTRIBUTE_VALUE, MIN_ATTRIBUTE_VALUE
from backend.app.models.houseguest import Houseguest, HouseguestStatus

DRIFT_WEEKLY_CAP_PER_STAT: float = 3.0
DRIFT_SEASON_CAP_PER_STAT: float = 15.0
DRIFT_MIN_EFFECTIVE_DELTA: float = 0.10

DRIFT_TARGET_STATS: tuple[AttributeName, ...] = (
    AttributeName.CHARISMA,
    AttributeName.COMPOSURE,
    AttributeName.DECEPTIVENESS,
    AttributeName.EMPATHY,
    AttributeName.GAME_AWARENESS,
    AttributeName.LOYALTY,
    AttributeName.PERCEPTIVENESS,
    AttributeName.PERSUASION,
    AttributeName.RISK_TOLERANCE,
)

POSITIVE_EVENT_SIGNAL: dict[str, float] = {
    "bonding": 0.9,
    "competition": 0.5,
    "alliance_formed": 0.7,
}
NEGATIVE_EVENT_SIGNAL: dict[str, float] = {
    "argument": -1.0,
    "eviction": -0.7,
    "betrayal": -0.8,
    "alliance_dissolved": -0.6,
}


def _clamp_float(value: float, minimum: float, maximum: float) -> float:
    """Clamp one float to bounds."""
    return max(minimum, min(maximum, value))


def _clamp_attribute_value(value: float) -> int:
    """Clamp one value to valid integer attribute range."""
    bounded = _clamp_float(float(value), float(MIN_ATTRIBUTE_VALUE), float(MAX_ATTRIBUTE_VALUE))
    return int(round(bounded))


# These events used to be saved without a week, so they never influenced drift.
_ALLIANCE_EVENT_TYPES: frozenset[str] = frozenset({"alliance_formed", "alliance_dissolved", "betrayal"})


def _load_event_signals_for_week(
    connection: sqlite3.Connection,
    week_id: int,
    *,
    include_alliance_events: bool = True,
) -> dict[int, float]:
    """Load per-houseguest event signal for one week from existing event logs."""
    rows = connection.execute(
        """
        SELECT event_type, involved_houseguests_json
        FROM events
        WHERE week_id = ?;
        """,
        (week_id,),
    ).fetchall()
    signals: dict[int, float] = defaultdict(float)
    for row in rows:
        event_type = str(row["event_type"]).strip().lower()
        if event_type in _ALLIANCE_EVENT_TYPES and not include_alliance_events:
            continue
        if event_type in POSITIVE_EVENT_SIGNAL:
            signal = POSITIVE_EVENT_SIGNAL[event_type]
        elif event_type in NEGATIVE_EVENT_SIGNAL:
            signal = NEGATIVE_EVENT_SIGNAL[event_type]
        else:
            continue

        try:
            involved = json.loads(str(row["involved_houseguests_json"]))
        except json.JSONDecodeError:
            involved = []
        if not isinstance(involved, list):
            continue
        for houseguest_id in involved:
            try:
                signals[int(houseguest_id)] += signal
            except (TypeError, ValueError):
                continue
    return dict(signals)


def _load_season_drift_totals(
    connection: sqlite3.Connection,
    *,
    season_id: int,
) -> dict[tuple[int, AttributeName], float]:
    """Return cumulative season drift totals keyed by (houseguest_id, stat_name)."""
    rows = connection.execute(
        """
        SELECT houseguest_id, stat_name, COALESCE(SUM(delta_value), 0) AS total_delta
        FROM personality_drift_log
        WHERE season_id = ?
        GROUP BY houseguest_id, stat_name;
        """,
        (season_id,),
    ).fetchall()
    totals: dict[tuple[int, AttributeName], float] = {}
    for row in rows:
        stat_name = AttributeName(str(row["stat_name"]))
        totals[(int(row["houseguest_id"]), stat_name)] = float(row["total_delta"])
    return totals


def _base_context_adjustments(
    houseguest: Houseguest,
    *,
    hoh_id: int | None,
    nominee_ids: set[int],
    replacement_nominee_id: int | None,
    evicted_id: int | None,
    event_signal: float,
) -> dict[AttributeName, float]:
    """Return deterministic context-driven drift adjustments for one houseguest."""
    adjustments: dict[AttributeName, float] = defaultdict(float)

    if hoh_id is not None and houseguest.id == hoh_id:
        adjustments[AttributeName.GAME_AWARENESS] += 0.55
        adjustments[AttributeName.COMPOSURE] += 0.35
        adjustments[AttributeName.EMPATHY] -= 0.20

    if houseguest.id in nominee_ids:
        adjustments[AttributeName.COMPOSURE] -= 0.90
        adjustments[AttributeName.RISK_TOLERANCE] += 0.45
        adjustments[AttributeName.GAME_AWARENESS] += 0.40

    if replacement_nominee_id is not None and houseguest.id == replacement_nominee_id:
        adjustments[AttributeName.COMPOSURE] -= 0.35
        adjustments[AttributeName.DECEPTIVENESS] += 0.20

    if evicted_id is not None and houseguest.id == evicted_id:
        adjustments[AttributeName.COMPOSURE] -= 1.00
        adjustments[AttributeName.LOYALTY] -= 0.60

    if houseguest.threat_heat >= 60.0:
        adjustments[AttributeName.DECEPTIVENESS] += 0.35
        adjustments[AttributeName.GAME_AWARENESS] += 0.30
        adjustments[AttributeName.LOYALTY] -= 0.30

    if event_signal > 0:
        adjustments[AttributeName.EMPATHY] += event_signal * 0.25
        adjustments[AttributeName.CHARISMA] += event_signal * 0.20
    elif event_signal < 0:
        adjustments[AttributeName.COMPOSURE] += event_signal * 0.30
        adjustments[AttributeName.LOYALTY] += event_signal * 0.20

    return dict(adjustments)


def _season_capped_delta(
    *,
    current_total: float,
    proposed_delta: float,
) -> float:
    """Clamp one proposed drift delta to respect the season cap."""
    upper_room = DRIFT_SEASON_CAP_PER_STAT - current_total
    lower_room = -DRIFT_SEASON_CAP_PER_STAT - current_total
    return _clamp_float(proposed_delta, lower_room, upper_room)


def load_houseguest_drift_summary_map(
    connection: sqlite3.Connection,
    *,
    season_id: int,
) -> dict[int, dict[str, float | int | None]]:
    """Return drift summary map keyed by houseguest id for API/serialization."""
    totals = connection.execute(
        """
        SELECT
            houseguest_id,
            COALESCE(SUM(delta_value), 0) AS total_delta,
            COALESCE(SUM(ABS(delta_value)), 0) AS total_magnitude
        FROM personality_drift_log
        WHERE season_id = ?
        GROUP BY houseguest_id;
        """,
        (season_id,),
    ).fetchall()
    latest_weeks = connection.execute(
        """
        WITH latest AS (
            SELECT houseguest_id, MAX(week_number) AS last_week
            FROM personality_drift_log
            WHERE season_id = ?
            GROUP BY houseguest_id
        )
        SELECT
            d.houseguest_id,
            l.last_week,
            COALESCE(SUM(ABS(d.delta_value)), 0) AS last_week_magnitude
        FROM personality_drift_log d
        INNER JOIN latest l
            ON l.houseguest_id = d.houseguest_id
           AND l.last_week = d.week_number
        WHERE d.season_id = ?
        GROUP BY d.houseguest_id, l.last_week;
        """,
        (season_id, season_id),
    ).fetchall()

    summary: dict[int, dict[str, float | int | None]] = {}
    for row in totals:
        houseguest_id = int(row["houseguest_id"])
        summary[houseguest_id] = {
            "drift_total_delta": float(row["total_delta"]),
            "drift_total_magnitude": float(row["total_magnitude"]),
            "drift_last_week_magnitude": 0.0,
            "drift_last_week": None,
        }
    for row in latest_weeks:
        houseguest_id = int(row["houseguest_id"])
        payload = summary.setdefault(
            houseguest_id,
            {
                "drift_total_delta": 0.0,
                "drift_total_magnitude": 0.0,
                "drift_last_week_magnitude": 0.0,
                "drift_last_week": None,
            },
        )
        payload["drift_last_week_magnitude"] = float(row["last_week_magnitude"])
        payload["drift_last_week"] = int(row["last_week"]) if row["last_week"] is not None else None
    return summary


def apply_weekly_personality_drift(
    houseguests: list[Houseguest],
    *,
    season_id: int,
    week_id: int,
    week_number: int,
    hoh_id: int | None,
    nominee_ids: list[int | None],
    replacement_nominee_id: int | None,
    evicted_id: int | None,
    connection: sqlite3.Connection,
    rng: Random,
    include_alliance_events: bool = True,
) -> dict[int, dict[str, float | int]]:
    """Apply weekly drift with per-week and per-season caps, and persist log rows."""
    drift_totals = _load_season_drift_totals(connection, season_id=season_id)
    event_signals = _load_event_signals_for_week(
        connection, week_id, include_alliance_events=include_alliance_events
    )
    nominee_id_set = {houseguest_id for houseguest_id in nominee_ids if houseguest_id is not None}

    summary: dict[int, dict[str, float | int]] = {}
    for houseguest in houseguests:
        if houseguest.status == HouseguestStatus.EVICTED:
            continue

        # Eviction shocks and same-week recoveries may post after loading the guest.
        composure = current_composure(houseguest, connection)
        houseguest.attributes.get(AttributeName.COMPOSURE).current_value = composure
        active_deltas: dict[AttributeName, float] = defaultdict(float)
        for modifier in get_active_modifiers(houseguest.id, connection=connection):
            active_deltas[modifier.stat_name] += modifier.magnitude
        adaptability = houseguest.attributes.get(AttributeName.ADAPTABILITY).effective_value
        volatility = ((100.0 - composure) / 100.0) * 0.55 + (adaptability / 100.0) * 0.45
        base_adjustments = _base_context_adjustments(
            houseguest,
            hoh_id=hoh_id,
            nominee_ids=nominee_id_set,
            replacement_nominee_id=replacement_nominee_id,
            evicted_id=evicted_id,
            event_signal=float(event_signals.get(houseguest.id, 0.0)),
        )

        applied_count = 0
        total_abs_delta = 0.0
        for stat_name in DRIFT_TARGET_STATS:
            deterministic = float(base_adjustments.get(stat_name, 0.0))
            stochastic = rng.uniform(-0.75, 0.75) * volatility
            proposed_delta = deterministic + stochastic
            proposed_delta = _clamp_float(
                proposed_delta,
                -DRIFT_WEEKLY_CAP_PER_STAT,
                DRIFT_WEEKLY_CAP_PER_STAT,
            )
            cumulative_total = drift_totals.get((houseguest.id, stat_name), 0.0)
            proposed_delta = _season_capped_delta(current_total=cumulative_total, proposed_delta=proposed_delta)
            if abs(proposed_delta) < DRIFT_MIN_EFFECTIVE_DELTA:
                continue

            attribute = houseguest.attributes.get(stat_name)
            old_base = int(attribute.base_value)
            old_current = float(attribute.current_value)
            new_base = _clamp_attribute_value(old_base + proposed_delta)
            actual_delta = float(new_base - old_base)
            if abs(actual_delta) < DRIFT_MIN_EFFECTIVE_DELTA:
                continue
            # Reapply the entire delta when the previous value was clipped at a bound.
            current = new_base + active_deltas[stat_name] if stat_name in active_deltas else old_current + actual_delta
            new_current = _clamp_float(current, float(MIN_ATTRIBUTE_VALUE), float(MAX_ATTRIBUTE_VALUE))

            attribute.base_value = new_base
            attribute.current_value = new_current
            connection.execute(
                """
                UPDATE attributes
                SET base_value = ?, current_value = ?
                WHERE houseguest_id = ? AND stat_name = ?;
                """,
                (
                    new_base,
                    new_current,
                    houseguest.id,
                    stat_name.value,
                ),
            )
            connection.execute(
                """
                INSERT INTO personality_drift_log (
                    season_id,
                    week_id,
                    week_number,
                    houseguest_id,
                    stat_name,
                    delta_value,
                    old_base_value,
                    new_base_value,
                    drift_reason
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    season_id,
                    week_id,
                    week_number,
                    houseguest.id,
                    stat_name.value,
                    actual_delta,
                    old_base,
                    new_base,
                    "weekly",
                ),
            )
            drift_totals[(houseguest.id, stat_name)] = cumulative_total + actual_delta
            applied_count += 1
            total_abs_delta += abs(actual_delta)

        summary[houseguest.id] = {"stat_changes": applied_count, "total_abs_delta": total_abs_delta}

    return summary


def sync_houseguest_attributes_to_global_baseline(
    connection: sqlite3.Connection,
    *,
    global_houseguest_id: int,
    season_houseguest_id: int,
) -> int:
    """Persist final season base attributes into global current_base values."""
    rows = connection.execute(
        """
        SELECT stat_name, base_value
        FROM attributes
        WHERE houseguest_id = ?;
        """,
        (season_houseguest_id,),
    ).fetchall()
    updates = 0
    for row in rows:
        result = connection.execute(
            """
            UPDATE global_attributes
            SET current_base = ?
            WHERE global_houseguest_id = ? AND stat_name = ?;
            """,
            (
                int(row["base_value"]),
                global_houseguest_id,
                str(row["stat_name"]),
            ),
        )
        updates += int(result.rowcount)
    return updates


__all__ = [
    "DRIFT_SEASON_CAP_PER_STAT",
    "DRIFT_TARGET_STATS",
    "DRIFT_WEEKLY_CAP_PER_STAT",
    "apply_weekly_personality_drift",
    "load_houseguest_drift_summary_map",
    "sync_houseguest_attributes_to_global_baseline",
]
