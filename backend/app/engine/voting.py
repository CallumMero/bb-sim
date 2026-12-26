"""Probability-based eviction voting engine (ticket-system implementation)."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import exp
from random import Random
import sqlite3
from typing import Mapping, Sequence

from backend.app.engine.attributes import get_vote_scores
from backend.app.engine.probability import weighted_random_select
from backend.app.engine.ticket_calculations import apply_floor, tickets_to_probability_distribution
from backend.app.engine.ticket_contexts import (
    ALLIANCE_DIRECTIVE_MULTIPLIER_MAX,
    ALLIANCE_DIRECTIVE_MULTIPLIER_MIN,
    ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MAX,
    ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MIN,
    CAMPAIGN_STRENGTH_WEIGHTS,
    CHARISMA_SYMPATHY_MULTIPLIER,
    CHARISMA_SYMPATHY_THRESHOLD,
    HINKY_BASE_RATE,
    HINKY_HIGH_COMPOSURE_REDUCTION,
    HINKY_HIGH_RISK_BONUS,
    HINKY_LOPSIDED_BONUS,
    HINKY_LOW_LOYALTY_BONUS,
    HINKY_MAX_RATE,
    HOH_PRESSURE_MULTIPLIER_MAX,
    HOH_PRESSURE_MULTIPLIER_MIN,
    VOTE_ABSOLUTE_MIN_TICKETS,
    VOTE_BUCKET_BASE_TICKETS,
    VOTE_FLOOR_PERCENTAGE,
    VOTER_RESISTANCE_WEIGHTS,
)
from backend.app.engine.threat_heat import voting_heat_multiplier
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import AttributeName
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import Relationship, RelationshipNetwork


# Late-game vote-shift tuning constants.
LATE_GAME_HOUSE_SIZE = 8
LATE_THREAT_BONUS_MAX = 0.6
ALLIANCE_LOYALTY_DECAY = 0.7


def _endgame_factor(active_house_size: int | None) -> float:
    """Return endgame factor in [0, 1] (0 at house>=8, ramping to 1 near final 2-3)."""
    if active_house_size is None:
        return 0.0
    return max(
        0.0,
        min(1.0, (LATE_GAME_HOUSE_SIZE - active_house_size) / float(LATE_GAME_HOUSE_SIZE - 2)),
    )


@dataclass(frozen=True)
class VoteResult:
    """One resolved eviction vote cast by one voter."""

    voter_id: int
    voted_to_evict_id: int
    probability_evict_a: float
    probability_evict_b: float
    roll_value: float
    hinky_vote: bool = False


@dataclass(frozen=True)
class EvictionVoteResult:
    """Full vote breakdown for one eviction ceremony."""

    votes: list[VoteResult]
    tally: dict[int, int]
    evicted_id: int
    tie_breaker_used: bool
    hoh_tiebreak_vote: int | None
    # Ordinary ballots only; `tally` also counts an HoH tie-break.
    ordinary_tally: dict[int, int] = field(default_factory=dict)


def _normalize_relationship_scale(value: float) -> float:
    """Map -100..100 relationship values to 0..1."""
    return max(0.0, min(1.0, (value + 100.0) / 200.0))


def _as_network(relationships: RelationshipNetwork | Sequence[Relationship] | None) -> RelationshipNetwork:
    """Coerce relationship input into network form."""
    if isinstance(relationships, RelationshipNetwork):
        return relationships
    return RelationshipNetwork(relationships=list(relationships or []))


def _shares_active_alliance(
    first_id: int,
    second_id: int,
    alliances: Sequence[Alliance] | None,
) -> bool:
    """Return True when both ids share any active alliance."""
    if not alliances:
        return False
    for alliance in alliances:
        if not alliance.is_active:
            continue
        member_ids = set(alliance.member_ids)
        if first_id in member_ids and second_id in member_ids:
            return True
    return False


def _campaign_strength(nominee: Houseguest) -> float:
    """Return normalized campaign strength in [0, 1]."""
    persuasion = nominee.attributes.get(AttributeName.PERSUASION).effective_value
    charisma = nominee.attributes.get(AttributeName.CHARISMA).effective_value
    strength = (
        (persuasion * CAMPAIGN_STRENGTH_WEIGHTS[AttributeName.PERSUASION])
        + (charisma * CAMPAIGN_STRENGTH_WEIGHTS[AttributeName.CHARISMA])
    )
    return max(0.0, min(1.0, strength / 100.0))


def _voter_resistance(voter: Houseguest) -> float:
    """Return normalized resistance in [0, 1]."""
    perceptiveness = voter.attributes.get(AttributeName.PERCEPTIVENESS).effective_value
    intelligence = voter.attributes.get(AttributeName.INTELLIGENCE).effective_value
    resistance = (
        (perceptiveness * VOTER_RESISTANCE_WEIGHTS[AttributeName.PERCEPTIVENESS])
        + (intelligence * VOTER_RESISTANCE_WEIGHTS[AttributeName.INTELLIGENCE])
    )
    return max(0.0, min(1.0, resistance / 100.0))


def calculate_campaign_effectiveness(
    nominee: Houseguest,
    voters: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship] | None = None,
) -> float:
    """
    Estimate campaign effectiveness in the range [0, 1].

    Formula follows the Section 41 normalized matchup concept:
    campaign_strength (Persuasion/Charisma) vs voter_resistance
    (Perceptiveness/Intelligence), with relationship goodwill as a soft modifier.
    """
    if not voters:
        return 0.0

    network = _as_network(relationships)
    strength = _campaign_strength(nominee)

    matchup_scores: list[float] = []
    for voter in voters:
        resistance = _voter_resistance(voter)
        relationship = network.get_relationship(voter.id, nominee.id)
        goodwill = 0.5
        if relationship is not None:
            goodwill = (
                _normalize_relationship_scale(relationship.personal_affinity)
                + _normalize_relationship_scale(relationship.trust)
            ) / 2.0

        matchup = 0.5 + ((strength - resistance) * 0.60) + ((goodwill - 0.5) * 0.20)
        matchup_scores.append(max(0.0, min(1.0, matchup)))

    return sum(matchup_scores) / len(matchup_scores)


def _campaign_effectiveness_lookup(
    campaign_effectiveness: Mapping[int, float] | None,
    nominee_id: int,
) -> float:
    """Return campaign effectiveness value for one nominee id."""
    if campaign_effectiveness is None:
        return 0.0
    return max(0.0, min(1.0, float(campaign_effectiveness.get(nominee_id, 0.0))))


def calculate_vote_probability(
    voter: Houseguest,
    nominee_a: Houseguest,
    nominee_b: Houseguest,
    relationships: RelationshipNetwork | Sequence[Relationship] | None = None,
    alliances: Sequence[Alliance] | None = None,
    campaign_effectiveness: Mapping[int, float] | None = None,
    active_house_size: int | None = None,
) -> tuple[float, float]:
    """Return (prob_evict_nominee_a, prob_evict_nominee_b) that sums to 1.0."""
    endgame_factor = _endgame_factor(active_house_size)
    base_score_a, base_score_b = get_vote_scores(
        voter=voter,
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        relationships=relationships,
        alliances=alliances,
    )

    campaign_a = _campaign_effectiveness_lookup(campaign_effectiveness, nominee_a.id)
    campaign_b = _campaign_effectiveness_lookup(campaign_effectiveness, nominee_b.id)

    tickets_a = VOTE_BUCKET_BASE_TICKETS * (1.0 + (base_score_a / 100.0))
    tickets_b = VOTE_BUCKET_BASE_TICKETS * (1.0 + (base_score_b / 100.0))

    voter_game_awareness = voter.attributes.get(AttributeName.GAME_AWARENESS).effective_value
    voter_perceptiveness = voter.attributes.get(AttributeName.PERCEPTIVENESS).effective_value
    tickets_a *= voting_heat_multiplier(
        nominee_a.threat_heat,
        voter_game_awareness=voter_game_awareness,
        voter_perceptiveness=voter_perceptiveness,
    )
    tickets_b *= voting_heat_multiplier(
        nominee_b.threat_heat,
        voter_game_awareness=voter_game_awareness,
        voter_perceptiveness=voter_perceptiveness,
    )

    # Better campaigns reduce eviction pressure for that nominee.
    # SOCIAL AMPLIFICATION: campaigning matters more late, so strong campaigners
    # shed more eviction pressure as the house shrinks.
    campaign_weight = 0.45 + (endgame_factor * 0.30)
    tickets_a *= 1.15 - (campaign_a * campaign_weight)
    tickets_b *= 1.15 - (campaign_b * campaign_weight)

    if nominee_a.attributes.get(AttributeName.CHARISMA).effective_value > CHARISMA_SYMPATHY_THRESHOLD:
        tickets_a *= CHARISMA_SYMPATHY_MULTIPLIER
    if nominee_b.attributes.get(AttributeName.CHARISMA).effective_value > CHARISMA_SYMPATHY_THRESHOLD:
        tickets_b *= CHARISMA_SYMPATHY_MULTIPLIER

    # Alliance directives reduce pressure against ally nominees.
    if _shares_active_alliance(voter.id, nominee_a.id, alliances) and not _shares_active_alliance(
        voter.id, nominee_b.id, alliances
    ):
        loyalty = voter.attributes.get(AttributeName.LOYALTY).effective_value / 100.0
        protection = ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MAX - (
            (ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MAX - ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MIN) * loyalty
        )
        directive = ALLIANCE_DIRECTIVE_MULTIPLIER_MIN + (
            (ALLIANCE_DIRECTIVE_MULTIPLIER_MAX - ALLIANCE_DIRECTIVE_MULTIPLIER_MIN) * loyalty
        )
        # ALLIANCE LOYALTY DECAY: alliance multipliers weaken toward 1.0 late game.
        protection = 1.0 + (protection - 1.0) * (1.0 - endgame_factor * ALLIANCE_LOYALTY_DECAY)
        directive = 1.0 + (directive - 1.0) * (1.0 - endgame_factor * ALLIANCE_LOYALTY_DECAY)
        tickets_a *= protection
        tickets_b *= directive
    elif _shares_active_alliance(voter.id, nominee_b.id, alliances) and not _shares_active_alliance(
        voter.id, nominee_a.id, alliances
    ):
        loyalty = voter.attributes.get(AttributeName.LOYALTY).effective_value / 100.0
        protection = ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MAX - (
            (ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MAX - ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MIN) * loyalty
        )
        directive = ALLIANCE_DIRECTIVE_MULTIPLIER_MIN + (
            (ALLIANCE_DIRECTIVE_MULTIPLIER_MAX - ALLIANCE_DIRECTIVE_MULTIPLIER_MIN) * loyalty
        )
        # ALLIANCE LOYALTY DECAY: alliance multipliers weaken toward 1.0 late game.
        protection = 1.0 + (protection - 1.0) * (1.0 - endgame_factor * ALLIANCE_LOYALTY_DECAY)
        directive = 1.0 + (directive - 1.0) * (1.0 - endgame_factor * ALLIANCE_LOYALTY_DECAY)
        tickets_b *= protection
        tickets_a *= directive

    # Mild HoH-pressure analogue via strategic passivity (lower GA means more sway).
    voter_game_awareness = voter.attributes.get(AttributeName.GAME_AWARENESS).effective_value / 100.0
    hoh_pressure = HOH_PRESSURE_MULTIPLIER_MIN + (
        (HOH_PRESSURE_MULTIPLIER_MAX - HOH_PRESSURE_MULTIPLIER_MIN) * (1.0 - voter_game_awareness)
    )
    if tickets_a > tickets_b:
        tickets_a *= hoh_pressure
    else:
        tickets_b *= hoh_pressure

    # THREAT CONSENSUS: late game, the house piles eviction pressure on the
    # higher-threat nominee across alliance lines (temporary coalitions).
    if endgame_factor > 0.0:
        tickets_a *= 1.0 + endgame_factor * LATE_THREAT_BONUS_MAX * (nominee_a.threat_heat / 100.0)
        tickets_b *= 1.0 + endgame_factor * LATE_THREAT_BONUS_MAX * (nominee_b.threat_heat / 100.0)

    distribution = tickets_to_probability_distribution(
        apply_floor(
            {
                nominee_a.id: max(1.0, tickets_a),
                nominee_b.id: max(1.0, tickets_b),
            },
            floor_percentage=VOTE_FLOOR_PERCENTAGE,
            absolute_min=VOTE_ABSOLUTE_MIN_TICKETS,
        )
    )
    lookup = dict(distribution)
    return lookup[nominee_a.id], lookup[nominee_b.id]


def _hinky_probability(voter: Houseguest, *, lopsided_vote: bool) -> float:
    """Return capped hinky-vote probability for one voter."""
    risk_tolerance = voter.attributes.get(AttributeName.RISK_TOLERANCE).effective_value
    loyalty = voter.attributes.get(AttributeName.LOYALTY).effective_value
    composure = voter.attributes.get(AttributeName.COMPOSURE).effective_value

    positive_bonus = 0.0
    if loyalty < 35.0:
        positive_bonus += HINKY_LOW_LOYALTY_BONUS
    if risk_tolerance > 70.0:
        positive_bonus += HINKY_HIGH_RISK_BONUS
    if lopsided_vote:
        positive_bonus += HINKY_LOPSIDED_BONUS

    negative_bonus = 0.0
    if composure > 70.0:
        negative_bonus -= HINKY_HIGH_COMPOSURE_REDUCTION

    base = HINKY_BASE_RATE + negative_bonus
    if positive_bonus <= 0.0:
        return max(0.0, min(HINKY_MAX_RATE, base))

    max_bonus = max(0.0, HINKY_MAX_RATE - HINKY_BASE_RATE)
    if max_bonus <= 0.0:
        return max(0.0, min(HINKY_MAX_RATE, base))
    diminished_bonus = max_bonus * (1.0 - exp(-positive_bonus / max_bonus))
    return max(0.0, min(HINKY_MAX_RATE, base + diminished_bonus))


def _resolve_hinky_override(
    voter: Houseguest,
    voted_to_evict_id: int,
    nominee_a: Houseguest,
    nominee_b: Houseguest,
    probability_evict_a: float,
    probability_evict_b: float,
    *,
    rng: Random,
) -> int | None:
    """Return a forced hinky vote target id or None."""
    lopsided_vote = abs(probability_evict_a - probability_evict_b) >= 0.45
    if rng.random() > _hinky_probability(voter, lopsided_vote=lopsided_vote):
        return None
    return nominee_b.id if voted_to_evict_id == nominee_a.id else nominee_a.id


def cast_vote(
    voter: Houseguest,
    nominee_a: Houseguest,
    nominee_b: Houseguest,
    *,
    week_id: int,
    connection: sqlite3.Connection,
    rng: Random,
    relationships: RelationshipNetwork | Sequence[Relationship] | None = None,
    alliances: Sequence[Alliance] | None = None,
    campaign_effectiveness: Mapping[int, float] | None = None,
    active_house_size: int | None = None,
) -> VoteResult:
    """Resolve one eviction vote and persist it."""
    probability_evict_a, probability_evict_b = calculate_vote_probability(
        voter=voter,
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        relationships=relationships,
        alliances=alliances,
        campaign_effectiveness=campaign_effectiveness,
        active_house_size=active_house_size,
    )
    roll_value = rng.random()
    voted_to_evict_id = nominee_a.id if roll_value <= probability_evict_a else nominee_b.id
    hinky_vote = False

    hinky_override = _resolve_hinky_override(
        voter,
        voted_to_evict_id,
        nominee_a,
        nominee_b,
        probability_evict_a,
        probability_evict_b,
        rng=rng,
    )
    if hinky_override is not None and hinky_override != voted_to_evict_id:
        voted_to_evict_id = hinky_override
        hinky_vote = True

    connection.execute(
        """
        INSERT INTO votes (week_id, voter_id, voted_to_evict_id, probability_evict_a, probability_evict_b, roll_value)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (week_id, voter.id, voted_to_evict_id, probability_evict_a, probability_evict_b, roll_value),
    )

    return VoteResult(
        voter_id=voter.id,
        voted_to_evict_id=voted_to_evict_id,
        probability_evict_a=probability_evict_a,
        probability_evict_b=probability_evict_b,
        roll_value=roll_value,
        hinky_vote=hinky_vote,
    )


