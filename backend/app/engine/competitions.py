"""Competition selection and resolution engine."""

from __future__ import annotations

from dataclasses import dataclass
import json
from random import Random
import sqlite3
from typing import Mapping, Sequence

from backend.app.engine.attributes import get_competition_scores
from backend.app.engine.ticket_calculations import (
    apply_floor,
    resolve_outcome,
    tickets_to_probability_distribution,
)
from backend.app.models.attributes import AttributeName
from backend.app.models.competition import Competition, CompetitionCategory, CompetitionEntry, CompetitionType
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.modifier import Modifier
from backend.app.models.season import Season
from backend.app.models.week import Week
from backend.db.queries import insert_event

MINIMUM_COMPETITION_FLOOR: float = 0.03

# "Competitiveness" dial. Competitor scores are raised to this power before
# odds are computed, so stronger (comp-relevant) competitors pull meaningfully
# ahead while the weighted roll + per-competitor floor still let anyone win.
# 1.0 = flat/linear (old behaviour); 3.0 = cubed (strong but not certain favourites).
COMPETITION_SKILL_EXPONENT: float = 3.0
_DEFAULT_CATEGORY_WEIGHT: float = 1.0


@dataclass(frozen=True)
class CompetitionResolutionResult:
    """Convenience payload returned by the resolver."""

    competition: Competition
    probability_distribution: list[tuple[int, float]]
    raw_scores: list[tuple[int, float]]


def _get_previous_hoh_category(
    connection: sqlite3.Connection,
    season_id: int,
    week_number: int,
) -> CompetitionCategory | None:
    """Return the previous week's HoH category when one exists."""
    row = connection.execute(
        """
        SELECT c.category
        FROM competitions c
        INNER JOIN weeks w ON w.id = c.week_id
        WHERE w.season_id = ?
          AND w.week_number < ?
          AND c.comp_type = ?
        ORDER BY w.week_number DESC, c.id DESC
        LIMIT 1;
        """,
        (season_id, week_number, CompetitionType.HOH.value),
    ).fetchone()
    if row is None:
        return None
    return CompetitionCategory(str(row["category"]))


def select_competition_category(
    season: Season,
    week_number: int,
    *,
    rng: Random,
    connection: sqlite3.Connection | None = None,
) -> CompetitionCategory:
    """
    Select a competition category with weighted randomness and repeat protection.

    When possible, the previous HoH category is removed from the next-week draw.
    """
    weights: dict[CompetitionCategory, float] = {
        category: _DEFAULT_CATEGORY_WEIGHT for category in CompetitionCategory
    }

    previous_category: CompetitionCategory | None = None
    if connection is not None and week_number > 1:
        previous_category = _get_previous_hoh_category(connection, season.id, week_number)

    if previous_category is not None and len(weights) > 1:
        weights[previous_category] = 0.0

    total_weight = sum(weights.values())
    if total_weight <= 0.0:
        weights = {category: _DEFAULT_CATEGORY_WEIGHT for category in CompetitionCategory}
        total_weight = sum(weights.values())

    roll = rng.random() * total_weight
    cumulative = 0.0
    chosen_category = CompetitionCategory.ENDURANCE
    for category, weight in weights.items():
        cumulative += weight
        if roll <= cumulative:
            chosen_category = category
            break

    return chosen_category


def _get_houseguest_lookup(houseguests: Sequence[Houseguest]) -> dict[int, Houseguest]:
    """Return id-indexed houseguest lookup."""
    return {houseguest.id: houseguest for houseguest in houseguests}


def get_eligible_competitors(
    houseguests: Sequence[Houseguest],
    comp_type: CompetitionType,
    week: Week | None = None,
    *,
    rng: Random,
    outgoing_hoh_id: int | None = None,
    nominee_ids: Sequence[int] | None = None,
) -> list[Houseguest]:
    """Filter eligible competitors using HoH/Veto eligibility rules."""
    active_houseguests = [houseguest for houseguest in houseguests if houseguest.status == HouseguestStatus.ACTIVE]
    if not active_houseguests:
        return []

    if comp_type == CompetitionType.HOH:
        blocked_hoh_id = outgoing_hoh_id
        if blocked_hoh_id is None and week is not None:
            blocked_hoh_id = week.hoh_id
        return [houseguest for houseguest in active_houseguests if houseguest.id != blocked_hoh_id]

    if comp_type == CompetitionType.VETO:
        houseguest_by_id = _get_houseguest_lookup(active_houseguests)
        selected_ids: list[int] = []

        hoh_id = week.hoh_id if week is not None else None
        if hoh_id is not None and hoh_id in houseguest_by_id:
            selected_ids.append(hoh_id)

        candidate_nominee_ids = list(nominee_ids or [])
        if week is not None:
            if week.nominee_1_id is not None:
                candidate_nominee_ids.append(week.nominee_1_id)
            if week.nominee_2_id is not None:
                candidate_nominee_ids.append(week.nominee_2_id)

        for nominee_id in candidate_nominee_ids:
            if nominee_id in houseguest_by_id and nominee_id not in selected_ids:
                selected_ids.append(nominee_id)

        remaining_ids = [houseguest.id for houseguest in active_houseguests if houseguest.id not in selected_ids]
        draw_count = min(3, len(remaining_ids))
        if draw_count > 0:
            selected_ids.extend(rng.sample(remaining_ids, k=draw_count))

        return [houseguest_by_id[houseguest_id] for houseguest_id in selected_ids]

    return list(active_houseguests)


