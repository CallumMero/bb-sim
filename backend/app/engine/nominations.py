"""Nomination and veto decision engine (ticket-system implementation)."""

from __future__ import annotations

from random import Random
from typing import Sequence

from backend.app.engine.ticket_calculations import (
    apply_floor,
    tickets_to_probability_distribution,
)
from backend.app.engine.ticket_contexts import (
    ALLIANCE_AGE_SCALING_WEEKS,
    ALLIANCE_AFFINITY_SCALING_TARGET,
    ALLIANCE_PROTECTION_MULTIPLIER_MAX,
    ALLIANCE_PROTECTION_MULTIPLIER_MIN,
    ALLIANCE_TRUST_SCALING_TARGET,
    DECEPTIVE_HOH_PROTECTION_SHIFT,
    HIGH_COMPOSURE_FRUSTRATION_THRESHOLD,
    HIGH_COMPOSURE_GRUDGE_DAMPENER_MAX,
    HIGH_COMPOSURE_GRUDGE_DAMPENER_MIN,
    LOBBYING_BACKFIRE_MULTIPLIER_MAX,
    LOBBYING_BACKFIRE_MULTIPLIER_MIN,
    LOBBYING_MAX_COORDINATED_SUCCESSES,
    LOBBYING_OFFENSIVE_MAX_BONUS_PER_SUCCESS,
    LOBBYING_OFFENSIVE_MIN_BONUS_PER_SUCCESS,
    LOBBYING_SELF_PROTECTION_MIN_MULTIPLIER,
    LOW_COMPOSURE_FRUSTRATION_THRESHOLD,
    LOW_COMPOSURE_GRUDGE_AMPLIFIER_MAX,
    LOW_COMPOSURE_GRUDGE_AMPLIFIER_MIN,
    LOW_LOYALTY_HOH_PROTECTION_SHIFT,
    MAX_MISSED_STRATEGIC_POINTS,
    NOMINATION_ABSOLUTE_MIN_TICKETS,
    NOMINATION_BASE_TICKETS,
    NOMINATION_FLOOR_PERCENTAGE,
    OFFENSIVE_LOBBY_BACKFIRE_GAP,
    OFFENSIVE_LOBBY_DECEPTIVENESS_THRESHOLD,
    OFFENSIVE_LOBBY_GAME_AWARENESS_THRESHOLD,
    PAWN_GAME_AWARENESS_THRESHOLD,
    RISK_TOLERANT_HOH_PROTECTION_SHIFT,
    SELF_VETO_PROBABILITY,
    SELF_VETO_PROBABILITY_MAX,
    SELF_VETO_PROBABILITY_MIN,
    TARGET_ESCAPED_FRUSTRATION_BASE,
    TARGET_ESCAPED_HIGH_COMPOSURE_DAMPENER,
    TARGET_ESCAPED_LOW_COMPOSURE_BONUS,
    VETO_DONT_USE_BASE_TICKETS,
    VETO_REPLACEMENT_RISK_GA_THRESHOLD,
    VETO_REPLACEMENT_RISK_PENALTY_MAX,
    VETO_REPLACEMENT_RISK_PENALTY_MIN,
    VETO_USE_BASE_TICKETS,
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

    # Base protection sits in the 0.15-0.50 range; lower means stronger protection.
    quality = ((trust_norm + affinity_norm) / 2.0) / 100.0
    base_protection = ALLIANCE_PROTECTION_MULTIPLIER_MAX - (
        (ALLIANCE_PROTECTION_MULTIPLIER_MAX - ALLIANCE_PROTECTION_MULTIPLIER_MIN) * quality
    )

    age_factor = 1.0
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
            age_factor = min(1.0, age_weeks / ALLIANCE_AGE_SCALING_WEEKS)

    trust_factor = min(1.0, trust_norm / ALLIANCE_TRUST_SCALING_TARGET)
    affinity_factor = min(1.0, affinity_norm / ALLIANCE_AFFINITY_SCALING_TARGET)
    protection_multiplier = base_protection * age_factor * trust_factor * affinity_factor

    # HoH traits that weaken alliance protection (increase nomination risk).
    hoh_deceptiveness = _attribute_value(hoh, AttributeName.DECEPTIVENESS)
    if hoh_deceptiveness > 70.0:
        shift = ((hoh_deceptiveness - 70.0) / 30.0) * DECEPTIVE_HOH_PROTECTION_SHIFT
        protection_multiplier += shift

    hoh_risk_tolerance = _attribute_value(hoh, AttributeName.RISK_TOLERANCE)
    if hoh_risk_tolerance > 70.0:
        risk_shift = RISK_TOLERANT_HOH_PROTECTION_SHIFT + (((hoh_risk_tolerance - 70.0) / 30.0) * 0.10)
        protection_multiplier += risk_shift

    hoh_loyalty = _attribute_value(hoh, AttributeName.LOYALTY)
    if hoh_loyalty < 35.0:
        loyalty_shift = LOW_LOYALTY_HOH_PROTECTION_SHIFT + (((35.0 - hoh_loyalty) / 35.0) * 0.10)
        protection_multiplier += loyalty_shift

    return max(0.05, min(1.0, protection_multiplier))


def _self_protection_lobby_multiplier(
    hoh: Houseguest,
    target: Houseguest,
    relationship: Relationship | None,
) -> float:
    """Return ticket reduction from target self-protection lobbying."""
    persuasion = _attribute_value(target, AttributeName.PERSUASION)
    charisma = _attribute_value(target, AttributeName.CHARISMA)
    campaign_strength = (persuasion * 0.65) + (charisma * 0.35)

    hoh_resistance = (_attribute_value(hoh, AttributeName.PERCEPTIVENESS) * 0.60) + (
        _attribute_value(hoh, AttributeName.GAME_AWARENESS) * 0.40
    )
    if relationship is not None:
        receptiveness = (
            _normalize_relationship_scale(relationship.trust)
            + _normalize_relationship_scale(relationship.personal_affinity)
        ) / 200.0
        hoh_resistance *= 1.0 - (receptiveness * 0.15)

    delta = campaign_strength - hoh_resistance
    if delta >= 15.0:
        strength = min(1.0, (delta - 15.0) / 30.0)
        return LOBBYING_SELF_PROTECTION_MIN_MULTIPLIER + (strength * 0.05)
    if delta >= 1.0:
        strength = min(1.0, (delta - 1.0) / 14.0)
        return 0.80 + (strength * 0.10)
    if delta >= -5.0:
        strength = min(1.0, (delta + 5.0) / 10.0)
        return 0.90 + (strength * 0.05)
    return 1.0


def _offensive_lobby_multiplier(
    hoh: Houseguest,
    target: Houseguest,
    houseguests: Sequence[Houseguest],
    network: RelationshipNetwork,
) -> float:
    """Return offensive-lobby multiplier from third-party campaign pressure."""
    hoh_resistance = (_attribute_value(hoh, AttributeName.PERCEPTIVENESS) * 0.60) + (
        _attribute_value(hoh, AttributeName.INTELLIGENCE) * 0.40
    )
    successful_multipliers: list[float] = []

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
        pressure = 0.0
        if lobbyist_target_rel is not None:
            pressure = max(0.0, -lobbyist_target_rel.strategic_assessment) / 100.0
            pressure = max(pressure, max(0.0, -lobbyist_target_rel.personal_affinity) / 100.0)
        if pressure < 0.55:
            continue

        campaign_strength = (lobbyist_deceptiveness * 0.60) + (_attribute_value(lobbyist, AttributeName.PERSUASION) * 0.40)
        delta = campaign_strength - hoh_resistance
        if -delta >= OFFENSIVE_LOBBY_BACKFIRE_GAP:
            _ = max(
                LOBBYING_BACKFIRE_MULTIPLIER_MIN,
                min(
                    LOBBYING_BACKFIRE_MULTIPLIER_MAX,
                    LOBBYING_BACKFIRE_MULTIPLIER_MIN + ((-delta - OFFENSIVE_LOBBY_BACKFIRE_GAP) / 100.0),
                ),
            )
            continue
        if delta <= 0.0:
            continue

        success_strength = min(1.0, delta / 40.0)
        multiplier = 1.0 + LOBBYING_OFFENSIVE_MIN_BONUS_PER_SUCCESS + (
            (LOBBYING_OFFENSIVE_MAX_BONUS_PER_SUCCESS - LOBBYING_OFFENSIVE_MIN_BONUS_PER_SUCCESS) * success_strength
        )
        successful_multipliers.append(multiplier)

    if not successful_multipliers:
        return 1.0
    successful_multipliers.sort(reverse=True)
    effective = 1.0
    for multiplier in successful_multipliers[:LOBBYING_MAX_COORDINATED_SUCCESSES]:
        effective *= multiplier
    return effective


def recognized_strategic_threat(strategic_assessment: float, game_awareness: float) -> float:
    """Expected evidence recognised by this HoH, in strategic assessment points.

    Model missed evidence as uniform from zero to a shrinking uncertainty limit.
    Integrating max(0, evidence - missed) keeps repeated reads consistent and
    leaves randomness to the actual selection. A neutral signal stays neutral.
    """
    evidence = max(0.0, -strategic_assessment)
    awareness = min(100.0, max(1.0, game_awareness))
    limit = MAX_MISSED_STRATEGIC_POINTS * (100.0 - awareness) / 100.0
    if evidence >= limit:
        return evidence - limit / 2.0
    return evidence * evidence / (2.0 * limit)


def _nomination_ticket_value(
    hoh: Houseguest,
    target: Houseguest,
    houseguests: Sequence[Houseguest],
    network: RelationshipNetwork,
    alliances: Sequence[Alliance] | None,
    *,
    current_week: int | None,
    frustration_multiplier: float = 1.0,
) -> float:
    """Return one target's nomination ticket count."""
    relationship = _get_relationship(network, hoh.id, target.id)
    strategic_raw = float(relationship.strategic_assessment) if relationship else 0.0
    trust_raw = float(relationship.trust) if relationship else 0.0
    affinity_raw = float(relationship.personal_affinity) if relationship else 0.0

    hoh_game_awareness = _attribute_value(hoh, AttributeName.GAME_AWARENESS)
    recognized = recognized_strategic_threat(strategic_raw, hoh_game_awareness)
    threat_multiplier = 1.0 + recognized / 80.0
    if affinity_raw < 0.0:
        threat_multiplier *= 1.0 + (abs(affinity_raw) / 125.0)
    if trust_raw < 0.0:
        threat_multiplier *= 1.0 + (abs(trust_raw) / 170.0)

    visible_average = (
        _attribute_value(target, AttributeName.STRENGTH)
        + _attribute_value(target, AttributeName.ENDURANCE)
        + _attribute_value(target, AttributeName.AGILITY)
        + _attribute_value(target, AttributeName.STAMINA)
        + _attribute_value(target, AttributeName.CHARISMA)
        + _attribute_value(target, AttributeName.INTELLIGENCE)
    ) / 6.0
    visible_threat_multiplier = min(1.2, 1.0 + max(0.0, visible_average - 50.0) / 222.0)
    threat_multiplier *= visible_threat_multiplier

    grudge_multiplier = 1.0
    if affinity_raw < 0.0:
        grudge_multiplier = 1.2 + min(0.8, abs(affinity_raw) / 125.0)

    heat_multiplier = nomination_heat_multiplier(
        target.threat_heat,
        hoh_game_awareness=hoh_game_awareness,
    )

    hoh_composure = _attribute_value(hoh, AttributeName.COMPOSURE)
    if hoh_composure < 40.0:
        scale = min(1.0, (40.0 - hoh_composure) / 40.0)
        grudge_multiplier *= LOW_COMPOSURE_GRUDGE_AMPLIFIER_MIN + (
            (LOW_COMPOSURE_GRUDGE_AMPLIFIER_MAX - LOW_COMPOSURE_GRUDGE_AMPLIFIER_MIN) * scale
        )
    elif hoh_composure > 70.0:
        scale = min(1.0, (hoh_composure - 70.0) / 30.0)
        grudge_multiplier *= HIGH_COMPOSURE_GRUDGE_DAMPENER_MIN + (
            (HIGH_COMPOSURE_GRUDGE_DAMPENER_MAX - HIGH_COMPOSURE_GRUDGE_DAMPENER_MIN) * (1.0 - scale)
        )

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
    tickets *= frustration_multiplier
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
    frustration_multiplier: float = 1.0,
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
            frustration_multiplier=frustration_multiplier,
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
    rng: Random | None = None,
    frustration_multiplier: float = 1.0,
) -> list[tuple[int, float]]:
    """Build a stable distribution. The optional rng remains for caller compatibility."""
    ticket_pool = _build_nomination_ticket_pool(
        hoh,
        houseguests,
        relationships,
        alliances,
        excluded_ids=excluded_ids,
        current_week=current_week,
        frustration_multiplier=frustration_multiplier,
    )
    floored = apply_floor(
        ticket_pool,
        floor_percentage=NOMINATION_FLOOR_PERCENTAGE,
        absolute_min=NOMINATION_ABSOLUTE_MIN_TICKETS,
    )
    return tickets_to_probability_distribution(floored)


