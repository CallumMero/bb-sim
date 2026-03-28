"""Nomination and veto decision engine (ticket-system implementation)."""

from __future__ import annotations

from random import Random
from typing import Sequence

from backend.app.engine.ticket_calculations import (
    apply_floor,
    tickets_to_probability_distribution,
)
from backend.app.engine.ticket_contexts import (
    LOBBYING_MAX_COORDINATED_SUCCESSES,
    LOBBYING_OFFENSIVE_MAX_BONUS_PER_SUCCESS,
    LOBBYING_OFFENSIVE_MIN_BONUS_PER_SUCCESS,
    LOBBYING_SELF_PROTECTION_MAX_REDUCTION,
    NOMINATION_ABSOLUTE_MIN_TICKETS,
    NOMINATION_ALLIANCE_MAX_PROTECTION,
    NOMINATION_BASE_TICKETS,
    NOMINATION_DECEPTIVENESS_ALLIANCE_PENALTY,
    NOMINATION_FLOOR_PERCENTAGE,
    NOMINATION_GAME_AWARENESS_THREAT_SCALE,
    NOMINATION_HIGH_RISK_ALLY_TARGET_SCALE,
    NOMINATION_LOW_COMPOSURE_GRUDGE_SCALE,
    OFFENSIVE_LOBBY_BACKFIRE_GAP,
    OFFENSIVE_LOBBY_DECEPTIVENESS_THRESHOLD,
    OFFENSIVE_LOBBY_GAME_AWARENESS_THRESHOLD,
    PAWN_GAME_AWARENESS_THRESHOLD,
    SELF_VETO_PROBABILITY,
    VETO_BASE_TICKETS,
)
from backend.app.engine.threat_heat import nomination_heat_multiplier
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import AttributeName
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import Relationship, RelationshipNetwork


def _normalize_relationship_scale(value: float) -> float:
    """Map relationship values from -100..100 into 0..100."""
    return max(0.0, min(100.0, (value + 100.0) / 2.0))


def _as_network(relationships: RelationshipNetwork | Sequence[Relationship]) -> RelationshipNetwork:
    """Return relationship input as a RelationshipNetwork."""
    if isinstance(relationships, RelationshipNetwork):
        return relationships
    return RelationshipNetwork(relationships=list(relationships))


def _get_relationship(
    network: RelationshipNetwork,
    source_id: int,
    target_id: int,
) -> Relationship | None:
    """Return one directed relationship when present."""
    return network.get_relationship(source_id, target_id)


def _shares_active_alliance(
    first_id: int,
    second_id: int,
    alliances: Sequence[Alliance] | None,
) -> bool:
    """Return True when both ids are in the same active alliance."""
    if not alliances:
        return False
    for alliance in alliances:
        if not alliance.is_active:
            continue
        member_ids = set(alliance.member_ids)
        if first_id in member_ids and second_id in member_ids:
            return True
    return False


def _attribute_value(houseguest: Houseguest, attribute_name: AttributeName) -> float:
    """Return one effective attribute value."""
    return houseguest.attributes.get(attribute_name).effective_value


def _scaled_multiplier(value_zero_to_hundred: float, *, minimum: float, maximum: float) -> float:
    """Linearly map a [0, 100] value into a multiplier range."""
    normalized = max(0.0, min(100.0, value_zero_to_hundred)) / 100.0
    return minimum + ((maximum - minimum) * normalized)


