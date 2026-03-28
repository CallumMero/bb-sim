"""Attribute utilities that convert stats into context-specific raw scores."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from backend.app.engine.probability import CONTEXT_WEIGHTS
from backend.app.engine.ticket_calculations import calculate_blended_tickets
from backend.app.engine.ticket_contexts import (
    COMPETITION_TICKET_WEIGHTS,
    CRAPSHOOT_BASE_TICKETS,
    CRAPSHOOT_COMPOSURE_DIVISOR,
    CRAPSHOOT_COMPOSURE_MAX_BONUS,
)
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import (
    MAX_ATTRIBUTE_VALUE,
    MIN_ATTRIBUTE_VALUE,
    Attribute,
    AttributeName,
    AttributeSet,
)
from backend.app.models.competition import CompetitionCategory
from backend.app.models.houseguest import Houseguest
from backend.app.models.modifier import Modifier
from backend.app.models.relationship import Relationship, RelationshipNetwork

VISIBLE_ATTRIBUTES: set[AttributeName] = {
    AttributeName.STRENGTH,
    AttributeName.ENDURANCE,
    AttributeName.AGILITY,
    AttributeName.STAMINA,
    AttributeName.CHARISMA,
    AttributeName.INTELLIGENCE,
}

HIDDEN_ATTRIBUTES: set[AttributeName] = {
    AttributeName.DECEPTIVENESS,
    AttributeName.LOYALTY,
    AttributeName.RISK_TOLERANCE,
    AttributeName.GAME_AWARENESS,
    AttributeName.PERCEPTIVENESS,
}

REVEALABLE_ATTRIBUTES: set[AttributeName] = set(AttributeName) - VISIBLE_ATTRIBUTES - HIDDEN_ATTRIBUTES

COMPETITION_CONTEXT_BY_CATEGORY: dict[CompetitionCategory, str] = {
    CompetitionCategory.PURE_STRENGTH: "pure_strength_comp",
    CompetitionCategory.ENDURANCE: "endurance_comp",
    CompetitionCategory.PHYSICAL: "physical_comp",
    CompetitionCategory.OBSTACLE: "obstacle_comp",
    CompetitionCategory.MENTAL: "mental_comp",
    CompetitionCategory.SKILL: "skill_comp",
    CompetitionCategory.ENDURANCE_MENTAL: "endurance_mental_comp",
    CompetitionCategory.PHYSICAL_MENTAL: "physical_mental_comp",
    CompetitionCategory.SOCIAL: "social_comp",
    CompetitionCategory.FULL_BLEND: "full_blend_comp",
    CompetitionCategory.CRAPSHOOT: "crapshoot_comp",
}


def _clamp(value: float, minimum: float = MIN_ATTRIBUTE_VALUE, maximum: float = MAX_ATTRIBUTE_VALUE) -> float:
    """Clamp a numeric value to the attribute bounds."""
    return max(minimum, min(maximum, value))


def _get_modifier_total_for_stat(
    houseguest_id: int,
    stat_name: AttributeName,
    modifiers: Sequence[Modifier],
) -> float:
    """Return the sum of active modifier magnitudes for one stat."""
    total = 0.0
    for modifier in modifiers:
        if modifier.houseguest_id != houseguest_id:
            continue
        if modifier.stat_name != stat_name:
            continue
        if not modifier.is_active:
            continue
        total += modifier.magnitude
    return total


def get_effective_attributes(
    houseguest: Houseguest,
    modifiers: Sequence[Modifier] | None = None,
) -> AttributeSet:
    """
    Return a full attribute set after applying active modifiers.

    Effective current values use: base_value + active_modifier_sum, clamped 1-100.
    """
    modifiers_for_houseguest = modifiers or []
    effective_attributes: dict[AttributeName, Attribute] = {}

    for stat_name, attribute in houseguest.attributes.attributes.items():
        modifier_total = _get_modifier_total_for_stat(
            houseguest_id=houseguest.id,
            stat_name=stat_name,
            modifiers=modifiers_for_houseguest,
        )
        effective_value = _clamp(float(attribute.base_value) + modifier_total)
        effective_attributes[stat_name] = Attribute(
            houseguest_id=houseguest.id,
            stat_name=stat_name,
            base_value=attribute.base_value,
            current_value=effective_value,
        )

    return AttributeSet(attributes=effective_attributes)


def get_competition_scores(
    houseguests: Sequence[Houseguest],
    category: CompetitionCategory,
    modifier_map: Mapping[int, Sequence[Modifier]] | None = None,
) -> list[tuple[int, float]]:
    """Return ticket-system base scores for one competition category."""
    modifiers_by_houseguest = modifier_map or {}
    scores: list[tuple[int, float]] = []

    for houseguest in houseguests:
        effective_attributes = get_effective_attributes(
            houseguest=houseguest,
            modifiers=modifiers_by_houseguest.get(houseguest.id, []),
        )
        attribute_values = {
            attribute_name: effective_attributes.get(attribute_name).effective_value
            for attribute_name in AttributeName
        }

        if category == CompetitionCategory.CRAPSHOOT:
            composure = attribute_values[AttributeName.COMPOSURE]
            composure_bonus = min(
                CRAPSHOOT_COMPOSURE_MAX_BONUS,
                max(0.0, composure / CRAPSHOOT_COMPOSURE_DIVISOR),
            )
            base_tickets = CRAPSHOOT_BASE_TICKETS + composure_bonus
        else:
            weights = COMPETITION_TICKET_WEIGHTS[category]
            base_tickets = calculate_blended_tickets(attribute_values, weights)

        scores.append((houseguest.id, base_tickets))

    return scores


def _normalize_relationship_scale(value: float) -> float:
    """Map a relationship scale from -100..100 into 0..100."""
    return _clamp((value + 100.0) / 2.0, minimum=0.0, maximum=100.0)


def _find_relationship(
    relationships: RelationshipNetwork | Sequence[Relationship] | None,
    voter_id: int,
    nominee_id: int,
) -> Relationship | None:
    """Return the directed relationship voter -> nominee when available."""
    if relationships is None:
        return None
    if isinstance(relationships, RelationshipNetwork):
        return relationships.get_relationship(voter_id, nominee_id)
    for relationship in relationships:
        if relationship.houseguest_a_id == voter_id and relationship.houseguest_b_id == nominee_id:
            return relationship
    return None


def _shares_active_alliance(
    voter_id: int,
    nominee_id: int,
    alliances: Sequence[Alliance] | None,
) -> bool:
    """Return True when voter and nominee share any active alliance."""
    if not alliances:
        return False
    for alliance in alliances:
        if not alliance.is_active:
            continue
        member_ids = set(alliance.member_ids)
        if voter_id in member_ids and nominee_id in member_ids:
            return True
    return False


def _campaign_resistance_score(nominee: Houseguest) -> float:
    """Higher persuasion/charisma should reduce eviction score."""
    persuasion = nominee.attributes.get(AttributeName.PERSUASION).effective_value
    charisma = nominee.attributes.get(AttributeName.CHARISMA).effective_value
    return _clamp(100.0 - ((persuasion + charisma) / 2.0), minimum=0.0, maximum=100.0)


def _self_preservation_risk_score(nominee: Houseguest) -> float:
    """Estimate how dangerous keeping the nominee may be for the voter."""
    game_awareness = nominee.attributes.get(AttributeName.GAME_AWARENESS).effective_value
    deceptiveness = nominee.attributes.get(AttributeName.DECEPTIVENESS).effective_value
    risk_tolerance = nominee.attributes.get(AttributeName.RISK_TOLERANCE).effective_value
    return (game_awareness + deceptiveness + risk_tolerance) / 3.0


def _threat_perception_score(nominee: Houseguest) -> float:
    """Blend physical and strategic threat potential."""
    return (nominee.physical_average * 0.50) + (nominee.mental_average * 0.25) + (nominee.strategic_average * 0.25)


def _alliance_loyalty_score(voter_id: int, nominee_id: int, alliances: Sequence[Alliance] | None) -> float:
    """
    Convert alliance ties into an eviction-pressure score.

    0 means the voter is tightly aligned with nominee, 100 means no alliance tie.
    """
    return 0.0 if _shares_active_alliance(voter_id, nominee_id, alliances) else 100.0


def _personal_affinity_evict_pressure(
    relationships: RelationshipNetwork | Sequence[Relationship] | None,
    voter_id: int,
    nominee_id: int,
) -> float:
    """
    Convert personal affinity into eviction pressure.

    Strong positive affinity lowers eviction pressure; strong dislike raises it.
    """
    relationship = _find_relationship(relationships, voter_id, nominee_id)
    if relationship is None:
        return 50.0
    affinity_zero_to_hundred = _normalize_relationship_scale(relationship.personal_affinity)
    return 100.0 - affinity_zero_to_hundred


def _score_evict_nominee(
    voter: Houseguest,
    nominee: Houseguest,
    relationships: RelationshipNetwork | Sequence[Relationship] | None,
    alliances: Sequence[Alliance] | None,
) -> float:
    """Build one weighted vote-decision score for evicting a nominee."""
    weights = CONTEXT_WEIGHTS["vote_decision"]
    factors = {
        "alliance_loyalty": _alliance_loyalty_score(voter.id, nominee.id, alliances),
        "threat_perception": _threat_perception_score(nominee),
        "personal_affinity": _personal_affinity_evict_pressure(relationships, voter.id, nominee.id),
        "campaign_persuasion": _campaign_resistance_score(nominee),
        "self_preservation": _self_preservation_risk_score(nominee),
    }
    return sum(factors[key] * float(weight) for key, weight in weights.items())


def get_vote_scores(
    voter: Houseguest,
    nominee_a: Houseguest,
    nominee_b: Houseguest,
    relationships: RelationshipNetwork | Sequence[Relationship] | None = None,
    alliances: Sequence[Alliance] | None = None,
) -> tuple[float, float]:
    """
    Return raw scores for evicting nominee A and nominee B.

    These outputs are intended to be fed into the probability engine.
    """
    score_evict_a = _score_evict_nominee(voter, nominee_a, relationships, alliances)
    score_evict_b = _score_evict_nominee(voter, nominee_b, relationships, alliances)
    return score_evict_a, score_evict_b


def get_visible_attributes(houseguest: Houseguest, viewer_mode: str) -> dict[AttributeName, Attribute]:
    """Return viewer-mode-filtered attribute dict for one houseguest."""
    normalized_mode = viewer_mode.strip().lower()
    if normalized_mode == "tv_viewer":
        allowed = VISIBLE_ATTRIBUTES
    elif normalized_mode == "feedster":
        allowed = VISIBLE_ATTRIBUTES | REVEALABLE_ATTRIBUTES
    elif normalized_mode == "production":
        allowed = set(AttributeName)
    else:
        raise ValueError("viewer_mode must be one of: tv_viewer, feedster, production.")

    return {
        stat_name: attribute
        for stat_name, attribute in houseguest.attributes.attributes.items()
        if stat_name in allowed
    }


__all__ = [
    "COMPETITION_CONTEXT_BY_CATEGORY",
    "HIDDEN_ATTRIBUTES",
    "REVEALABLE_ATTRIBUTES",
    "VISIBLE_ATTRIBUTES",
    "get_competition_scores",
    "get_effective_attributes",
    "get_visible_attributes",
    "get_vote_scores",
]
