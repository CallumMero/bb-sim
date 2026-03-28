"""Threat heat accumulation, decay, and multiplier helpers."""

from __future__ import annotations

from collections.abc import Sequence
import sqlite3

from backend.app.models.houseguest import Houseguest, HouseguestStatus

THREAT_HEAT_MIN: float = 0.0
THREAT_HEAT_MAX: float = 100.0

HOH_WIN_HEAT_GAIN: float = 9.0
VETO_WIN_HEAT_GAIN: float = 6.0
NOMINATION_HEAT_GAIN: float = 4.0
REPLACEMENT_NOMINATION_EXTRA_GAIN: float = 2.0
HOH_REPLACEMENT_BIG_MOVE_GAIN: float = 3.0

VISIBLE_WEEK_DECAY: float = 1.0
QUIET_WEEK_DECAY: float = 4.0

STREAK_BONUS_PER_WIN: float = 2.0
STREAK_BONUS_MAX: float = 8.0


def clamp_heat(value: float) -> float:
    """Clamp a threat-heat value to the legal [0, 100] range."""
    return max(THREAT_HEAT_MIN, min(THREAT_HEAT_MAX, float(value)))


def apply_heat_delta(current_heat: float, delta: float) -> float:
    """Apply one additive threat-heat delta with bounds enforcement."""
    return clamp_heat(float(current_heat) + float(delta))


def decay_threat_heat(current_heat: float, *, quiet_week: bool) -> float:
    """Apply one week of threat-heat decay."""
    decay_amount = QUIET_WEEK_DECAY if quiet_week else VISIBLE_WEEK_DECAY
    return clamp_heat(float(current_heat) - decay_amount)


def update_winning_streak(
    *,
    winning_streak: int,
    streak_last_win_week: int | None,
    current_week: int,
) -> tuple[int, int]:
    """Return updated streak and last-win week after a competition win."""
    if streak_last_win_week is not None and (current_week - streak_last_win_week) == 1:
        new_streak = max(1, int(winning_streak) + 1)
    else:
        new_streak = 1
    return new_streak, current_week


def reset_winning_streak() -> int:
    """Return streak reset value for non-winning weeks."""
    return 0


def competition_win_heat_delta(*, is_hoh: bool, resulting_streak: int) -> float:
    """Return heat gain from a competition win, including streak bonus."""
    base_gain = HOH_WIN_HEAT_GAIN if is_hoh else VETO_WIN_HEAT_GAIN
    streak_bonus = min(
        STREAK_BONUS_MAX,
        max(0, int(resulting_streak) - 1) * STREAK_BONUS_PER_WIN,
    )
    return base_gain + streak_bonus


def nomination_visibility_heat_delta(*, is_replacement_nominee: bool) -> float:
    """Return nomination visibility heat gain for a nominee."""
    delta = NOMINATION_HEAT_GAIN
    if is_replacement_nominee:
        delta += REPLACEMENT_NOMINATION_EXTRA_GAIN
    return delta


def nomination_heat_multiplier(
    threat_heat: float,
    *,
    hoh_game_awareness: float,
) -> float:
    """Return nomination-ticket multiplier from perceived public threat."""
    heat_factor = clamp_heat(threat_heat) / 100.0
    awareness_factor = max(0.0, min(1.0, (float(hoh_game_awareness) - 30.0) / 70.0))
    return 1.0 + (heat_factor * awareness_factor * 0.75)


def voting_heat_multiplier(
    threat_heat: float,
    *,
    voter_game_awareness: float,
    voter_perceptiveness: float,
) -> float:
    """Return eviction-ticket multiplier from a nominee's threat heat."""
    heat_factor = clamp_heat(threat_heat) / 100.0
    game_awareness = max(0.0, min(100.0, float(voter_game_awareness)))
    perceptiveness = max(0.0, min(100.0, float(voter_perceptiveness)))
    sensitivity = ((game_awareness * 0.60) + (perceptiveness * 0.40)) / 100.0
    return 1.0 + (heat_factor * sensitivity * 0.60)


def alliance_formation_heat_multiplier(member_heats: Sequence[float]) -> float:
    """Return alliance-formation probability multiplier for a candidate group."""
    if not member_heats:
        return 1.0
    normalized = [clamp_heat(value) for value in member_heats]
    average_heat = sum(normalized) / len(normalized)
    if average_heat <= 25.0:
        return 1.0
    penalty = ((average_heat - 25.0) / 75.0) * 0.45
    return max(0.55, 1.0 - penalty)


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
    connection: sqlite3.Connection | None = None,
) -> dict[int, float]:
    """Apply weekly threat-heat updates/decay and optionally persist to DB."""
    if week_number <= 0:
        raise ValueError("week_number must be >= 1")

    winner_ids: set[int] = set()
    if hoh_id is not None:
        winner_ids.add(int(hoh_id))
    if veto_winner_id is not None:
        winner_ids.add(int(veto_winner_id))

    nomination_visibility_ids = {int(houseguest_id) for houseguest_id in nominee_ids if houseguest_id is not None}
    if replacement_nominee_id is not None:
        nomination_visibility_ids.add(int(replacement_nominee_id))

    visible_ids = set(nomination_visibility_ids)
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
            houseguest.winning_streak = reset_winning_streak()

        if houseguest.id in nomination_visibility_ids:
            houseguest.threat_heat = apply_heat_delta(
                houseguest.threat_heat,
                nomination_visibility_heat_delta(is_replacement_nominee=houseguest.id == replacement_nominee_id),
            )

        if (
            veto_used
            and replacement_nominee_id is not None
            and hoh_id is not None
            and houseguest.id == hoh_id
        ):
            houseguest.threat_heat = apply_heat_delta(
                houseguest.threat_heat,
                HOH_REPLACEMENT_BIG_MOVE_GAIN,
            )

        houseguest.threat_heat = decay_threat_heat(
            houseguest.threat_heat,
            quiet_week=houseguest.id not in visible_ids,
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
    "nomination_visibility_heat_delta",
    "persist_houseguest_threat_state",
    "reset_winning_streak",
    "update_threat_heat_for_week",
    "update_winning_streak",
    "voting_heat_multiplier",
]
