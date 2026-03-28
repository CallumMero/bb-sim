"""Jury respect/bitterness evolution and finale ticket building."""

from __future__ import annotations

from collections import defaultdict
import sqlite3
from typing import Sequence

from backend.app.engine.ticket_calculations import apply_floor, tickets_to_probability_distribution
from backend.app.models.attributes import AttributeName
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import Relationship, RelationshipNetwork

JURY_RESPECT_MIN: float = 0.0
JURY_RESPECT_MAX: float = 100.0
JURY_BITTERNESS_MIN: float = 0.0
JURY_BITTERNESS_MAX: float = 100.0


def _clamp(value: float, minimum: float, maximum: float) -> float:
    """Clamp one float value to the provided bounds."""
    return max(minimum, min(maximum, float(value)))


def _normalize_relationship_scale(value: float) -> float:
    """Map relationship values from -100..100 to 0..100."""
    return _clamp((value + 100.0) / 2.0, 0.0, 100.0)


def _as_network(relationships: RelationshipNetwork | Sequence[Relationship]) -> RelationshipNetwork:
    """Coerce relationship input into RelationshipNetwork form."""
    if isinstance(relationships, RelationshipNetwork):
        return relationships
    return RelationshipNetwork(relationships=list(relationships))


def _relationship_between(
    network: RelationshipNetwork,
    source_id: int,
    target_id: int,
) -> Relationship | None:
    """Return directed relationship row when available."""
    return network.get_relationship(source_id, target_id)


def _comp_record_score(comp_wins: dict[int, int], finalist_id: int) -> float:
    """Convert competition wins to a normalized respect signal."""
    return _clamp(float(comp_wins.get(finalist_id, 0)) * 3.0, 0.0, 100.0)


def _speech_quality(finalist: Houseguest) -> float:
    """Approximate finale speech quality using social/composure attributes."""
    persuasion = finalist.attributes.get(AttributeName.PERSUASION).effective_value
    charisma = finalist.attributes.get(AttributeName.CHARISMA).effective_value
    return _clamp((persuasion * 0.65) + (charisma * 0.35), 0.0, 100.0)


def _load_comp_wins_by_houseguest(
    connection: sqlite3.Connection,
    *,
    season_id: int,
    through_week: int | None = None,
) -> dict[int, int]:
    """Load competition win counts for one season (optionally up to week N)."""
    if through_week is None:
        rows = connection.execute(
            """
            SELECT c.winner_id, COUNT(*) AS wins
            FROM competitions c
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ? AND c.winner_id IS NOT NULL
            GROUP BY c.winner_id;
            """,
            (season_id,),
        ).fetchall()
    else:
        rows = connection.execute(
            """
            SELECT c.winner_id, COUNT(*) AS wins
            FROM competitions c
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ?
              AND w.week_number <= ?
              AND c.winner_id IS NOT NULL
            GROUP BY c.winner_id;
            """,
            (season_id, through_week),
        ).fetchall()
    return {int(row["winner_id"]): int(row["wins"]) for row in rows}


def _upsert_jury_pair(
    connection: sqlite3.Connection,
    *,
    season_id: int,
    juror_id: int,
    finalist_id: int,
    respect: float,
    bitterness: float,
    week_number: int,
) -> None:
    """Upsert one juror->finalist respect/bitterness pair."""
    connection.execute(
        """
        INSERT INTO jury_respect (season_id, juror_id, finalist_id, respect, last_updated_week)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(season_id, juror_id, finalist_id)
        DO UPDATE SET respect = excluded.respect, last_updated_week = excluded.last_updated_week;
        """,
        (season_id, juror_id, finalist_id, respect, week_number),
    )
    connection.execute(
        """
        INSERT INTO jury_bitterness (season_id, juror_id, finalist_id, bitterness, last_updated_week)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(season_id, juror_id, finalist_id)
        DO UPDATE SET bitterness = excluded.bitterness, last_updated_week = excluded.last_updated_week;
        """,
        (season_id, juror_id, finalist_id, bitterness, week_number),
    )


