"""Probability-based eviction voting engine."""

from __future__ import annotations

from dataclasses import dataclass
from random import Random
import sqlite3
from typing import Mapping, Sequence

from backend.app.engine.attributes import get_vote_scores
from backend.app.engine.probability import calculate_probability_distribution, weighted_random_select
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import AttributeName
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import Relationship, RelationshipNetwork


@dataclass(frozen=True)
class VoteResult:
    """One resolved eviction vote cast by one voter."""

    voter_id: int
    voted_to_evict_id: int
    probability_evict_a: float
    probability_evict_b: float
    roll_value: float


@dataclass(frozen=True)
class EvictionVoteResult:
    """Full vote breakdown for one eviction ceremony."""

    votes: list[VoteResult]
    tally: dict[int, int]
    evicted_id: int
    tie_breaker_used: bool
    hoh_tiebreak_vote: int | None


def _normalize_relationship_scale(value: float) -> float:
    """Map -100..100 relationship values to 0..1."""
    return max(0.0, min(1.0, (value + 100.0) / 200.0))


def _as_network(relationships: RelationshipNetwork | Sequence[Relationship] | None) -> RelationshipNetwork:
    """Coerce relationship input into network form."""
    if isinstance(relationships, RelationshipNetwork):
        return relationships
    return RelationshipNetwork(relationships=list(relationships or []))


def calculate_campaign_effectiveness(
    nominee: Houseguest,
    voters: Sequence[Houseguest],
    relationships: RelationshipNetwork | Sequence[Relationship] | None = None,
) -> float:
    """
    Estimate campaign effectiveness in the range [0, 1].

    Persuasion and charisma dominate; existing voter goodwill provides lift.
    """
    persuasion = nominee.attributes.get(AttributeName.PERSUASION).effective_value / 100.0
    charisma = nominee.attributes.get(AttributeName.CHARISMA).effective_value / 100.0
    base_effectiveness = (persuasion * 0.60) + (charisma * 0.40)

    network = _as_network(relationships)
    goodwill_values: list[float] = []
    for voter in voters:
        relationship = network.get_relationship(voter.id, nominee.id)
        if relationship is None:
            goodwill_values.append(0.5)
            continue
        affinity = _normalize_relationship_scale(relationship.personal_affinity)
        trust = _normalize_relationship_scale(relationship.trust)
        goodwill_values.append((affinity + trust) / 2.0)

    relationship_lift = (sum(goodwill_values) / len(goodwill_values)) if goodwill_values else 0.5
    effectiveness = (base_effectiveness * 0.80) + (relationship_lift * 0.20)
    return max(0.0, min(1.0, effectiveness))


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
) -> tuple[float, float]:
    """
    Return (prob_evict_nominee_a, prob_evict_nominee_b) that sums to 1.0.
    """
    base_score_a, base_score_b = get_vote_scores(
        voter=voter,
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        relationships=relationships,
        alliances=alliances,
    )

    campaign_a = _campaign_effectiveness_lookup(campaign_effectiveness, nominee_a.id)
    campaign_b = _campaign_effectiveness_lookup(campaign_effectiveness, nominee_b.id)

    # Better campaigns reduce eviction pressure for that nominee.
    adjusted_score_a = max(0.1, base_score_a * (1.0 - (0.35 * campaign_a)))
    adjusted_score_b = max(0.1, base_score_b * (1.0 - (0.35 * campaign_b)))

    distribution, _ = calculate_probability_distribution(
        participant_scores=[(nominee_a.id, adjusted_score_a), (nominee_b.id, adjusted_score_b)],
        minimum_floor=0.03,
    )
    probability_lookup = dict(distribution)
    return probability_lookup[nominee_a.id], probability_lookup[nominee_b.id]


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
) -> VoteResult:
    """Resolve one eviction vote and persist it."""
    probability_evict_a, probability_evict_b = calculate_vote_probability(
        voter=voter,
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        relationships=relationships,
        alliances=alliances,
        campaign_effectiveness=campaign_effectiveness,
    )
    voted_to_evict_id, roll_value = weighted_random_select(
        [(nominee_a.id, probability_evict_a), (nominee_b.id, probability_evict_b)],
        rng=rng,
    )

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
) -> EvictionVoteResult:
    """Run full eviction voting and return tally + evictee."""
    eligible_voters = [
        voter
        for voter in voters
        if voter.status == HouseguestStatus.ACTIVE
        and voter.id not in {hoh.id, nominee_a.id, nominee_b.id}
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
        )
        vote_results.append(vote_result)
        tally[vote_result.voted_to_evict_id] += 1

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
        )
        if hoh_prob_a == hoh_prob_b:
            hoh_tiebreak_vote, _ = weighted_random_select(
                [(nominee_a.id, 0.5), (nominee_b.id, 0.5)],
                rng=rng,
            )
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
    )


__all__ = [
    "EvictionVoteResult",
    "VoteResult",
    "calculate_campaign_effectiveness",
    "calculate_vote_probability",
    "cast_vote",
    "run_eviction_vote",
]