def run_eviction_vote(
    voters: Sequence[Houseguest],
    nominee_a: Houseguest,
    nominee_b: Houseguest,
    hoh: Houseguest,
    *,
    week_id: int,
    connection: sqlite3.Connection,
    rng: Random,
    relationships: RelationshipNetwork | Sequence[Relationship] | None = None,
    alliances: Sequence[Alliance] | None = None,
    campaign_effectiveness: Mapping[int, float] | None = None,
    active_house_size: int | None = None,
    weighted_tiebreak: bool = False,
) -> EvictionVoteResult:
    """Run full eviction voting and return tally + evictee.

    `weighted_tiebreak` makes the HoH's deciding ballot a weighted draw;
    otherwise the likelier choice is always taken (legacy seasons).
    """
    eligible_voters = [
        voter
        for voter in voters
        if voter.status == HouseguestStatus.ACTIVE and voter.id not in {hoh.id, nominee_a.id, nominee_b.id}
    ]

    vote_results: list[VoteResult] = []
    tally = {nominee_a.id: 0, nominee_b.id: 0}
    for voter in eligible_voters:
        vote_result = cast_vote(
            voter=voter,
            nominee_a=nominee_a,
            nominee_b=nominee_b,
            week_id=week_id,
            connection=connection,
            rng=rng,
            relationships=relationships,
            alliances=alliances,
            campaign_effectiveness=campaign_effectiveness,
            active_house_size=active_house_size,
        )
        vote_results.append(vote_result)
        tally[vote_result.voted_to_evict_id] += 1

    ordinary_tally = dict(tally)
    tie_breaker_used = False
    hoh_tiebreak_vote: int | None = None
    if tally[nominee_a.id] == tally[nominee_b.id]:
        tie_breaker_used = True
        hoh_prob_a, hoh_prob_b = calculate_vote_probability(
            voter=hoh,
            nominee_a=nominee_a,
            nominee_b=nominee_b,
            relationships=relationships,
            alliances=alliances,
            campaign_effectiveness=campaign_effectiveness,
            active_house_size=active_house_size,
        )
        if weighted_tiebreak:
            hoh_tiebreak_vote, _ = weighted_random_select(
                [(nominee_a.id, hoh_prob_a), (nominee_b.id, hoh_prob_b)],
                rng=rng,
            )
        elif hoh_prob_a == hoh_prob_b:
            hoh_tiebreak_vote = nominee_a.id if rng.random() < 0.5 else nominee_b.id
        else:
            hoh_tiebreak_vote = nominee_a.id if hoh_prob_a > hoh_prob_b else nominee_b.id
        tally[hoh_tiebreak_vote] += 1

    evicted_id = nominee_a.id if tally[nominee_a.id] > tally[nominee_b.id] else nominee_b.id
    return EvictionVoteResult(
        votes=vote_results,
        tally=tally,
        evicted_id=evicted_id,
        tie_breaker_used=tie_breaker_used,
        hoh_tiebreak_vote=hoh_tiebreak_vote,
        ordinary_tally=ordinary_tally,
    )