def _alliance_protection_multiplier(
    hoh: Houseguest,
    target: Houseguest,
    relationship: Relationship | None,
    alliances: Sequence[Alliance] | None,
    *,
    current_week: int | None,
) -> float:
    """Return alliance-based ticket reduction multiplier for a HoH->target pair."""
    if not _shares_active_alliance(hoh.id, target.id, alliances):
        return 1.0

    if relationship is None:
        trust_norm = 50.0
        affinity_norm = 50.0
    else:
        trust_norm = _normalize_relationship_scale(relationship.trust)
        affinity_norm = _normalize_relationship_scale(relationship.personal_affinity)

    quality_factor = ((trust_norm + affinity_norm) / 2.0) / 100.0

    age_factor = 0.35
    if alliances and current_week is not None:
        matching_alliance = next(
            (
                alliance
                for alliance in alliances
                if alliance.is_active and hoh.id in alliance.member_ids and target.id in alliance.member_ids
            ),
            None,
        )
        if matching_alliance is not None:
            age_weeks = max(1, current_week - matching_alliance.formation_week + 1)
            age_factor = min(1.0, age_weeks / 8.0)

    raw_protection = NOMINATION_ALLIANCE_MAX_PROTECTION * quality_factor * age_factor

    hoh_deceptiveness = _attribute_value(hoh, AttributeName.DECEPTIVENESS)
    deceptive_weakening = 1.0 - ((hoh_deceptiveness / 100.0) * NOMINATION_DECEPTIVENESS_ALLIANCE_PENALTY)

    hoh_risk_tolerance = _attribute_value(hoh, AttributeName.RISK_TOLERANCE)
    risk_override = 1.0 - max(0.0, (hoh_risk_tolerance - 50.0) / 50.0) * NOMINATION_HIGH_RISK_ALLY_TARGET_SCALE

    effective_protection = max(0.0, raw_protection * max(0.05, deceptive_weakening) * max(0.05, risk_override))
    return max(0.35, 1.0 - effective_protection)


def _self_protection_lobby_multiplier(
    hoh: Houseguest,
    target: Houseguest,
    relationship: Relationship | None,
) -> float:
    """Return ticket reduction from target self-protection lobbying."""
    persuasion = _attribute_value(target, AttributeName.PERSUASION)
    charisma = _attribute_value(target, AttributeName.CHARISMA)
    campaign_strength = ((persuasion * 0.65) + (charisma * 0.35)) / 100.0

    if relationship is None:
        hoh_receptiveness = 0.5
    else:
        trust_norm = _normalize_relationship_scale(relationship.trust) / 100.0
        affinity_norm = _normalize_relationship_scale(relationship.personal_affinity) / 100.0
        hoh_receptiveness = (trust_norm + affinity_norm) / 2.0

    reduction = campaign_strength * hoh_receptiveness * LOBBYING_SELF_PROTECTION_MAX_REDUCTION
    return max(0.75, 1.0 - reduction)


def _offensive_lobby_multiplier(
    hoh: Houseguest,
    target: Houseguest,
    houseguests: Sequence[Houseguest],
    network: RelationshipNetwork,
) -> float:
    """Return offensive-lobby multiplier from third-party campaign pressure."""
    hoh_perceptiveness = _attribute_value(hoh, AttributeName.PERCEPTIVENESS)
    successful_lobbies = 0
    total_bonus = 0.0
    total_backfire_penalty = 0.0

    for lobbyist in houseguests:
        if lobbyist.status != HouseguestStatus.ACTIVE:
            continue
        if lobbyist.id in {hoh.id, target.id}:
            continue

        lobbyist_deceptiveness = _attribute_value(lobbyist, AttributeName.DECEPTIVENESS)
        lobbyist_game_awareness = _attribute_value(lobbyist, AttributeName.GAME_AWARENESS)
        if (
            lobbyist_deceptiveness < OFFENSIVE_LOBBY_DECEPTIVENESS_THRESHOLD
            or lobbyist_game_awareness < OFFENSIVE_LOBBY_GAME_AWARENESS_THRESHOLD
        ):
            continue

        lobbyist_target_rel = _get_relationship(network, lobbyist.id, target.id)
        pressure = 0.5
        if lobbyist_target_rel is not None:
            pressure = 1.0 - (_normalize_relationship_scale(lobbyist_target_rel.personal_affinity) / 100.0)
        if pressure < 0.55:
            continue

        if hoh_perceptiveness - lobbyist_deceptiveness >= OFFENSIVE_LOBBY_BACKFIRE_GAP:
            total_backfire_penalty += 0.05
            continue

        hoh_lobbyist_rel = _get_relationship(network, hoh.id, lobbyist.id)
        hoh_trust = 0.5 if hoh_lobbyist_rel is None else _normalize_relationship_scale(hoh_lobbyist_rel.trust) / 100.0
        success_score = (pressure * 0.60) + (hoh_trust * 0.40)
        if success_score < 0.55:
            continue

        successful_lobbies += 1
        success_strength = max(0.0, min(1.0, (success_score - 0.55) / 0.45))
        bonus = LOBBYING_OFFENSIVE_MIN_BONUS_PER_SUCCESS + (
            (LOBBYING_OFFENSIVE_MAX_BONUS_PER_SUCCESS - LOBBYING_OFFENSIVE_MIN_BONUS_PER_SUCCESS) * success_strength
        )
        total_bonus += bonus
        if successful_lobbies >= LOBBYING_MAX_COORDINATED_SUCCESSES:
            break

    return max(0.70, 1.0 + total_bonus - total_backfire_penalty)