def _build_pawn_safety_pool(
    *,
    hoh: Houseguest,
    candidate_ticket_pool: dict[int, float],
    houseguests: Sequence[Houseguest],
    network: RelationshipNetwork,
    alliances: Sequence[Alliance] | None,
) -> dict[int, float]:
    """Build safety scores for pawn logic using house-level survivability signals."""
    houseguest_lookup = {houseguest.id: houseguest for houseguest in houseguests}
    active_voters = [
        houseguest
        for houseguest in houseguests
        if houseguest.status == HouseguestStatus.ACTIVE and houseguest.id != hoh.id
    ]
    safety_pool: dict[int, float] = {}
    for candidate_id in candidate_ticket_pool:
        candidate = houseguest_lookup[candidate_id]
        affinity_samples: list[float] = []
        alliance_support_count = 0
        support_total = 0
        for voter in active_voters:
            if voter.id == candidate_id:
                continue
            relationship = _get_relationship(network, voter.id, candidate_id)
            affinity_samples.append(
                _normalize_relationship_scale(relationship.personal_affinity)
                if relationship is not None
                else 50.0
            )
            support_total += 1
            if _shares_active_alliance(voter.id, candidate_id, alliances):
                alliance_support_count += 1
        average_affinity = sum(affinity_samples) / len(affinity_samples) if affinity_samples else 50.0
        alliance_support_ratio = (alliance_support_count / support_total) if support_total > 0 else 0.0
        low_threat_score = max(0.0, 100.0 - float(candidate.threat_heat))
        safety_score = (
            (low_threat_score * 0.50)
            + (average_affinity * 0.30)
            + ((alliance_support_ratio * 100.0) * 0.20)
        )
        safety_pool[candidate_id] = max(1.0, safety_score)
    return safety_pool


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
        rng=rng,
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
        network = _as_network(relationships)
        safety_pool = _build_pawn_safety_pool(
            hoh=hoh,
            candidate_ticket_pool=second_ticket_pool,
            houseguests=houseguests,
            network=network,
            alliances=alliances,
        )
        score_values = list(safety_pool.values())
        spread = (
            (max(score_values) - min(score_values)) / max(score_values)
            if score_values and max(score_values) > 0.0
            else 0.0
        )
        if spread <= 0.10:
            second_distribution = tickets_to_probability_distribution(
                apply_floor(
                    second_ticket_pool,
                    floor_percentage=NOMINATION_FLOOR_PERCENTAGE,
                    absolute_min=NOMINATION_ABSOLUTE_MIN_TICKETS,
                )
            )
        else:
            ga_skill = min(1.0, max(0.0, (hoh_game_awareness - PAWN_GAME_AWARENESS_THRESHOLD) / 35.0))
            blended_pool = {
                participant_id: (safety_pool[participant_id] * ga_skill)
                + ((1.0 / max(second_ticket_pool[participant_id], 1.0)) * (1.0 - ga_skill))
                for participant_id in second_ticket_pool
            }
            second_distribution = tickets_to_probability_distribution(blended_pool)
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
    affinity = _normalize_relationship_scale(
        nominee_relationship.personal_affinity if nominee_relationship is not None else 0.0
    )
    trust = _normalize_relationship_scale(nominee_relationship.trust if nominee_relationship is not None else 0.0)
    ticket_multiplier = 1.0

    if _shares_active_alliance(veto_winner.id, nominee.id, alliances):
        alliance_strength = ((affinity + trust) / 2.0)
        ticket_multiplier *= _scaled_multiplier(
            alliance_strength,
            minimum=2.0,
            maximum=3.5,
        )
    ticket_multiplier *= 1.0 + (affinity / 100.0)
    ticket_multiplier *= 1.0 + (trust / 120.0)

    winner_game_awareness = _attribute_value(veto_winner, AttributeName.GAME_AWARENESS)
    strategic_keep_multiplier = 1.2 + ((winner_game_awareness / 100.0) * 0.3)
    nominee_heat_factor = max(0.70, 1.15 - (nominee.threat_heat / 500.0))
    ticket_multiplier *= strategic_keep_multiplier * nominee_heat_factor

    return max(1.0, VETO_USE_BASE_TICKETS * ticket_multiplier)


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
        self_probability = max(SELF_VETO_PROBABILITY_MIN, min(SELF_VETO_PROBABILITY_MAX, SELF_VETO_PROBABILITY))
        residual = (1.0 - self_probability) / 2.0
        return (self_probability, residual, residual)
    if veto_winner.id == nominee_2.id:
        self_probability = max(SELF_VETO_PROBABILITY_MIN, min(SELF_VETO_PROBABILITY_MAX, SELF_VETO_PROBABILITY))
        residual = (1.0 - self_probability) / 2.0
        return (residual, self_probability, residual)

    network = _as_network(relationships)
    use_score_1 = _veto_use_ticket_value(veto_winner, nominee_1, hoh, network, alliances)
    use_score_2 = _veto_use_ticket_value(veto_winner, nominee_2, hoh, network, alliances)

    hoh_relationship = _get_relationship(network, veto_winner.id, hoh.id)
    hoh_trust_raw = hoh_relationship.trust if hoh_relationship is not None else 0.0
    winner_game_awareness = _attribute_value(veto_winner, AttributeName.GAME_AWARENESS)
    winner_risk_tolerance = _attribute_value(veto_winner, AttributeName.RISK_TOLERANCE)
    dont_use_multiplier = 1.0

    # If winner is weakly connected to both nominees, inertia against using the veto rises.
    rel_1 = _get_relationship(network, veto_winner.id, nominee_1.id)
    rel_2 = _get_relationship(network, veto_winner.id, nominee_2.id)
    avg_affinity = (
        (_normalize_relationship_scale(rel_1.personal_affinity) if rel_1 is not None else 50.0)
        + (_normalize_relationship_scale(rel_2.personal_affinity) if rel_2 is not None else 50.0)
    ) / 2.0
    if avg_affinity < 45.0:
        low_rel_strength = min(1.0, (45.0 - avg_affinity) / 45.0)
        dont_use_multiplier *= 1.3 + (low_rel_strength * 0.3)

    if winner_game_awareness >= VETO_REPLACEMENT_RISK_GA_THRESHOLD and hoh_trust_raw < 0.0:
        anger_strength = min(1.0, abs(hoh_trust_raw) / 100.0)
        dont_use_multiplier *= 1.3 + (anger_strength * 0.5)

    if hoh_trust_raw < 0.0:
        trust_strength = min(1.0, abs(hoh_trust_raw) / 100.0)
        dont_use_multiplier *= 1.2 + (trust_strength * 0.3)
    elif hoh_trust_raw > 0.0:
        trust_strength = min(1.0, hoh_trust_raw / 100.0)
        dont_use_multiplier *= 0.9 - (trust_strength * 0.2)

    dont_use_multiplier *= max(0.5, 1.0 - (winner_risk_tolerance / 200.0))
    dont_use_score = max(1.0, VETO_DONT_USE_BASE_TICKETS * dont_use_multiplier)

    # Replacement risk awareness: if saving one nominee likely dooms a close ally,
    # dampen that "use" bucket for strategic winners.
    if winner_game_awareness >= VETO_REPLACEMENT_RISK_GA_THRESHOLD:
        affinity_to_1 = _normalize_relationship_scale(rel_1.personal_affinity) if rel_1 is not None else 50.0
        affinity_to_2 = _normalize_relationship_scale(rel_2.personal_affinity) if rel_2 is not None else 50.0
        cares_about_1 = affinity_to_1 >= 65.0 or _shares_active_alliance(veto_winner.id, nominee_1.id, alliances)
        cares_about_2 = affinity_to_2 >= 65.0 or _shares_active_alliance(veto_winner.id, nominee_2.id, alliances)
        risk_scale = min(1.0, (winner_game_awareness - VETO_REPLACEMENT_RISK_GA_THRESHOLD) / 40.0)
        penalty_multiplier = VETO_REPLACEMENT_RISK_PENALTY_MAX - (
            (VETO_REPLACEMENT_RISK_PENALTY_MAX - VETO_REPLACEMENT_RISK_PENALTY_MIN) * risk_scale
        )
        if cares_about_1 and not cares_about_2:
            use_score_2 *= penalty_multiplier
        elif cares_about_2 and not cares_about_1:
            use_score_1 *= penalty_multiplier

    distribution = tickets_to_probability_distribution(
        apply_floor(
            {
                1: use_score_1,
                2: use_score_2,
                3: dont_use_score,
            },
            floor_percentage=0.02,
            absolute_min=3.0,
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

    frustration_multiplier = 1.0
    if saved_nominee.id == original_nominees[0].id:
        frustration_multiplier = TARGET_ESCAPED_FRUSTRATION_BASE
        hoh_composure = _attribute_value(hoh, AttributeName.COMPOSURE)
        if hoh_composure < LOW_COMPOSURE_FRUSTRATION_THRESHOLD:
            frustration_multiplier *= TARGET_ESCAPED_LOW_COMPOSURE_BONUS
        elif hoh_composure > HIGH_COMPOSURE_FRUSTRATION_THRESHOLD:
            frustration_multiplier = TARGET_ESCAPED_HIGH_COMPOSURE_DAMPENER

    distribution = calculate_nomination_probabilities(
        hoh=hoh,
        houseguests=houseguests,
        relationships=relationships,
        alliances=alliances,
        excluded_ids=excluded_ids,
        current_week=current_week,
        rng=rng,
        frustration_multiplier=frustration_multiplier,
    )
    return _weighted_pick(distribution, rng=rng)


__all__ = [
    "calculate_nomination_probabilities",
    "calculate_veto_decision_probability",
    "recognized_strategic_threat",
    "select_nominees",
    "select_replacement_nominee",
]