def initialize_jury_perception(
    jurors: Sequence[Houseguest],
    finalists: Sequence[Houseguest],
    *,
    season_id: int,
    week_number: int,
    relationships: RelationshipNetwork | Sequence[Relationship],
    comp_wins: dict[int, int],
    connection: sqlite3.Connection,
) -> int:
    """Initialize missing juror->finalist perception rows using current social context."""
    network = _as_network(relationships)
    inserted = 0
    for juror in jurors:
        juror_empathy = juror.attributes.get(AttributeName.EMPATHY).effective_value
        for finalist in finalists:
            if juror.id == finalist.id:
                continue

            existing = connection.execute(
                """
                SELECT 1
                FROM jury_respect
                WHERE season_id = ? AND juror_id = ? AND finalist_id = ?;
                """,
                (season_id, juror.id, finalist.id),
            ).fetchone()
            if existing is not None:
                continue

            relationship = _relationship_between(network, juror.id, finalist.id)
            affinity = _normalize_relationship_scale(relationship.personal_affinity) if relationship is not None else 50.0
            trust = _normalize_relationship_scale(relationship.trust) if relationship is not None else 50.0
            strategic = (
                _normalize_relationship_scale(relationship.strategic_assessment) if relationship is not None else 50.0
            )
            finalist_ga = finalist.attributes.get(AttributeName.GAME_AWARENESS).effective_value
            smart_move_bonus = 0.0
            if strategic > 50.0:
                smart_move_bonus = 5.0 + (((strategic - 50.0) / 50.0) * 10.0)
            respect = _clamp(
                30.0
                + (finalist_ga / 5.0)
                + _comp_record_score(comp_wins, finalist.id)
                + smart_move_bonus,
                JURY_RESPECT_MIN,
                JURY_RESPECT_MAX,
            )

            if affinity < 40.0:
                bitterness_base = 50.0 + (((40.0 - affinity) / 40.0) * 20.0)
            else:
                bitterness_base = 10.0 + (((100.0 - affinity) / 60.0) * 15.0)
            if relationship is not None and relationship.personal_affinity < -30.0:
                bitterness_base += 15.0
            bitterness = _clamp(
                bitterness_base - (juror_empathy * 0.08) - (trust * 0.05),
                JURY_BITTERNESS_MIN,
                JURY_BITTERNESS_MAX,
            )
            _upsert_jury_pair(
                connection,
                season_id=season_id,
                juror_id=juror.id,
                finalist_id=finalist.id,
                respect=respect,
                bitterness=bitterness,
                week_number=week_number,
            )
            inserted += 1
    return inserted


def apply_personality_decay(
    *,
    juror: Houseguest,
    respect: float,
    bitterness: float,
) -> tuple[float, float]:
    """Apply personality-driven decay/reversion for one juror perception pair."""
    empathy = juror.attributes.get(AttributeName.EMPATHY).effective_value
    composure = juror.attributes.get(AttributeName.COMPOSURE).effective_value
    perceptiveness = juror.attributes.get(AttributeName.PERCEPTIVENESS).effective_value

    if empathy > 65.0:
        bitterness_decay_points = 5.0 + (((empathy - 65.0) / 35.0) * 3.0)
    elif empathy < 35.0:
        bitterness_decay_points = 1.0 + (((35.0 - empathy) / 35.0) * 2.0)
    else:
        bitterness_decay_points = 3.0 + (((empathy - 35.0) / 30.0) * 2.0)

    if composure > 65.0:
        bitterness_decay_points += 1.0
    elif composure < 35.0:
        bitterness_decay_points -= 1.0
    bitterness_decay_points = max(0.0, bitterness_decay_points)
    decayed_bitterness = max(0.0, bitterness - bitterness_decay_points)

    respect_reversion_points = 2.0 + ((perceptiveness / 100.0) * 3.0)
    if respect > 50.0:
        decayed_respect = max(50.0, respect - respect_reversion_points)
    else:
        decayed_respect = min(50.0, respect + respect_reversion_points)
    return decayed_respect, decayed_bitterness


