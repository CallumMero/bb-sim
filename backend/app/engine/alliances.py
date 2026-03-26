"""Alliance formation and management engine."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import json
from random import Random
import sqlite3
from typing import Mapping, Sequence

from backend.app.models.alliance import Alliance, AllianceStatus
from backend.app.models.attributes import AttributeName
from backend.app.models.event import EventType
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.app.engine.probability import CONTEXT_WEIGHTS
from backend.db.queries import insert_event

DEFAULT_TRUST_THRESHOLD: float = 30.0
DEFAULT_MIN_FORMATION_PROBABILITY: float = 0.02


@dataclass(frozen=True)
class AllianceFormationAttempt:
    """Probability roll details for one alliance candidate group."""

    member_ids: tuple[int, ...]
    probability: float
    roll_value: float
    formed_alliance_id: int | None


@dataclass(frozen=True)
class SecrecyCheckResult:
    """Exposure check details for one alliance."""

    exposure_probability: float
    roll_value: float
    exposed: bool


@dataclass(frozen=True)
class FractureCheckResult:
    """Fracture roll details for one alliance."""

    fracture_probability: float
    roll_value: float
    fractured: bool
    wavering_member_ids: tuple[int, ...]
    betrayal_probability_bonus: float


def _clamp_probability(value: float) -> float:
    """Clamp probability values to the [0, 1] range."""
    return max(0.0, min(1.0, value))


def _normalize_pair_ids(a_id: int, b_id: int) -> tuple[int, int]:
    """Return ordered pair ids for symmetric lookups."""
    return (a_id, b_id) if a_id < b_id else (b_id, a_id)


def _normalize_relationship_scale(value: float) -> float:
    """Map -100..100 relationship values to 0..100 scoring inputs."""
    return max(0.0, min(100.0, (value + 100.0) / 2.0))


def _find_houseguest(houseguests: Sequence[Houseguest], houseguest_id: int) -> Houseguest:
    """Return one houseguest by id or raise when absent."""
    for houseguest in houseguests:
        if houseguest.id == houseguest_id:
            return houseguest
    raise ValueError(f"Houseguest id {houseguest_id} was not found.")


def _as_network(relationships: RelationshipNetwork | Sequence[Relationship]) -> RelationshipNetwork:
    """Coerce relationship input into a RelationshipNetwork."""
    if isinstance(relationships, RelationshipNetwork):
        return relationships
    return RelationshipNetwork(relationships=list(relationships))


def _relationship_between(
    network: RelationshipNetwork,
    source_id: int,
    target_id: int,
) -> Relationship:
    """Return one directed relationship or raise when missing."""
    relationship = network.get_relationship(source_id, target_id)
    if relationship is None:
        raise ValueError(f"Missing relationship {source_id}->{target_id}.")
    return relationship


def _mutual_trust_values(
    member_ids: Sequence[int],
    network: RelationshipNetwork,
) -> list[float]:
    """Return mutual trust values for all unordered pairs in a group."""
    values: list[float] = []
    for a_id, b_id in combinations(member_ids, 2):
        trust_a_to_b = _relationship_between(network, a_id, b_id).trust
        trust_b_to_a = _relationship_between(network, b_id, a_id).trust
        values.append((trust_a_to_b + trust_b_to_a) / 2.0)
    return values


def _average(values: Sequence[float]) -> float:
    """Return arithmetic mean for a non-empty value list."""
    if not values:
        raise ValueError("Cannot average an empty sequence.")
    return sum(values) / len(values)


def _all_pairs_meet_trust_threshold(
    member_ids: Sequence[int],
    network: RelationshipNetwork,
    threshold: float,
) -> bool:
    """Return True only when every mutual-trust pair exceeds threshold."""
    for mutual_trust in _mutual_trust_values(member_ids, network):
        if mutual_trust <= threshold:
            return False
    return True


def _has_required_game_awareness(
    member_ids: Sequence[int],
    houseguests: Sequence[Houseguest],
    threshold: float = 55.0,
) -> bool:
    """Return True when at least one member has game_awareness above threshold."""
    for member_id in member_ids:
        houseguest = _find_houseguest(houseguests, member_id)
        game_awareness = houseguest.attributes.get(AttributeName.GAME_AWARENESS).effective_value
        if game_awareness > threshold:
            return True
    return False


def _lookup_similarity_bonus(
    a_id: int,
    b_id: int,
    similarity_bonuses: Mapping[tuple[int, int], float] | None,
    connection: sqlite3.Connection | None,
) -> float:
    """Return similarity bonus for a pair from map or database."""
    ordered_pair = _normalize_pair_ids(a_id, b_id)
    if similarity_bonuses is not None:
        return float(similarity_bonuses.get(ordered_pair, 0.0))

    if connection is None:
        return 0.0

    row = connection.execute(
        """
        SELECT total_bonus
        FROM similarity_bonuses
        WHERE houseguest_a_id = ? AND houseguest_b_id = ?;
        """,
        ordered_pair,
    ).fetchone()
    if row is None:
        return 0.0
    return float(row["total_bonus"])


def _calculate_formation_probability(
    member_ids: Sequence[int],
    houseguests: Sequence[Houseguest],
    network: RelationshipNetwork,
    similarity_bonuses: Mapping[tuple[int, int], float] | None,
    connection: sqlite3.Connection | None,
) -> float:
    """Calculate alliance formation probability from roadmap weights."""
    weights = CONTEXT_WEIGHTS["alliance_formation"]
    mutual_trust_values = _mutual_trust_values(member_ids, network)
    avg_mutual_trust = _average(mutual_trust_values)
    mutual_trust_score = _normalize_relationship_scale(avg_mutual_trust)

    charisma_values: list[float] = []
    game_awareness_values: list[float] = []
    empathy_values: list[float] = []
    for member_id in member_ids:
        houseguest = _find_houseguest(houseguests, member_id)
        charisma_values.append(houseguest.attributes.get(AttributeName.CHARISMA).effective_value)
        game_awareness_values.append(houseguest.attributes.get(AttributeName.GAME_AWARENESS).effective_value)
        empathy_values.append(houseguest.attributes.get(AttributeName.EMPATHY).effective_value)

    similarity_values: list[float] = []
    for a_id, b_id in combinations(member_ids, 2):
        similarity_values.append(_lookup_similarity_bonus(a_id, b_id, similarity_bonuses, connection))
    avg_similarity_bonus = _average(similarity_values) if similarity_values else 0.0
    similarity_score = min(100.0, (avg_similarity_bonus / 0.45) * 100.0)

    raw_score = (
        mutual_trust_score * float(weights["mutual_trust"])
        + _average(charisma_values) * float(weights[AttributeName.CHARISMA])
        + _average(game_awareness_values) * float(weights[AttributeName.GAME_AWARENESS])
        + _average(empathy_values) * float(weights[AttributeName.EMPATHY])
        + similarity_score * float(weights["similarity_bonus"])
    )
    return max(DEFAULT_MIN_FORMATION_PROBABILITY, _clamp_probability(raw_score / 100.0))


def _generate_alliance_name(member_ids: Sequence[int], rng: Random) -> str:
    """Generate a deterministic-feeling alliance name."""
    adjectives = ("Iron", "Midnight", "Silent", "Velvet", "Cobalt", "Crimson", "Arc", "Prime")
    nouns = ("Pact", "Circle", "Collective", "Coalition", "Shield", "Orbit", "Syndicate", "Axis")
    return f"{rng.choice(adjectives)} {rng.choice(nouns)} {len(member_ids)}"


def _insert_alliance_row(
    connection: sqlite3.Connection,
    season_id: int,
    name: str,
    formation_week: int,
    strength: float,
    secrecy: float,
) -> int:
    """Insert an alliance and return its id."""
    cursor = connection.execute(
        """
        INSERT INTO alliances (season_id, name, formation_week, strength, secrecy, status, dissolved_week)
        VALUES (?, ?, ?, ?, ?, ?, NULL);
        """,
        (season_id, name, formation_week, strength, secrecy, AllianceStatus.ACTIVE.value),
    )
    return int(cursor.lastrowid)


def _insert_alliance_members(
    connection: sqlite3.Connection,
    alliance_id: int,
    member_ids: Sequence[int],
    joined_week: int,
) -> None:
    """Insert alliance member rows for one alliance."""
    for index, member_id in enumerate(member_ids):
        role = "leader" if index == 0 else "member"
        connection.execute(
            """
            INSERT INTO alliance_members (alliance_id, houseguest_id, joined_week, left_week, role)
            VALUES (?, ?, ?, NULL, ?);
            """,
            (alliance_id, member_id, joined_week, role),
        )


def _average_mutual_trust_strength(
    member_ids: Sequence[int],
    relationships: RelationshipNetwork | Sequence[Relationship],
) -> float:
    """Return alliance strength as average mutual trust across members."""
    network = _as_network(relationships)
    values = _mutual_trust_values(member_ids, network)
    return _average(values) if values else 0.0


def _minimum_member_deceptiveness(member_ids: Sequence[int], houseguests: Sequence[Houseguest]) -> float:
    """Return minimum deceptiveness among alliance members."""
    deceptiveness_values = [
        _find_houseguest(houseguests, member_id).attributes.get(AttributeName.DECEPTIVENESS).effective_value
        for member_id in member_ids
    ]
    return min(deceptiveness_values)


def form_alliance(
    member_ids: Sequence[int],
    season_id: int,
    week_number: int,
    *,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    connection: sqlite3.Connection,
    rng: Random | None = None,
    day_number: int = 1,
) -> Alliance:
    """
    Create and persist an alliance with members, strength, secrecy, and event log.
    """
    if len(member_ids) < 2:
        raise ValueError("Alliances require at least two members.")

    random_generator = rng or Random()
    ordered_member_ids = sorted(set(int(member_id) for member_id in member_ids))
    if len(ordered_member_ids) != len(member_ids):
        raise ValueError("member_ids must be unique.")

    strength = _average_mutual_trust_strength(ordered_member_ids, relationships)
    secrecy = _minimum_member_deceptiveness(ordered_member_ids, houseguests)
    name = _generate_alliance_name(ordered_member_ids, random_generator)

    alliance_id = _insert_alliance_row(
        connection=connection,
        season_id=season_id,
        name=name,
        formation_week=week_number,
        strength=strength,
        secrecy=secrecy,
    )
    _insert_alliance_members(connection, alliance_id, ordered_member_ids, week_number)

    insert_event(
        connection=connection,
        season_id=season_id,
        week_id=None,
        day_number=day_number,
        event_type=EventType.ALLIANCE_FORMED.value,
        description=f"Alliance formed: {name}",
        involved_houseguests_json=json.dumps(ordered_member_ids),
        data_json=json.dumps(
            {
                "alliance_id": alliance_id,
                "member_ids": ordered_member_ids,
                "strength": strength,
                "secrecy": secrecy,
            }
        ),
    )

    return Alliance(
        id=alliance_id,
        season_id=season_id,
        name=name,
        formation_week=week_number,
        member_ids=ordered_member_ids,
        strength=strength,
        secrecy=secrecy,
        status=AllianceStatus.ACTIVE,
    )


def check_alliance_formation_probability(
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    similarity_bonuses: Mapping[tuple[int, int], float] | None = None,
    *,
    connection: sqlite3.Connection | None = None,
    season_id: int | None = None,
    week_number: int = 1,
    rng: Random | None = None,
    trust_threshold: float = DEFAULT_TRUST_THRESHOLD,
) -> list[AllianceFormationAttempt]:
    """
    Evaluate eligible 2-5 member groups and run formation probability rolls.
    """
    if connection is None:
        raise ValueError("connection is required for alliance formation checks.")
    if season_id is None:
        if not houseguests:
            raise ValueError("season_id is required when houseguests is empty.")
        season_id = houseguests[0].season_id

    random_generator = rng or Random()
    network = _as_network(relationships)
    attempts: list[AllianceFormationAttempt] = []

    candidate_member_ids = sorted(houseguest.id for houseguest in houseguests)
    max_group_size = min(5, len(candidate_member_ids))
    for group_size in range(2, max_group_size + 1):
        for member_group in combinations(candidate_member_ids, group_size):
            if not _all_pairs_meet_trust_threshold(member_group, network, trust_threshold):
                continue
            if not _has_required_game_awareness(member_group, houseguests):
                continue

            probability = _calculate_formation_probability(
                member_group,
                houseguests,
                network,
                similarity_bonuses,
                connection,
            )
            roll_value = random_generator.random()
            formed_alliance_id: int | None = None
            if roll_value <= probability:
                formed_alliance = form_alliance(
                    member_ids=member_group,
                    season_id=season_id,
                    week_number=week_number,
                    houseguests=houseguests,
                    relationships=network,
                    connection=connection,
                    rng=random_generator,
                )
                formed_alliance_id = formed_alliance.id

            attempts.append(
                AllianceFormationAttempt(
                    member_ids=tuple(member_group),
                    probability=probability,
                    roll_value=roll_value,
                    formed_alliance_id=formed_alliance_id,
                )
            )

    return attempts


def update_alliance_strength(
    alliance: Alliance,
    relationships: RelationshipNetwork | Sequence[Relationship],
) -> float:
    """Recalculate and return alliance strength from trust + strategic scores."""
    network = _as_network(relationships)
    member_ids = alliance.member_ids
    if len(member_ids) < 2:
        alliance.strength = 0.0
        return alliance.strength

    pair_scores: list[float] = []
    for a_id, b_id in combinations(member_ids, 2):
        rel_a_to_b = _relationship_between(network, a_id, b_id)
        rel_b_to_a = _relationship_between(network, b_id, a_id)
        trust_component = (rel_a_to_b.trust + rel_b_to_a.trust) / 2.0
        strategic_component = (rel_a_to_b.strategic_assessment + rel_b_to_a.strategic_assessment) / 2.0
        pair_scores.append((trust_component + strategic_component) / 2.0)

    alliance.strength = _average(pair_scores)
    return alliance.strength


def check_secrecy(
    alliance: Alliance,
    all_houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    *,
    connection: sqlite3.Connection | None = None,
    rng: Random | None = None,
    day_number: int = 1,
) -> SecrecyCheckResult:
    """
    Run alliance discovery probability check and update state if exposed.
    """
    random_generator = rng or Random()
    member_ids = alliance.member_ids
    min_member_deceptiveness = _minimum_member_deceptiveness(member_ids, all_houseguests)
    avg_house_perceptiveness = _average(
        [houseguest.attributes.get(AttributeName.PERCEPTIVENESS).effective_value for houseguest in all_houseguests]
    )

    exposure_probability = _clamp_probability(
        (1.0 - (min_member_deceptiveness / 100.0)) * (avg_house_perceptiveness / 100.0)
    )
    roll_value = random_generator.random()
    exposed = roll_value <= exposure_probability

    if exposed:
        alliance.secrecy = 0.0
        if connection is not None:
            connection.execute(
                """
                UPDATE alliances
                SET secrecy = 0
                WHERE id = ?;
                """,
                (alliance.id,),
            )
            insert_event(
                connection=connection,
                season_id=alliance.season_id,
                week_id=None,
                day_number=day_number,
                event_type="alliance_exposed",
                description=f"Alliance exposed: {alliance.name}",
                involved_houseguests_json=json.dumps(member_ids),
                data_json=json.dumps(
                    {"alliance_id": alliance.id, "exposure_probability": exposure_probability, "roll_value": roll_value}
                ),
            )

    return SecrecyCheckResult(
        exposure_probability=exposure_probability,
        roll_value=roll_value,
        exposed=exposed,
    )


def check_fracture(
    alliance: Alliance,
    relationships: RelationshipNetwork | Sequence[Relationship],
    *,
    rng: Random | None = None,
    trust_threshold: float = 20.0,
) -> FractureCheckResult:
    """
    Check for internal fracture and return wavering-member outcome.
    """
    random_generator = rng or Random()
    network = _as_network(relationships)
    lowest_trust = 100.0
    wavering_member_id: int | None = None

    for source_id, target_id in combinations(alliance.member_ids, 2):
        rel_source_target = _relationship_between(network, source_id, target_id).trust
        rel_target_source = _relationship_between(network, target_id, source_id).trust
        for candidate_trust, candidate_member_id in (
            (rel_source_target, source_id),
            (rel_target_source, target_id),
        ):
            if candidate_trust < lowest_trust:
                lowest_trust = candidate_trust
                wavering_member_id = candidate_member_id

    if wavering_member_id is None or lowest_trust >= trust_threshold:
        return FractureCheckResult(
            fracture_probability=0.0,
            roll_value=1.0,
            fractured=False,
            wavering_member_ids=(),
            betrayal_probability_bonus=0.0,
        )

    fracture_probability = _clamp_probability(0.10 + ((trust_threshold - lowest_trust) / 100.0))
    roll_value = random_generator.random()
    fractured = roll_value <= fracture_probability
    wavering_members = (wavering_member_id,) if fractured else ()
    betrayal_bonus = 0.15 if fractured else 0.0

    return FractureCheckResult(
        fracture_probability=fracture_probability,
        roll_value=roll_value,
        fractured=fractured,
        wavering_member_ids=wavering_members,
        betrayal_probability_bonus=betrayal_bonus,
    )


def dissolve_alliance(
    alliance_id: int,
    week_number: int,
    *,
    connection: sqlite3.Connection,
    day_number: int = 1,
) -> bool:
    """
    Mark an alliance dissolved, set dissolved_week, and emit event log.
    """
    row = connection.execute(
        "SELECT id, season_id, name FROM alliances WHERE id = ?;",
        (alliance_id,),
    ).fetchone()
    if row is None:
        return False

    connection.execute(
        """
        UPDATE alliances
        SET status = ?, dissolved_week = ?
        WHERE id = ?;
        """,
        (AllianceStatus.DISSOLVED.value, week_number, alliance_id),
    )

    member_rows = connection.execute(
        "SELECT houseguest_id FROM alliance_members WHERE alliance_id = ? ORDER BY houseguest_id ASC;",
        (alliance_id,),
    ).fetchall()
    member_ids = [int(member_row["houseguest_id"]) for member_row in member_rows]

    insert_event(
        connection=connection,
        season_id=int(row["season_id"]),
        week_id=None,
        day_number=day_number,
        event_type=EventType.ALLIANCE_DISSOLVED.value,
        description=f"Alliance dissolved: {row['name']}",
        involved_houseguests_json=json.dumps(member_ids),
        data_json=json.dumps({"alliance_id": alliance_id, "dissolved_week": week_number}),
    )
    return True


__all__ = [
    "AllianceFormationAttempt",
    "FractureCheckResult",
    "SecrecyCheckResult",
    "check_alliance_formation_probability",
    "check_fracture",
    "check_secrecy",
    "dissolve_alliance",
    "form_alliance",
    "update_alliance_strength",
]