def _nomination_ticket_value(
    hoh: Houseguest,
    target: Houseguest,
    houseguests: Sequence[Houseguest],
    network: RelationshipNetwork,
    alliances: Sequence[Alliance] | None,
    *,
    current_week: int | None,
) -> float:
    """Return one target's nomination ticket count."""
    relationship = _get_relationship(network, hoh.id, target.id)
    strategic = _normalize_relationship_scale(relationship.strategic_assessment) if relationship else 50.0
    trust = _normalize_relationship_scale(relationship.trust) if relationship else 50.0
    affinity = _normalize_relationship_scale(relationship.personal_affinity) if relationship else 50.0

    strategic_pressure = 100.0 - strategic
    trust_pressure = 100.0 - trust
    affinity_pressure = 100.0 - affinity
    threat_blend = (strategic_pressure * 0.45) + (trust_pressure * 0.35) + (affinity_pressure * 0.20)
    threat_multiplier = _scaled_multiplier(threat_blend, minimum=1.0, maximum=1.9)

    hoh_game_awareness = _attribute_value(hoh, AttributeName.GAME_AWARENESS)
    game_awareness_multiplier = 1.0 + ((hoh_game_awareness / 100.0) * NOMINATION_GAME_AWARENESS_THREAT_SCALE)
    heat_multiplier = nomination_heat_multiplier(
        target.threat_heat,
        hoh_game_awareness=hoh_game_awareness,
    )

    hoh_composure = _attribute_value(hoh, AttributeName.COMPOSURE)
    grudge_factor = max(0.0, (50.0 - hoh_composure) / 50.0)
    grudge_multiplier = 1.0 + (grudge_factor * NOMINATION_LOW_COMPOSURE_GRUDGE_SCALE * (affinity_pressure / 100.0))

    alliance_multiplier = _alliance_protection_multiplier(
        hoh,
        target,
        relationship,
        alliances,
        current_week=current_week,
    )
    self_lobby_multiplier = _self_protection_lobby_multiplier(hoh, target, relationship)
    offensive_lobby_multiplier = _offensive_lobby_multiplier(hoh, target, houseguests, network)

    tickets = NOMINATION_BASE_TICKETS
    tickets *= threat_multiplier
    tickets *= game_awareness_multiplier
    tickets *= heat_multiplier
    tickets *= grudge_multiplier
    tickets *= alliance_multiplier
    tickets *= self_lobby_multiplier
    tickets *= offensive_lobby_multiplier
    return max(1.0, tickets)