def evolve_jury_perception_week(
    houseguests: Sequence[Houseguest],
    *,
    season_id: int,
    week_id: int,
    week_number: int,
    relationships: RelationshipNetwork | Sequence[Relationship],
    connection: sqlite3.Connection,
    rng,
) -> dict[int, dict[str, float | int]]:
    """Evolve juror respect/bitterness for active targets during one week."""
    del rng  # Deterministic evolution for stable replay.
    jurors = [houseguest for houseguest in houseguests if houseguest.status == HouseguestStatus.JURY]
    finalists = [houseguest for houseguest in houseguests if houseguest.status == HouseguestStatus.ACTIVE]
    if not jurors or not finalists:
        return {}

    network = _as_network(relationships)
    comp_wins = _load_comp_wins_by_houseguest(connection, season_id=season_id, through_week=week_number)
    initialize_jury_perception(
        jurors,
        finalists,
        season_id=season_id,
        week_number=week_number,
        relationships=network,
        comp_wins=comp_wins,
        connection=connection,
    )

    week_row = connection.execute(
        """
        SELECT hoh_id, veto_winner_id, nominee_1_id, nominee_2_id, replacement_nominee_id, evicted_id
        FROM weeks
        WHERE id = ?;
        """,
        (week_id,),
    ).fetchone()
    hoh_id = int(week_row["hoh_id"]) if week_row is not None and week_row["hoh_id"] is not None else None
    veto_winner_id = (
        int(week_row["veto_winner_id"]) if week_row is not None and week_row["veto_winner_id"] is not None else None
    )
    nominee_ids = {
        int(value)
        for value in (
            week_row["nominee_1_id"] if week_row is not None else None,
            week_row["nominee_2_id"] if week_row is not None else None,
            week_row["replacement_nominee_id"] if week_row is not None else None,
        )
        if value is not None
    }
    evicted_id = int(week_row["evicted_id"]) if week_row is not None and week_row["evicted_id"] is not None else None

    respect_matrix: dict[tuple[int, int], float] = {}
    bitterness_matrix: dict[tuple[int, int], float] = {}
    for juror in jurors:
        for finalist in finalists:
            if juror.id == finalist.id:
                continue
            row = connection.execute(
                """
                SELECT r.respect, b.bitterness
                FROM jury_respect r
                INNER JOIN jury_bitterness b
                    ON b.season_id = r.season_id
                   AND b.juror_id = r.juror_id
                   AND b.finalist_id = r.finalist_id
                WHERE r.season_id = ? AND r.juror_id = ? AND r.finalist_id = ?;
                """,
                (season_id, juror.id, finalist.id),
            ).fetchone()
            if row is None:
                continue
            respect_matrix[(juror.id, finalist.id)] = float(row["respect"])
            bitterness_matrix[(juror.id, finalist.id)] = float(row["bitterness"])

    average_respect_by_finalist: dict[int, float] = defaultdict(float)
    average_bitterness_by_finalist: dict[int, float] = defaultdict(float)
    count_by_finalist: dict[int, int] = defaultdict(int)
    for (_, finalist_id) in respect_matrix:
        count_by_finalist[finalist_id] += 1
    for finalist in finalists:
        count = count_by_finalist.get(finalist.id, 0)
        if count > 0:
            key_sum_respect = sum(
                value for (juror_id, finalist_id), value in respect_matrix.items() if finalist_id == finalist.id
            )
            key_sum_bitterness = sum(
                value for (juror_id, finalist_id), value in bitterness_matrix.items() if finalist_id == finalist.id
            )
            average_respect_by_finalist[finalist.id] = key_sum_respect / count
            average_bitterness_by_finalist[finalist.id] = key_sum_bitterness / count

    summary: dict[int, dict[str, float | int]] = {}
    for juror in jurors:
        juror_game_awareness = juror.attributes.get(AttributeName.GAME_AWARENESS).effective_value
        juror_perceptiveness = juror.attributes.get(AttributeName.PERCEPTIVENESS).effective_value
        groupthink_pull = 0.03 + (((juror_game_awareness * 0.50) + (juror_perceptiveness * 0.50)) / 100.0) * 0.07

        pair_count = 0
        total_abs_delta = 0.0
        for finalist in finalists:
            if juror.id == finalist.id:
                continue
            key = (juror.id, finalist.id)
            if key not in respect_matrix or key not in bitterness_matrix:
                continue

            respect = respect_matrix[key]
            bitterness = bitterness_matrix[key]
            respect, bitterness = apply_personality_decay(juror=juror, respect=respect, bitterness=bitterness)

            # Groupthink nudges jurors toward table-average sentiment for each finalist.
            average_respect = average_respect_by_finalist.get(finalist.id, respect)
            average_bitterness = average_bitterness_by_finalist.get(finalist.id, bitterness)
            respect = respect + ((average_respect - respect) * groupthink_pull)
            bitterness = bitterness + ((average_bitterness - bitterness) * groupthink_pull)

            # Weekly visible-gameplay updates.
            if hoh_id is not None and finalist.id == hoh_id:
                respect += 1.5
                if evicted_id is not None:
                    juror_to_evicted = _relationship_between(network, juror.id, evicted_id)
                    if juror_to_evicted is not None:
                        affinity_to_evicted = _normalize_relationship_scale(juror_to_evicted.personal_affinity)
                        bitterness += 1.0 if affinity_to_evicted >= 60.0 else 0.4
            if veto_winner_id is not None and finalist.id == veto_winner_id:
                respect += 1.0
            if finalist.id in nominee_ids:
                respect += 0.4
                bitterness += 0.2

            clamped_respect = _clamp(respect, JURY_RESPECT_MIN, JURY_RESPECT_MAX)
            clamped_bitterness = _clamp(bitterness, JURY_BITTERNESS_MIN, JURY_BITTERNESS_MAX)
            total_abs_delta += abs(clamped_respect - respect_matrix[key]) + abs(clamped_bitterness - bitterness_matrix[key])
            pair_count += 1
            _upsert_jury_pair(
                connection,
                season_id=season_id,
                juror_id=juror.id,
                finalist_id=finalist.id,
                respect=clamped_respect,
                bitterness=clamped_bitterness,
                week_number=week_number,
            )

        summary[juror.id] = {"pairs_updated": pair_count, "total_abs_delta": total_abs_delta}

    return summary


