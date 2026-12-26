"""Alliance formation and management engine."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import json
from random import Random
import sqlite3
from typing import Mapping, Sequence

from backend.app.engine.alliance_integrity import (
    betrayal_bonus_for_outcome,
    calculate_alliance_integrity,
    calculate_fracture_risk,
    choose_fracture_outcome,
    select_wavering_member_ids,
)
from backend.app.models.alliance import Alliance, AllianceFractureOutcome, AllianceStatus
from backend.app.models.attributes import AttributeName
from backend.app.models.event import EventType
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.app.engine.probability import CONTEXT_WEIGHTS
from backend.app.engine.threat_heat import alliance_formation_heat_multiplier
from backend.db.queries import insert_event

DEFAULT_TRUST_THRESHOLD: float = 30.0
DEFAULT_MIN_FORMATION_PROBABILITY: float = 0.02

# Endgame pressure: once the house shrinks to this size, self-interest
# rises and shaky alliances start cracking. The pressure is dampened by
# stability so genuinely loyal alliances can still survive to the end.
ENDGAME_HOUSE_SIZE: int = 7
ENDGAME_MAX_FRACTURE_PRESSURE: float = 0.12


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
    integrity: float
    fracture_risk: float
    outcome: AllianceFractureOutcome | None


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


def _large_group_meets_trust_threshold(
    member_ids: Sequence[int],
    network: RelationshipNetwork,
    threshold: float,
) -> bool:
    """Relaxed trust gate for groups of 3 or more members.

    Requires:
    - Average mutual trust across all pairs >= threshold.
    - At least ceil(0.6 * pair_count) pairs individually above threshold.

    This lets well-connected groups form even when one edge is weaker.
    """
    import math

    trust_values = _mutual_trust_values(member_ids, network)
    if not trust_values:
        return False

    avg_trust = sum(trust_values) / len(trust_values)
    if avg_trust <= threshold:
        return False

    pairs_above = sum(1 for t in trust_values if t > threshold)
    required_above = math.ceil(0.6 * len(trust_values))
    return pairs_above >= required_above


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
    heat_values: list[float] = []
    for member_id in member_ids:
        houseguest = _find_houseguest(houseguests, member_id)
        charisma_values.append(houseguest.attributes.get(AttributeName.CHARISMA).effective_value)
        game_awareness_values.append(houseguest.attributes.get(AttributeName.GAME_AWARENESS).effective_value)
        empathy_values.append(houseguest.attributes.get(AttributeName.EMPATHY).effective_value)
        heat_values.append(float(houseguest.threat_heat))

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
    base_probability = _clamp_probability(raw_score / 100.0)
    adjusted_probability = base_probability * alliance_formation_heat_multiplier(heat_values)
    return max(DEFAULT_MIN_FORMATION_PROBABILITY, _clamp_probability(adjusted_probability))


def _generate_alliance_name(member_ids: Sequence[int], rng: Random) -> str:
    """Generate a deterministic-feeling alliance name."""
    adjectives = ("Iron", "Midnight", "Silent", "Velvet", "Cobalt", "Crimson", "Arc", "Prime")
    nouns = ("Pact", "Circle", "Collective", "Coalition", "Shield", "Orbit", "Syndicate", "Axis")
    return f"{rng.choice(adjectives)} {rng.choice(nouns)} {len(member_ids)}"


def calculate_alliance_stability(
    member_ids: Sequence[int],
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
) -> float:
    """Compute a 0-100 stability score for an alliance.

    Formula constants (tunable — behaviour is the requirement):
    - Base by size: 97 for duo, -12 per extra member (97/85/73/61/49 for 2-6).
    - Loyalty shift: average member loyalty relative to 50, scaled to +/-18.
      Plus a weakest-link penalty when the lowest loyalty is below 40:
      penalty = (40 - min_loyalty) * 0.4, up to ~16 points extra drag.
    - Trust shift: average mutual trust relative to 50, scaled to +/-15.
    - Final value is clamped to [0, 100].

    Behaviour assertions:
    - Loyal duo (loyalty=85, trust=80): >= 85.
    - 6-person mixed/low group (loyalty mix ~40, trust=40): <= 45.
    - One low-loyalty member drags an otherwise-good group down.
    """
    network = _as_network(relationships)
    size = len(member_ids)

    # --- Base component ---
    # 2 -> 97, 3 -> 85, 4 -> 73, 5 -> 61, 6 -> 49
    base = 97.0 - 12.0 * (size - 2)

    # --- Loyalty component ---
    loyalty_values = [
        _find_houseguest(houseguests, mid).attributes.get(AttributeName.LOYALTY).effective_value
        for mid in member_ids
    ]
    avg_loyalty = sum(loyalty_values) / len(loyalty_values)
    min_loyalty = min(loyalty_values)

    # Average loyalty shift: +/-18 centred on 50
    loyalty_shift = (avg_loyalty - 50.0) * (18.0 / 50.0)

    # Weakest-link drag: one disloyal member (below 40) drags the group down
    # extra, even if others are loyal.
    weakest_link_penalty = max(0.0, (40.0 - min_loyalty) * 0.4)

    # --- Trust component ---
    trust_values = _mutual_trust_values(member_ids, network)
    avg_trust = (sum(trust_values) / len(trust_values)) if trust_values else 50.0

    # Trust shift: +/-15 centred on 50
    trust_shift = (avg_trust - 50.0) * (15.0 / 50.0)

    raw = base + loyalty_shift - weakest_link_penalty + trust_shift
    return max(0.0, min(100.0, raw))


def _count_active_alliances_for_member(
    member_id: int,
    connection: sqlite3.Connection,
) -> int:
    """Return the number of active alliances the houseguest currently belongs to."""
    row = connection.execute(
        """
        SELECT COUNT(*) AS cnt
        FROM alliance_members am
        INNER JOIN alliances a ON a.id = am.alliance_id
        WHERE am.houseguest_id = ?
          AND am.left_week IS NULL
          AND a.status = 'active';
        """,
        (int(member_id),),
    ).fetchone()
    if row is None:
        return 0
    return int(row["cnt"]) if isinstance(row, sqlite3.Row) else int(row[0])


def _insert_alliance_row(
    connection: sqlite3.Connection,
    season_id: int,
    name: str,
    formation_week: int,
    strength: float,
    secrecy: float,
    integrity: float,
    fracture_risk: float,
    stability: float = 50.0,
) -> int:
    """Insert an alliance and return its id."""
    cursor = connection.execute(
        """
        INSERT INTO alliances (
            season_id,
            name,
            formation_week,
            strength,
            secrecy,
            integrity,
            fracture_risk,
            stability,
            last_fracture_week,
            last_fracture_outcome,
            status,
            dissolved_week
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, NULL);
        """,
        (
            season_id,
            name,
            formation_week,
            strength,
            secrecy,
            integrity,
            fracture_risk,
            stability,
            AllianceStatus.ACTIVE.value,
        ),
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
    week_id: int | None = None,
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

    network = _as_network(relationships)
    strength = _average_mutual_trust_strength(ordered_member_ids, network)
    secrecy = _minimum_member_deceptiveness(ordered_member_ids, houseguests)
    integrity = calculate_alliance_integrity(ordered_member_ids, network)
    fracture_risk = calculate_fracture_risk(
        integrity=integrity,
        secrecy=secrecy,
        member_count=len(ordered_member_ids),
    )
    stability = calculate_alliance_stability(ordered_member_ids, houseguests, network)
    name = _generate_alliance_name(ordered_member_ids, random_generator)

    alliance_id = _insert_alliance_row(
        connection=connection,
        season_id=season_id,
        name=name,
        formation_week=week_number,
        strength=strength,
        secrecy=secrecy,
        integrity=integrity,
        fracture_risk=fracture_risk,
        stability=stability,
    )
    _insert_alliance_members(connection, alliance_id, ordered_member_ids, week_number)

    insert_event(
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        event_type=EventType.ALLIANCE_FORMED.value,
        description=f"Alliance formed: {name}",
        involved_houseguests_json=json.dumps(ordered_member_ids),
        data_json=json.dumps(
            {
                "alliance_id": alliance_id,
                "alliance_name": name,
                "member_ids": ordered_member_ids,
                "strength": strength,
                "secrecy": secrecy,
                "integrity": integrity,
                "fracture_risk": fracture_risk,
                "stability": stability,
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
        integrity=integrity,
        fracture_risk=fracture_risk,
        stability=stability,
        status=AllianceStatus.ACTIVE,
    )


MAX_ALLIANCES_PER_PERSON: int = 3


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
    day_number: int = 1,
    week_id: int | None = None,
) -> list[AllianceFormationAttempt]:
    """
    Evaluate eligible 2-6 member groups and run formation probability rolls.

    Formation gate (Pass 1):
    - Size 2: all pairs must exceed trust_threshold (strict, unchanged).
    - Size 3+: relaxed gate — average pair trust >= threshold AND at least
      ceil(0.6 * pair_count) pairs individually above threshold.
    - Per-person cap: skip any group where any member is already in
      MAX_ALLIANCES_PER_PERSON (3) active alliances.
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

    candidate_ids = sorted(houseguest.id for houseguest in houseguests)

    def mutual_trust(a: int, b: int) -> float:
        """Average of the two directed trust values via the O(1) network."""
        rel_a = network.get_relationship(a, b)
        rel_b = network.get_relationship(b, a)
        trust_a = rel_a.trust if rel_a is not None else 0.0
        trust_b = rel_b.trust if rel_b is not None else 0.0
        return (trust_a + trust_b) / 2.0

    # Build trusting adjacency (O(n^2) pair scan with O(1) lookups).
    neighbors: dict[int, set[int]] = {
        x: {y for y in candidate_ids if y != x and mutual_trust(x, y) > trust_threshold}
        for x in candidate_ids
    }

    # Seed pairs: unordered (a, b) with b in neighbors[a]; deterministic order.
    seed_pairs: list[tuple[int, int]] = sorted(
        {
            (min(a, b), max(a, b))
            for a in candidate_ids
            for b in neighbors[a]
        }
    )

    # Growth uses a RELATIVE gate, not the absolute duo threshold. Real-season
    # mutual trust is compressed (roughly -20..+10, mean near zero), so absolute
    # thresholds calibrated for duos make trios/larger alliances effectively
    # impossible. Instead a member may recruit anyone they hold net-positive
    # mutual trust with, and a recruit must like the group on average. The
    # size-scaled probability below keeps larger alliances progressively rarer.
    # Two-tier growth gate. SEED floor keeps the NUMBER of growth cores
    # controlled (only reasonably-trusting pairs seed a larger alliance). The
    # lower RECRUIT floor lets an established cohesive core pull in merely
    # net-positive members, so strong cores can occasionally reach 4-6 even
    # though the sim's compressed trust rarely yields large all-high cliques.
    SEED_TRUST_FLOOR = 12.0
    RECRUIT_TRUST_FLOOR = 0.0
    growth_neighbors: dict[int, set[int]] = {
        x: {y for y in candidate_ids if y != x and mutual_trust(x, y) > SEED_TRUST_FLOOR}
        for x in candidate_ids
    }
    recruit_neighbors: dict[int, set[int]] = {
        x: {y for y in candidate_ids if y != x and mutual_trust(x, y) > RECRUIT_TRUST_FLOOR}
        for x in candidate_ids
    }
    # Core pairs to grow from: reasonably-trusting pairs (deterministic).
    growth_seed_pairs: list[tuple[int, int]] = sorted(
        {(min(a, b), max(a, b)) for a in candidate_ids for b in growth_neighbors[a]}
    )
    attempted_member_sets: set[frozenset[int]] = set()

    def member_under_cap(member_id: int) -> bool:
        return _count_active_alliances_for_member(member_id, connection) < MAX_ALLIANCES_PER_PERSON

    formed_member_sets: set[frozenset[int]] = set()

    # --- DUOS: roll each seed pair. ---
    for a, b in seed_pairs:
        member_group = (a, b)
        if not _has_required_game_awareness(member_group, houseguests):
            continue
        if not (member_under_cap(a) and member_under_cap(b)):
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
                day_number=day_number,
                week_id=week_id,
            )
            formed_alliance_id = formed_alliance.id
            formed_member_sets.add(frozenset(member_group))

        attempts.append(
            AllianceFormationAttempt(
                member_ids=tuple(member_group),
                probability=probability,
                roll_value=roll_value,
                formed_alliance_id=formed_alliance_id,
            )
        )

    # --- GROW into larger alliances (3-6): one grown group per core pair. ---
    for a, b in growth_seed_pairs:
        if not (member_under_cap(a) and member_under_cap(b)):
            continue

        members = [a, b]
        common = (recruit_neighbors[a] & recruit_neighbors[b]) - set(members)
        while len(members) < 6 and common:
            eligible = [c for c in common if member_under_cap(c)]
            if not eligible:
                break
            best = max(
                eligible,
                key=lambda c: _average([mutual_trust(c, m) for m in members]),
            )
            # Recruit only if they hold net-positive average trust toward group.
            if _average([mutual_trust(best, m) for m in members]) <= RECRUIT_TRUST_FLOOR:
                break
            members = members + [best]
            common = (common & recruit_neighbors[best]) - set(members)

        if len(members) < 3:
            continue
        member_key = frozenset(members)
        if member_key in formed_member_sets or member_key in attempted_member_sets:
            continue
        attempted_member_sets.add(member_key)
        if not _has_required_game_awareness(members, houseguests):
            continue
        if not all(member_under_cap(m) for m in members):
            continue

        probability = _calculate_formation_probability(
            members,
            houseguests,
            network,
            similarity_bonuses,
            connection,
        )
        size = len(members)
        # Big coalitions are common EARLY (full house) and rare late; the
        # stability/fracture system then erodes them as the season advances.
        early_factor = max(0.0, min(1.0, (len(houseguests) - 6) / 8.0))
        early_mult = {3: 0.9, 4: 0.7, 5: 0.5, 6: 0.3}.get(size, 0.3)
        late_mult = {3: 0.4, 4: 0.18, 5: 0.08, 6: 0.04}.get(size, 0.04)
        probability *= late_mult + (early_mult - late_mult) * early_factor
        roll_value = random_generator.random()
        formed_alliance_id = None
        if roll_value <= probability:
            formed_alliance = form_alliance(
                member_ids=members,
                season_id=season_id,
                week_number=week_number,
                houseguests=houseguests,
                relationships=network,
                connection=connection,
                rng=random_generator,
                day_number=day_number,
                week_id=week_id,
            )
            formed_alliance_id = formed_alliance.id
            formed_member_sets.add(frozenset(members))

        attempts.append(
            AllianceFormationAttempt(
                member_ids=tuple(members),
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
    """Recalculate strength plus integrity/risk and return updated strength."""
    network = _as_network(relationships)
    member_ids = alliance.member_ids
    if len(member_ids) < 2:
        alliance.strength = 0.0
        alliance.integrity = 0.0
        alliance.fracture_risk = 0.95
        return alliance.strength

    pair_scores: list[float] = []
    for a_id, b_id in combinations(member_ids, 2):
        rel_a_to_b = _relationship_between(network, a_id, b_id)
        rel_b_to_a = _relationship_between(network, b_id, a_id)
        trust_component = (rel_a_to_b.trust + rel_b_to_a.trust) / 2.0
        strategic_component = (rel_a_to_b.strategic_assessment + rel_b_to_a.strategic_assessment) / 2.0
        pair_scores.append((trust_component + strategic_component) / 2.0)

    alliance.strength = _average(pair_scores)
    alliance.integrity = calculate_alliance_integrity(member_ids, network)
    alliance.fracture_risk = calculate_fracture_risk(
        integrity=alliance.integrity,
        secrecy=alliance.secrecy,
        member_count=len(member_ids),
    )
    return alliance.strength


def check_secrecy(
    alliance: Alliance,
    all_houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    *,
    connection: sqlite3.Connection | None = None,
    rng: Random | None = None,
    day_number: int = 1,
    week_id: int | None = None,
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

    # Unstable alliances leak more: add a stability-driven leak term.
    network = _as_network(relationships)
    stability = calculate_alliance_stability(alliance.member_ids, all_houseguests, network)
    alliance.stability = stability
    exposure_probability = _clamp_probability(
        exposure_probability + max(0.0, (50.0 - stability)) / 400.0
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
                week_id=week_id,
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
    houseguests: Sequence[Houseguest] | None = None,
) -> FractureCheckResult:
    """
    Check for integrity-driven fracture and return weighted-outcome details.
    """
    random_generator = rng or Random()
    network = _as_network(relationships)

    if len(alliance.member_ids) < 2:
        alliance.integrity = 0.0
        alliance.fracture_risk = 0.0
        return FractureCheckResult(
            fracture_probability=0.0,
            roll_value=1.0,
            fractured=False,
            wavering_member_ids=(),
            betrayal_probability_bonus=0.0,
            integrity=alliance.integrity,
            fracture_risk=alliance.fracture_risk,
            outcome=None,
        )

    integrity = calculate_alliance_integrity(alliance.member_ids, network)
    fracture_risk = calculate_fracture_risk(
        integrity=integrity,
        secrecy=alliance.secrecy,
        member_count=len(alliance.member_ids),
    )

    # Trust-threshold delta acts as a compatibility pressure term atop integrity risk.
    lowest_pair_trust = min(_mutual_trust_values(alliance.member_ids, network))
    if lowest_pair_trust < trust_threshold:
        threshold_boost = (trust_threshold - lowest_pair_trust) / 200.0
        fracture_probability = _clamp_probability(fracture_risk + threshold_boost)
    else:
        fracture_probability = fracture_risk

    # Stability pressure: low stability -> more fractures; high -> fewer.
    if houseguests is not None:
        stability = calculate_alliance_stability(alliance.member_ids, houseguests, network)
        alliance.stability = stability
        stability_pressure = (60.0 - stability) / 250.0
        fracture_probability = _clamp_probability(fracture_probability + stability_pressure)

        # Endgame pressure: as the house shrinks, even allies turn on each
        # other. Scaled by how deep we are AND dampened by stability, so shaky
        # alliances crack late while loyal, stable ones can survive to the end.
        active_house_size = len(houseguests)
        if active_house_size <= ENDGAME_HOUSE_SIZE:
            depth = (ENDGAME_HOUSE_SIZE - active_house_size) / float(ENDGAME_HOUSE_SIZE)
            stability_resistance = max(0.0, min(1.0, stability / 100.0))
            endgame_pressure = ENDGAME_MAX_FRACTURE_PRESSURE * depth * (1.0 - stability_resistance)
            fracture_probability = _clamp_probability(fracture_probability + endgame_pressure)

    alliance.integrity = integrity
    alliance.fracture_risk = fracture_probability

    roll_value = random_generator.random()
    fractured = roll_value <= fracture_probability
    if not fractured:
        return FractureCheckResult(
            fracture_probability=fracture_probability,
            roll_value=roll_value,
            fractured=False,
            wavering_member_ids=(),
            betrayal_probability_bonus=0.0,
            integrity=integrity,
            fracture_risk=fracture_probability,
            outcome=None,
        )

    outcome = choose_fracture_outcome(integrity=integrity, rng=random_generator)
    wavering_members = select_wavering_member_ids(
        alliance.member_ids,
        network,
        outcome=outcome,
    )
    betrayal_bonus = betrayal_bonus_for_outcome(outcome)
    alliance.last_fracture_outcome = outcome

    return FractureCheckResult(
        fracture_probability=fracture_probability,
        roll_value=roll_value,
        fractured=fractured,
        wavering_member_ids=wavering_members,
        betrayal_probability_bonus=betrayal_bonus,
        integrity=integrity,
        fracture_risk=fracture_probability,
        outcome=outcome,
    )


def persist_alliance_integrity_state(
    alliance: Alliance,
    *,
    connection: sqlite3.Connection,
) -> None:
    """Persist alliance integrity/risk and last-fracture metadata."""
    connection.execute(
        """
        UPDATE alliances
        SET integrity = ?,
            fracture_risk = ?,
            stability = ?,
            last_fracture_week = ?,
            last_fracture_outcome = ?
        WHERE id = ?;
        """,
        (
            float(alliance.integrity),
            float(alliance.fracture_risk),
            float(alliance.stability),
            alliance.last_fracture_week,
            alliance.last_fracture_outcome.value if alliance.last_fracture_outcome is not None else None,
            alliance.id,
        ),
    )


def apply_fracture_outcome(
    alliance: Alliance,
    fracture_result: FractureCheckResult,
    *,
    week_number: int,
    connection: sqlite3.Connection,
    day_number: int = 1,
    week_id: int | None = None,
) -> None:
    """Apply one fracture outcome to alliance persistence/state."""
    alliance.integrity = fracture_result.integrity
    alliance.fracture_risk = fracture_result.fracture_risk
    if not fracture_result.fractured or fracture_result.outcome is None:
        persist_alliance_integrity_state(alliance, connection=connection)
        return

    alliance.last_fracture_week = week_number
    alliance.last_fracture_outcome = fracture_result.outcome
    outcome = fracture_result.outcome
    departed_member_ids: list[int] = []

    if outcome == AllianceFractureOutcome.DISSOLUTION:
        persist_alliance_integrity_state(alliance, connection=connection)
        dissolve_alliance(
            alliance_id=alliance.id,
            week_number=week_number,
            connection=connection,
            day_number=day_number,
            week_id=week_id,
        )
        return

    if outcome in {AllianceFractureOutcome.DEPARTURE, AllianceFractureOutcome.SUBGROUP_SPLIT}:
        members_before = list(alliance.member_ids)
        leaver_ids = list(fracture_result.wavering_member_ids)
        if outcome == AllianceFractureOutcome.DEPARTURE:
            leaver_ids = leaver_ids[:1]
        for leaver_id in leaver_ids:
            connection.execute(
                """
                UPDATE alliance_members
                SET left_week = COALESCE(left_week, ?)
                WHERE alliance_id = ? AND houseguest_id = ?;
                """,
                (week_number, alliance.id, int(leaver_id)),
            )
            if int(leaver_id) in alliance.member_ids:
                alliance.member_ids.remove(int(leaver_id))
                departed_member_ids.append(int(leaver_id))

        if len(alliance.member_ids) < 2:
            persist_alliance_integrity_state(alliance, connection=connection)
            dissolve_alliance(
                alliance_id=alliance.id,
                week_number=week_number,
                connection=connection,
                day_number=day_number,
                week_id=week_id,
                member_ids=members_before,
            )
            return

    # Confrontation and non-dissolving fractures leave alliance active but weaker.
    alliance.integrity = max(0.0, alliance.integrity - 8.0)
    alliance.strength = max(-100.0, alliance.strength - 6.0)
    persist_alliance_integrity_state(alliance, connection=connection)
    connection.execute(
        """
        UPDATE alliances
        SET strength = ?,
            status = ?
        WHERE id = ?;
        """,
        (float(alliance.strength), AllianceStatus.ACTIVE.value, alliance.id),
    )
    # Build involved list: betrayer first, then the most-betrayed member
    # (first alliance member not in the wavering set).
    _betrayer_ids = list(fracture_result.wavering_member_ids)
    _betrayer_id = _betrayer_ids[0] if _betrayer_ids else None
    _betrayed_id: int | None = next(
        (m for m in alliance.member_ids if m != _betrayer_id),
        None,
    )
    _involved_for_betrayal = [i for i in [_betrayer_id, _betrayed_id] if i is not None]
    insert_event(
        connection=connection,
        season_id=alliance.season_id,
        week_id=week_id,
        day_number=day_number,
        event_type=EventType.BETRAYAL.value,
        description=f"Alliance fracture ({outcome.value}): {alliance.name}",
        involved_houseguests_json=json.dumps(_involved_for_betrayal),
        data_json=json.dumps(
            {
                "alliance_id": alliance.id,
                "alliance_name": alliance.name,
                "betrayer_id": _betrayer_id,
                "betrayed_id": _betrayed_id,
                "departed_member_ids": departed_member_ids,
                "outcome": outcome.value,
                "integrity": alliance.integrity,
                "fracture_probability": fracture_result.fracture_probability,
            }
        ),
    )


def dissolve_alliance(
    alliance_id: int,
    week_number: int,
    *,
    connection: sqlite3.Connection,
    day_number: int = 1,
    week_id: int | None = None,
    member_ids: Sequence[int] | None = None,
    reason: str = "fracture",
) -> bool:
    """
    Mark an alliance dissolved, set dissolved_week, and emit event log.

    The event names the members the alliance had until this moment. Pass
    `member_ids` when an exit that caused the collapse is already recorded.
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

    if member_ids is None:
        member_ids = [
            int(member_row["houseguest_id"])
            for member_row in connection.execute(
                """
                SELECT houseguest_id FROM alliance_members
                WHERE alliance_id = ? AND left_week IS NULL
                ORDER BY houseguest_id ASC;
                """,
                (alliance_id,),
            ).fetchall()
        ]
    member_ids = sorted(int(member_id) for member_id in member_ids)

    insert_event(
        connection=connection,
        season_id=int(row["season_id"]),
        week_id=week_id,
        day_number=day_number,
        event_type=EventType.ALLIANCE_DISSOLVED.value,
        description=f"Alliance dissolved: {row['name']}",
        involved_houseguests_json=json.dumps(member_ids),
        data_json=json.dumps(
            {
                "alliance_id": alliance_id,
                "alliance_name": str(row["name"]),
                "member_ids": member_ids,
                "dissolved_week": week_number,
                "reason": reason,
            }
        ),
    )
    return True


def remove_evictee_from_alliances(
    houseguest_id: int,
    *,
    season_id: int,
    week_number: int,
    connection: sqlite3.Connection,
    day_number: int,
    week_id: int,
) -> None:
    """End an evictee's memberships and dissolve alliances left with one player."""
    alliance_ids = [
        int(row["alliance_id"])
        for row in connection.execute(
            """
            SELECT am.alliance_id
            FROM alliance_members am
            INNER JOIN alliances a ON a.id = am.alliance_id
            WHERE am.houseguest_id = ? AND am.left_week IS NULL
              AND a.season_id = ? AND a.status = ?
            ORDER BY am.alliance_id ASC;
            """,
            (houseguest_id, season_id, AllianceStatus.ACTIVE.value),
        ).fetchall()
    ]
    for alliance_id in alliance_ids:
        members = [
            int(row["houseguest_id"])
            for row in connection.execute(
                "SELECT houseguest_id FROM alliance_members WHERE alliance_id = ? AND left_week IS NULL;",
                (alliance_id,),
            ).fetchall()
        ]
        connection.execute(
            "UPDATE alliance_members SET left_week = ? WHERE alliance_id = ? AND houseguest_id = ?;",
            (week_number, alliance_id, houseguest_id),
        )
        if len(members) - 1 < 2:
            dissolve_alliance(
                alliance_id,
                week_number,
                connection=connection,
                day_number=day_number,
                week_id=week_id,
                member_ids=members,
                reason="eviction",
            )


__all__ = [
    "AllianceFormationAttempt",
    "FractureCheckResult",
    "MAX_ALLIANCES_PER_PERSON",
    "SecrecyCheckResult",
    "apply_fracture_outcome",
    "calculate_alliance_stability",
    "check_alliance_formation_probability",
    "check_fracture",
    "check_secrecy",
    "dissolve_alliance",
    "form_alliance",
    "persist_alliance_integrity_state",
    "remove_evictee_from_alliances",
    "update_alliance_strength",
]