def _insert_competition_row(
    connection: sqlite3.Connection,
    week_id: int,
    comp_type: CompetitionType,
    category: CompetitionCategory,
    winner_id: int,
    probability_distribution: list[tuple[int, float]],
    roll_value: float,
) -> int:
    """Insert competition row and return new id."""
    distribution_json = json.dumps(
        [
            {"houseguest_id": houseguest_id, "probability": probability}
            for houseguest_id, probability in probability_distribution
        ]
    )
    cursor = connection.execute(
        """
        INSERT INTO competitions (week_id, comp_type, category, winner_id, probability_distribution_json, roll_value)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (week_id, comp_type.value, category.value, winner_id, distribution_json, roll_value),
    )
    return int(cursor.lastrowid)


def _insert_competition_entries(
    connection: sqlite3.Connection,
    competition_id: int,
    entries: Sequence[CompetitionEntry],
) -> None:
    """Insert all competition entries for one competition."""
    for entry in entries:
        connection.execute(
            """
            INSERT INTO competition_entries (competition_id, houseguest_id, raw_score, probability, final_rank)
            VALUES (?, ?, ?, ?, ?);
            """,
            (competition_id, entry.houseguest_id, entry.raw_score, entry.probability, entry.final_rank),
        )


def _apply_exact_tie_break_adjustments(
    ticket_pool: dict[int, float],
    competitors: Sequence[Houseguest],
    *,
    rng: Random,
) -> dict[int, float]:
    """
    Break exact ticket ties with spec tiebreakers:
    1) higher composure, 2) higher focus, 3) random.
    """
    competitor_by_id = {houseguest.id: houseguest for houseguest in competitors}
    grouped_by_value: dict[float, list[int]] = {}
    for houseguest_id, tickets in ticket_pool.items():
        grouped_by_value.setdefault(round(float(tickets), 8), []).append(houseguest_id)

    adjusted_pool = dict(ticket_pool)
    for tied_ids in grouped_by_value.values():
        if len(tied_ids) <= 1:
            continue
        shuffled = list(tied_ids)
        rng.shuffle(shuffled)
        ranked = sorted(
            shuffled,
            key=lambda houseguest_id: (
                competitor_by_id[houseguest_id].attributes.get(AttributeName.COMPOSURE).effective_value,
                competitor_by_id[houseguest_id].attributes.get(AttributeName.FOCUS).effective_value,
            ),
            reverse=True,
        )
        count = len(ranked)
        for index, houseguest_id in enumerate(ranked, start=1):
            adjusted_pool[houseguest_id] += (count - index + 1) * 1e-6
    return adjusted_pool


def resolve_competition(
    competitors: Sequence[Houseguest],
    category: CompetitionCategory,
    modifier_map: Mapping[int, Sequence[Modifier]] | None = None,
    *,
    comp_type: CompetitionType,
    week_id: int,
    connection: sqlite3.Connection,
    rng: Random,
    minimum_floor: float = MINIMUM_COMPETITION_FLOOR,
) -> CompetitionResolutionResult:
    """
    Resolve one competition and persist the result + entries to SQLite.

    Returns the Competition model plus raw/probability context for validations and
    narrative generation.
    """
    if not competitors:
        raise ValueError("resolve_competition requires at least one competitor.")

    raw_scores = get_competition_scores(competitors, category, modifier_map=modifier_map or {})
    # Sharpen via the competitiveness exponent: strong competitors pull ahead
    # while apply_floor below still guarantees everyone a minimum win chance.
    base_ticket_pool = {
        houseguest_id: float(score) ** COMPETITION_SKILL_EXPONENT for houseguest_id, score in raw_scores
    }
    floored_ticket_pool = apply_floor(
        base_ticket_pool,
        floor_percentage=minimum_floor,
        absolute_min=3.0,
    )
    floored_ticket_pool = _apply_exact_tie_break_adjustments(
        floored_ticket_pool,
        competitors,
        rng=rng,
    )
    probability_distribution = tickets_to_probability_distribution(floored_ticket_pool)
    winner_id, roll_value = resolve_outcome(probability_distribution, rng=rng)

    raw_score_by_id = {houseguest_id: score for houseguest_id, score in floored_ticket_pool.items()}
    entries: list[CompetitionEntry] = []
    for rank, (houseguest_id, probability) in enumerate(probability_distribution, start=1):
        entries.append(
            CompetitionEntry(
                houseguest_id=houseguest_id,
                raw_score=raw_score_by_id[houseguest_id],
                probability=probability,
                final_rank=rank,
            )
        )

    competition_id = _insert_competition_row(
        connection=connection,
        week_id=week_id,
        comp_type=comp_type,
        category=category,
        winner_id=winner_id,
        probability_distribution=probability_distribution,
        roll_value=roll_value,
    )
    _insert_competition_entries(connection, competition_id, entries)

    competition = Competition(
        id=competition_id,
        week_id=week_id,
        comp_type=comp_type,
        category=category,
        entries=entries,
        winner_id=winner_id,
        roll_value=roll_value,
    )
    return CompetitionResolutionResult(
        competition=competition,
        probability_distribution=probability_distribution,
        raw_scores=list(floored_ticket_pool.items()),
    )


def generate_competition_event(
    competition: Competition,
    *,
    season_id: int,
    day_number: int,
    connection: sqlite3.Connection,
    extra_data: Mapping[str, object] | None = None,
) -> Event:
    """Create and persist a COMPETITION event for one resolved competition."""
    winner_entry = competition.get_entry(competition.winner_id or -1)
    winner_id = competition.winner_id
    # The runner-up is the highest-probability entry that is NOT the winner.
    # Entries are sorted by descending probability, but the winner is chosen by
    # a weighted roll, so entries[0]/entries[1] are not guaranteed to differ
    # from the winner — taking entries[1] blindly can make a houseguest their
    # own runner-up ("X beats X"). Skip the winner explicitly instead.
    runner_up_entry = next(
        (entry for entry in competition.entries if entry.houseguest_id != winner_id),
        None,
    )

    event_data = {
        "competition_id": competition.id,
        "comp_type": competition.comp_type.value,
        "category": competition.category.value,
        "winner_id": competition.winner_id,
        "winner_probability": winner_entry.probability if winner_entry is not None else None,
        "runner_up_id": runner_up_entry.houseguest_id if runner_up_entry is not None else None,
        "runner_up_probability": runner_up_entry.probability if runner_up_entry is not None else None,
        "roll_value": competition.roll_value,
        "entries": [
            {
                "houseguest_id": entry.houseguest_id,
                "raw_score": entry.raw_score,
                "probability": entry.probability,
                "final_rank": entry.final_rank,
            }
            for entry in competition.entries
        ],
    }
    event_data.update(extra_data or {})
    # Resolve the winner's display name so stored descriptions never leak a raw
    # "HG <id>" token (which previously got interpolated verbatim into diary-room
    # confessional templates). Fall back gracefully if the row is missing.
    winner_name: str | None = None
    if winner_id is not None:
        name_row = connection.execute(
            "SELECT name FROM houseguests WHERE id = ?;",
            (winner_id,),
        ).fetchone()
        if name_row is not None and name_row["name"] is not None:
            winner_name = str(name_row["name"])
    # Build the description with the resolved name and no trailing fragment, so
    # it embeds cleanly into downstream confessional templates.
    if winner_name is not None:
        description = (
            f"{competition.comp_type.value.upper()} {competition.category.value} "
            f"competition won by {winner_name}"
        )
    else:
        description = (
            f"{competition.comp_type.value.upper()} {competition.category.value} "
            f"competition resolved"
        )
    involved_ids = [entry.houseguest_id for entry in competition.entries]
    event_id = insert_event(
        connection=connection,
        season_id=season_id,
        week_id=competition.week_id,
        day_number=day_number,
        event_type=EventType.COMPETITION.value,
        description=description,
        involved_houseguests_json=json.dumps(involved_ids),
        data_json=json.dumps(event_data),
    )
    return Event(
        id=event_id,
        season_id=season_id,
        week_id=competition.week_id,
        day_number=day_number,
        event_type=EventType.COMPETITION,
        description=description,
        involved_houseguests=involved_ids,
        data=event_data,
    )


__all__ = [
    "CompetitionResolutionResult",
    "MINIMUM_COMPETITION_FLOOR",
    "generate_competition_event",
    "get_eligible_competitors",
    "resolve_competition",
    "select_competition_category",
]
