"""Threat heat accumulation, decay, and multiplier helpers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import sqlite3

from backend.app.models.attributes import AttributeName
from backend.app.models.houseguest import Houseguest, HouseguestStatus

THREAT_HEAT_MIN: float = 0.0
THREAT_HEAT_MAX: float = 100.0

THREAT_HEAT_COMP_WIN_BASE: float = 5.0
THREAT_HEAT_WIN_HOH: float = 6.0
THREAT_HEAT_STREAK_EXPONENT: float = 1.6
THREAT_HEAT_STREAK_RESET_WEEKS: int = 2
THREAT_HEAT_SURVIVE_BLOCK: float = 4.0
THREAT_HEAT_BIG_MOVE_MIN: float = 8.0
THREAT_HEAT_BIG_MOVE_MAX: float = 12.0

THREAT_HEAT_WEEKLY_DECAY: float = 5.0
THREAT_HEAT_ACCELERATED_DECAY_WEEKS: int = 3
THREAT_HEAT_ACCELERATED_DECAY: float = 10.0
THREAT_HEAT_HIGH_GA_DECAY_BONUS_MIN: float = 0.20
THREAT_HEAT_HIGH_GA_DECAY_BONUS_MAX: float = 0.40

THREAT_HEAT_OVER_EXTENSION_PER_ALLIANCE: float = 3.0
THREAT_HEAT_OVER_EXTENSION_CAP: float = 9.0


def over_extension_heat_delta(active_alliance_count: int) -> float:
    """Capped threat gain for belonging to multiple alliances."""
    if active_alliance_count <= 1:
        return 0.0
    return min(THREAT_HEAT_OVER_EXTENSION_CAP, THREAT_HEAT_OVER_EXTENSION_PER_ALLIANCE * (active_alliance_count - 1))


def clamp_heat(value: float) -> float:
    """Clamp a threat-heat value to the legal [0, 100] range."""
    return max(THREAT_HEAT_MIN, min(THREAT_HEAT_MAX, float(value)))


def apply_heat_delta(current_heat: float, delta: float) -> float:
    """Apply one additive threat-heat delta with bounds enforcement."""
    return clamp_heat(float(current_heat) + float(delta))


def decay_threat_heat(
    current_heat: float,
    *,
    quiet_week: bool,
    quiet_weeks_in_row: int = 0,
    game_awareness: float | None = None,
) -> float:
    """Apply one week of threat-heat decay with accelerated/GA-aware logic."""
    if not quiet_week:
        return clamp_heat(current_heat)
    decay_amount = THREAT_HEAT_WEEKLY_DECAY
    if quiet_weeks_in_row >= THREAT_HEAT_ACCELERATED_DECAY_WEEKS:
        decay_amount = THREAT_HEAT_ACCELERATED_DECAY
    if game_awareness is not None and game_awareness > 65.0:
        lay_low_strength = min(1.0, (game_awareness - 65.0) / 35.0)
        decay_bonus = THREAT_HEAT_HIGH_GA_DECAY_BONUS_MIN + (
            (THREAT_HEAT_HIGH_GA_DECAY_BONUS_MAX - THREAT_HEAT_HIGH_GA_DECAY_BONUS_MIN) * lay_low_strength
        )
        decay_amount *= 1.0 + decay_bonus
    return clamp_heat(float(current_heat) - decay_amount)


def update_winning_streak(
    *,
    winning_streak: int,
    streak_last_win_week: int | None,
    current_week: int,
) -> tuple[int, int]:
    """Return updated streak and last-win week after a competition win."""
    if (
        streak_last_win_week is not None
        and (current_week - streak_last_win_week) <= THREAT_HEAT_STREAK_RESET_WEEKS
    ):
        new_streak = max(1, int(winning_streak) + 1)
    else:
        new_streak = 1
    return new_streak, current_week


def reset_winning_streak(
    *,
    winning_streak: int,
    streak_last_win_week: int | None,
    current_week: int,
) -> int:
    """Return streak value for non-winning weeks with 2-week reset window."""
    if streak_last_win_week is None:
        return 0
    if (current_week - streak_last_win_week) >= THREAT_HEAT_STREAK_RESET_WEEKS:
        return 0
    return int(winning_streak)


def competition_win_heat_delta(*, is_hoh: bool, resulting_streak: int) -> float:
    """Return heat gain from a competition win, including streak bonus."""
    base_gain = THREAT_HEAT_WIN_HOH if is_hoh else THREAT_HEAT_COMP_WIN_BASE
    streak = max(1, int(resulting_streak))
    return base_gain * (THREAT_HEAT_STREAK_EXPONENT ** (streak - 1))


def nomination_heat_multiplier(
    threat_heat: float,
    *,
    hoh_game_awareness: float,
) -> float:
    """Return nomination-ticket multiplier from perceived public threat."""
    del hoh_game_awareness
    return 1.0 + (clamp_heat(threat_heat) / 80.0)


def voting_heat_multiplier(
    threat_heat: float,
    *,
    voter_game_awareness: float,
    voter_perceptiveness: float,
) -> float:
    """Return eviction-ticket multiplier from a nominee's threat heat."""
    del voter_game_awareness, voter_perceptiveness
    return 1.0 + (clamp_heat(threat_heat) / 150.0)