def run_sole_hoh_vote(
    hoh: Houseguest,
    nominee_a: Houseguest,
    nominee_b: Houseguest,
    *,
    week_id: int,
    connection: sqlite3.Connection,
    rng: Random,
    relationships: RelationshipNetwork | Sequence[Relationship] | None = None,
    alliances: Sequence[Alliance] | None = None,
    campaign_effectiveness: Mapping[int, float] | None = None,
) -> EvictionVoteResult:
    """Resolve the final-three eviction: one weighted ballot, cast by the HoH."""
    probability_a, probability_b = calculate_vote_probability(
        voter=hoh,
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        relationships=relationships,
        alliances=alliances,
        campaign_effectiveness=campaign_effectiveness,
        active_house_size=3,
    )
    evicted_id, roll_value = weighted_random_select(
        [(nominee_a.id, probability_a), (nominee_b.id, probability_b)],
        rng=rng,
    )
    connection.execute(
        """
        INSERT INTO votes (week_id, voter_id, voted_to_evict_id, probability_evict_a, probability_evict_b, roll_value)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (week_id, hoh.id, evicted_id, probability_a, probability_b, roll_value),
    )
    tally = {nominee_a.id: 0, nominee_b.id: 0}
    tally[evicted_id] = 1
    return EvictionVoteResult(
        votes=[
            VoteResult(
                voter_id=hoh.id,
                voted_to_evict_id=evicted_id,
                probability_evict_a=probability_a,
                probability_evict_b=probability_b,
                roll_value=roll_value,
            )
        ],
        tally=tally,
        evicted_id=evicted_id,
        tie_breaker_used=False,
        hoh_tiebreak_vote=None,
        ordinary_tally=dict(tally),
    )


__all__ = [
    "EvictionVoteResult",
    "VoteResult",
    "calculate_campaign_effectiveness",
    "calculate_vote_probability",
    "cast_vote",
    "run_eviction_vote",
    "run_sole_hoh_vote",
]