def _build_nomination_ticket_pool(
    hoh: Houseguest,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    alliances: Sequence[Alliance] | None = None,
    *,
    excluded_ids: set[int] | None = None,
    current_week: int | None = None,
) -> dict[int, float]:
    """Return nomination ticket pool for all eligible candidates."""
    network = _as_network(relationships)
    blocked_ids = set(excluded_ids or set())
    blocked_ids.add(hoh.id)
    candidate_targets = [
        houseguest
        for houseguest in houseguests
        if houseguest.status == HouseguestStatus.ACTIVE and houseguest.id not in blocked_ids
    ]
    if len(candidate_targets) < 1:
        raise ValueError("No eligible nomination targets remain.")

    return {
        target.id: _nomination_ticket_value(
            hoh,
            target,
            houseguests,
            network,
            alliances,
            current_week=current_week,
        )
        for target in candidate_targets
    }


def calculate_nomination_probabilities(
    hoh: Houseguest,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    alliances: Sequence[Alliance] | None = None,
    *,
    excluded_ids: set[int] | None = None,
    current_week: int | None = None,
) -> list[tuple[int, float]]:
    """Build HoH nomination probability distribution for eligible targets."""
    ticket_pool = _build_nomination_ticket_pool(
        hoh,
        houseguests,
        relationships,
        alliances,
        excluded_ids=excluded_ids,
        current_week=current_week,
    )
    floored = apply_floor(
        ticket_pool,
        floor_percentage=NOMINATION_FLOOR_PERCENTAGE,
        absolute_min=NOMINATION_ABSOLUTE_MIN_TICKETS,
    )
    return tickets_to_probability_distribution(floored)


def select_nominees(
    hoh: Houseguest,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    alliances: Sequence[Alliance] | None = None,
    *,
    rng: Random,
    current_week: int | None = None,
) -> tuple[int, int]:
    """Select first and second nominees via ticket-based probability rolls."""
    first_distribution = calculate_nomination_probabilities(
        hoh,
        houseguests,
        relationships,
        alliances,
        current_week=current_week,
    )
    first_nominee_id = _weighted_pick(first_distribution, rng=rng)

    second_ticket_pool = _build_nomination_ticket_pool(
        hoh,
        houseguests,
        relationships,
        alliances,
        excluded_ids={first_nominee_id},
        current_week=current_week,
    )

    hoh_game_awareness = _attribute_value(hoh, AttributeName.GAME_AWARENESS)
    if hoh_game_awareness > PAWN_GAME_AWARENESS_THRESHOLD and len(second_ticket_pool) > 1:
        safety_pool = {participant_id: 1.0 / max(tickets, 1.0) for participant_id, tickets in second_ticket_pool.items()}
        second_distribution = tickets_to_probability_distribution(safety_pool)
    else:
        second_distribution = tickets_to_probability_distribution(
            apply_floor(
                second_ticket_pool,
                floor_percentage=NOMINATION_FLOOR_PERCENTAGE,
                absolute_min=NOMINATION_ABSOLUTE_MIN_TICKETS,
            )
        )

    second_nominee_id = _weighted_pick(second_distribution, rng=rng)
    return first_nominee_id, second_nominee_id


def _weighted_pick(distribution: Sequence[tuple[int, float]], *, rng: Random) -> int:
    """Resolve one participant id from a probability distribution."""
    roll = rng.random()
    cumulative = 0.0
    selected = distribution[-1][0]
    for participant_id, probability in distribution:
        cumulative += probability
        if roll <= cumulative:
            selected = participant_id
            break
    return selected