def _load_juror_pair_values(
    connection: sqlite3.Connection,
    *,
    season_id: int,
    juror_id: int,
    finalist_id: int,
) -> tuple[float, float]:
    """Load one juror->finalist respect/bitterness pair."""
    row = connection.execute(
        """
        SELECT r.respect, b.bitterness
        FROM jury_respect r
        INNER JOIN jury_bitterness b
            ON b.season_id = r.season_id
           AND b.juror_id = r.juror_id
           AND b.finalist_id = r.finalist_id
        WHERE r.season_id = ? AND r.juror_id = ? AND r.finalist_id = ?;
        """,
        (season_id, juror_id, finalist_id),
    ).fetchone()
    if row is None:
        return 50.0, 35.0
    return float(row["respect"]), float(row["bitterness"])


def build_jury_vote_tickets(
    juror: Houseguest,
    finalists: Sequence[Houseguest],
    *,
    season_id: int,
    week_number: int,
    relationships: RelationshipNetwork | Sequence[Relationship],
    comp_wins: dict[int, int],
    connection: sqlite3.Connection,
) -> tuple[list[tuple[int, float]], dict[int, dict[str, float]]]:
    """Build ticket-derived jury vote distribution for one juror over finalists."""
    network = _as_network(relationships)
    initialize_jury_perception(
        [juror],
        finalists,
        season_id=season_id,
        week_number=week_number,
        relationships=network,
        comp_wins=comp_wins,
        connection=connection,
    )

    ticket_pool: dict[int, float] = {}
    factor_debug: dict[int, dict[str, float]] = {}
    for finalist in finalists:
        respect, bitterness = _load_juror_pair_values(
            connection,
            season_id=season_id,
            juror_id=juror.id,
            finalist_id=finalist.id,
        )
        relationship = _relationship_between(network, juror.id, finalist.id)
        if relationship is None:
            emotional_bond = 50.0
            decayed_pa = 0.0
        else:
            emotional_bond = (
                _normalize_relationship_scale(relationship.personal_affinity)
                + _normalize_relationship_scale(relationship.trust)
            ) / 2.0
            decayed_pa = relationship.personal_affinity * 0.70

        speech_quality = _speech_quality(finalist)
        juror_perceptiveness = juror.attributes.get(AttributeName.PERCEPTIVENESS).effective_value
        speech_delta = speech_quality - juror_perceptiveness
        if speech_delta >= 15.0:
            speech_multiplier = 1.10 + (min(1.0, (speech_delta - 15.0) / 35.0) * 0.20)
        elif speech_delta <= -15.0:
            speech_multiplier = 0.95 - (min(1.0, (-speech_delta - 15.0) / 35.0) * 0.10)
        else:
            speech_multiplier = 1.0 + (speech_delta / 300.0)

        factors = {
            "gameplay_respect": respect,
            "resentment_inverse": 100.0 - bitterness,
            "emotional_bond": emotional_bond,
            "decayed_pa": decayed_pa,
            "speech_quality": speech_quality,
            "speech_multiplier": speech_multiplier,
        }
        tickets = 50.0
        tickets *= 1.0 + (respect / 60.0)
        tickets *= max(0.05, 1.0 - (bitterness / 140.0))
        tickets *= 1.0 + (decayed_pa / 200.0)
        tickets *= speech_multiplier
        ticket_pool[finalist.id] = max(1.0, tickets)
        factor_debug[finalist.id] = factors

    floored = apply_floor(ticket_pool, floor_percentage=0.02, absolute_min=3.0)
    distribution = tickets_to_probability_distribution(floored)
    return distribution, factor_debug


__all__ = [
    "apply_personality_decay",
    "build_jury_vote_tickets",
    "evolve_jury_perception_week",
    "initialize_jury_perception",
]