def alliance_formation_heat_multiplier(member_heats: Sequence[float]) -> float:
    """Return alliance-formation probability multiplier for a candidate group."""
    if not member_heats:
        return 1.0
    normalized = [clamp_heat(value) for value in member_heats]
    average_heat = sum(normalized) / len(normalized)
    if average_heat < 60.0:
        return 1.0
    penalty = min(0.50, average_heat / 200.0)
    return max(0.50, 1.0 - penalty)


def persist_houseguest_threat_state(connection: sqlite3.Connection, houseguest: Houseguest) -> None:
    """Persist one houseguest threat-heat and streak state."""
    connection.execute(
        """
        UPDATE houseguests
        SET threat_heat = ?,
            winning_streak = ?,
            streak_last_win_week = ?
        WHERE id = ?;
        """,
        (
            float(houseguest.threat_heat),
            int(houseguest.winning_streak),
            int(houseguest.streak_last_win_week) if houseguest.streak_last_win_week is not None else None,
            houseguest.id,
        ),
    )


def update_threat_heat_for_week(
    houseguests: Sequence[Houseguest],
    *,
    week_number: int,
    hoh_id: int | None,
    veto_winner_id: int | None,
    nominee_ids: Sequence[int | None],
    replacement_nominee_id: int | None = None,
    veto_used: bool = False,
    evicted_id: int | None = None,
    connection: sqlite3.Connection | None = None,
    alliance_counts: Mapping[int, int] | None = None,
) -> dict[int, float]:
    """Apply weekly threat-heat updates/decay and optionally persist to DB."""
    if week_number <= 0:
        raise ValueError("week_number must be >= 1")

    winner_ids: set[int] = set()
    if hoh_id is not None:
        winner_ids.add(int(hoh_id))
    if veto_winner_id is not None:
        winner_ids.add(int(veto_winner_id))

    nominee_id_set = {int(houseguest_id) for houseguest_id in nominee_ids if houseguest_id is not None}
    surviving_nominee_ids = {houseguest_id for houseguest_id in nominee_id_set if houseguest_id != evicted_id}

    visible_ids = set(nominee_id_set)
    visible_ids.update(winner_ids)
    if hoh_id is not None:
        visible_ids.add(int(hoh_id))

    updated_heat: dict[int, float] = {}
    for houseguest in houseguests:
        if houseguest.status != HouseguestStatus.ACTIVE:
            continue

        won_competition = houseguest.id in winner_ids
        if won_competition:
            streak, last_win_week = update_winning_streak(
                winning_streak=houseguest.winning_streak,
                streak_last_win_week=houseguest.streak_last_win_week,
                current_week=week_number,
            )
            houseguest.winning_streak = streak
            houseguest.streak_last_win_week = last_win_week
            houseguest.threat_heat = apply_heat_delta(
                houseguest.threat_heat,
                competition_win_heat_delta(is_hoh=houseguest.id == hoh_id, resulting_streak=streak),
            )
        else:
            houseguest.winning_streak = reset_winning_streak(
                winning_streak=houseguest.winning_streak,
                streak_last_win_week=houseguest.streak_last_win_week,
                current_week=week_number,
            )

        if houseguest.id in surviving_nominee_ids:
            houseguest.threat_heat = apply_heat_delta(
                houseguest.threat_heat,
                THREAT_HEAT_SURVIVE_BLOCK,
            )

        if (
            veto_used
            and replacement_nominee_id is not None
            and hoh_id is not None
            and houseguest.id == hoh_id
        ):
            big_move_gain = (THREAT_HEAT_BIG_MOVE_MIN + THREAT_HEAT_BIG_MOVE_MAX) / 2.0
            houseguest.threat_heat = apply_heat_delta(
                houseguest.threat_heat,
                big_move_gain,
            )

        if alliance_counts is not None:
            houseguest.threat_heat = apply_heat_delta(
                houseguest.threat_heat,
                over_extension_heat_delta(alliance_counts.get(houseguest.id, 0)),
            )

        quiet_weeks_in_row = 0
        if houseguest.streak_last_win_week is not None and houseguest.id not in visible_ids:
            quiet_weeks_in_row = max(0, week_number - houseguest.streak_last_win_week)
        game_awareness = houseguest.attributes.get(AttributeName.GAME_AWARENESS).effective_value
        houseguest.threat_heat = decay_threat_heat(
            houseguest.threat_heat,
            quiet_week=houseguest.id not in visible_ids,
            quiet_weeks_in_row=quiet_weeks_in_row,
            game_awareness=game_awareness,
        )
        updated_heat[houseguest.id] = houseguest.threat_heat

        if connection is not None:
            persist_houseguest_threat_state(connection, houseguest)

    return updated_heat


__all__ = [
    "alliance_formation_heat_multiplier",
    "apply_heat_delta",
    "clamp_heat",
    "competition_win_heat_delta",
    "decay_threat_heat",
    "nomination_heat_multiplier",
    "over_extension_heat_delta",
    "persist_houseguest_threat_state",
    "reset_winning_streak",
    "update_threat_heat_for_week",
    "update_winning_streak",
    "voting_heat_multiplier",
]