def _veto_use_ticket_value(
    veto_winner: Houseguest,
    nominee: Houseguest,
    hoh: Houseguest,
    network: RelationshipNetwork,
    alliances: Sequence[Alliance] | None,
) -> float:
    """Return ticket value for using veto on one nominee."""
    nominee_relationship = _get_relationship(network, veto_winner.id, nominee.id)
    hoh_relationship = _get_relationship(network, veto_winner.id, hoh.id)

    affinity = _normalize_relationship_scale(
        nominee_relationship.personal_affinity if nominee_relationship is not None else 0.0
    )
    trust = _normalize_relationship_scale(nominee_relationship.trust if nominee_relationship is not None else 0.0)
    hoh_trust = _normalize_relationship_scale(hoh_relationship.trust if hoh_relationship is not None else 0.0)
    alliance_bonus = 0.35 if _shares_active_alliance(veto_winner.id, nominee.id, alliances) else 0.0

    replacement_risk = max(0.0, (_attribute_value(hoh, AttributeName.GAME_AWARENESS) - 50.0) / 50.0)
    ticket_multiplier = 1.0 + ((affinity / 100.0) * 0.65) + ((trust / 100.0) * 0.75) + alliance_bonus
    ticket_multiplier *= 1.0 - (replacement_risk * 0.20)
    ticket_multiplier *= 1.0 - ((hoh_trust / 100.0) * 0.10)
    return max(1.0, VETO_BASE_TICKETS * ticket_multiplier)


def calculate_veto_decision_probability(
    veto_winner: Houseguest,
    nominees: tuple[Houseguest, Houseguest],
    hoh: Houseguest,
    relationships: RelationshipNetwork | Sequence[Relationship],
    alliances: Sequence[Alliance] | None = None,
) -> tuple[float, float, float]:
    """Return probabilities for (use_on_nominee_1, use_on_nominee_2, dont_use)."""
    nominee_1, nominee_2 = nominees
    if veto_winner.id == nominee_1.id:
        return (SELF_VETO_PROBABILITY, 0.02, 0.02)
    if veto_winner.id == nominee_2.id:
        return (0.02, SELF_VETO_PROBABILITY, 0.02)

    network = _as_network(relationships)
    use_score_1 = _veto_use_ticket_value(veto_winner, nominee_1, hoh, network, alliances)
    use_score_2 = _veto_use_ticket_value(veto_winner, nominee_2, hoh, network, alliances)

    hoh_relationship = _get_relationship(network, veto_winner.id, hoh.id)
    hoh_trust = _normalize_relationship_scale(hoh_relationship.trust if hoh_relationship is not None else 0.0)
    winner_game_awareness = _attribute_value(veto_winner, AttributeName.GAME_AWARENESS)
    dont_use_multiplier = 1.0 + ((hoh_trust / 100.0) * 0.80) + ((winner_game_awareness / 100.0) * 0.20)
    dont_use_score = max(1.0, VETO_BASE_TICKETS * dont_use_multiplier)

    distribution = tickets_to_probability_distribution(
        apply_floor(
            {
                1: use_score_1,
                2: use_score_2,
                3: dont_use_score,
            },
            floor_percentage=0.01,
            absolute_min=1.0,
        )
    )
    probability_lookup = dict(distribution)
    return (probability_lookup[1], probability_lookup[2], probability_lookup[3])


def select_replacement_nominee(
    hoh: Houseguest,
    original_nominees: tuple[Houseguest, Houseguest],
    saved_nominee: Houseguest,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship],
    alliances: Sequence[Alliance] | None = None,
    *,
    veto_winner_id: int | None = None,
    rng: Random,
    current_week: int | None = None,
) -> int:
    """Select replacement nominee, excluding invalid replacement candidates."""
    excluded_ids = {hoh.id, saved_nominee.id}
    excluded_ids.update({original_nominees[0].id, original_nominees[1].id})
    if veto_winner_id is not None:
        excluded_ids.add(veto_winner_id)

    distribution = calculate_nomination_probabilities(
        hoh=hoh,
        houseguests=houseguests,
        relationships=relationships,
        alliances=alliances,
        excluded_ids=excluded_ids,
        current_week=current_week,
    )
    return _weighted_pick(distribution, rng=rng)


__all__ = [
    "calculate_nomination_probabilities",
    "calculate_veto_decision_probability",
    "select_nominees",
    "select_replacement_nominee",
]
