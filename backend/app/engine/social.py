"""Daily social simulation engine."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import json
from random import Random
import sqlite3
from typing import Mapping, Sequence

from backend.app.engine.alliances import (
    apply_fracture_outcome,
    check_alliance_formation_probability,
    check_fracture,
    check_secrecy,
    persist_alliance_integrity_state,
)
from backend.app.engine.modifiers import apply_modifier, tick_modifiers
from backend.app.engine.relationships import update_relationship
from backend.app.engine.similarity import get_similarity_bonus
from backend.app.engine.probability import weighted_random_select
from backend.app.models.alliance import Alliance
from backend.app.engine.emotion_regulation import current_composure, emotional_response
from backend.app.models.attributes import AttributeName
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.modifier import Modifier
from backend.app.models.relationship import RelationshipNetwork
from backend.db.queries import insert_event


@dataclass(frozen=True)
class SocialInteractionResult:
    """One resolved social interaction outcome and probability context."""

    houseguest_a_id: int
    houseguest_b_id: int
    positive_probability: float
    neutral_probability: float
    negative_probability: float
    outcome: str
    personal_affinity_delta: float
    trust_delta: float


def _normalize_relationship_scale(value: float) -> float:
    """Map relationship values from -100..100 to 0..1."""
    return max(0.0, min(1.0, (value + 100.0) / 200.0))


def _normalize_pair_ids(a_id: int, b_id: int) -> tuple[int, int]:
    """Return canonical (small, large) ids for pair lookups."""
    return (a_id, b_id) if a_id < b_id else (b_id, a_id)


def _lookup_similarity_bonus(
    houseguest_a_id: int,
    houseguest_b_id: int,
    similarity_bonuses: Mapping[tuple[int, int], float] | None,
    connection: sqlite3.Connection | None = None,
) -> float:
    """Return pair similarity bonus from map or DB."""
    if similarity_bonuses is not None:
        return float(similarity_bonuses.get(_normalize_pair_ids(houseguest_a_id, houseguest_b_id), 0.0))
    if connection is None:
        return 0.0
    return get_similarity_bonus(houseguest_a_id, houseguest_b_id, connection=connection)


def generate_daily_interactions(
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork,
    similarity_bonuses: Mapping[tuple[int, int], float] | None,
    *,
    rng: Random,
) -> list[tuple[Houseguest, Houseguest]]:
    """
    Build 2-4 pairings while limiting each houseguest to at most two interactions.
    """
    del relationships, similarity_bonuses  # Inputs retained for API consistency.
    active_houseguests = [houseguest for houseguest in houseguests if houseguest.status == HouseguestStatus.ACTIVE]
    if len(active_houseguests) < 2:
        return []

    max_pairs = min(4, (len(active_houseguests) * 2) // 2)
    min_pairs = min(2, max_pairs)
    pair_target = rng.randint(min_pairs, max_pairs)

    all_pairs = list(combinations(active_houseguests, 2))
    rng.shuffle(all_pairs)
    interaction_counts = {houseguest.id: 0 for houseguest in active_houseguests}
    selected_pairs: list[tuple[Houseguest, Houseguest]] = []

    for houseguest_a, houseguest_b in all_pairs:
        if len(selected_pairs) >= pair_target:
            break
        if interaction_counts[houseguest_a.id] >= 2 or interaction_counts[houseguest_b.id] >= 2:
            continue
        selected_pairs.append((houseguest_a, houseguest_b))
        interaction_counts[houseguest_a.id] += 1
        interaction_counts[houseguest_b.id] += 1

    # Guarantee at least two interactions when mathematically possible.
    if len(selected_pairs) < 2 and len(active_houseguests) >= 4:
        fallback_pairs = list(combinations(active_houseguests[:4], 2))
        for houseguest_a, houseguest_b in fallback_pairs:
            if len(selected_pairs) >= 2:
                break
            if interaction_counts[houseguest_a.id] >= 2 or interaction_counts[houseguest_b.id] >= 2:
                continue
            selected_pairs.append((houseguest_a, houseguest_b))
            interaction_counts[houseguest_a.id] += 1
            interaction_counts[houseguest_b.id] += 1

    return selected_pairs


def resolve_interaction(
    hg_a: Houseguest,
    hg_b: Houseguest,
    relationships: RelationshipNetwork,
    similarity_bonus: float,
    *,
    rng: Random,
    connection: sqlite3.Connection | None = None,
    season_id: int | None = None,
    week_id: int | None = None,
    day_number: int = 1,
) -> SocialInteractionResult:
    """
    Resolve one social interaction and apply small relationship deltas.
    """
    rel_a_to_b = relationships.get_relationship(hg_a.id, hg_b.id)
    rel_b_to_a = relationships.get_relationship(hg_b.id, hg_a.id)
    affinity_a = rel_a_to_b.personal_affinity if rel_a_to_b is not None else 0.0
    affinity_b = rel_b_to_a.personal_affinity if rel_b_to_a is not None else 0.0
    avg_affinity = (affinity_a + affinity_b) / 2.0
    affinity_adjustment = (avg_affinity / 100.0) * 0.20

    positive_probability = 0.40 + affinity_adjustment + similarity_bonus
    negative_probability = 0.30 - (affinity_adjustment * 0.70)
    positive_probability = max(0.05, min(0.90, positive_probability))
    negative_probability = max(0.05, min(0.90, negative_probability))
    neutral_probability = max(0.05, 1.0 - positive_probability - negative_probability)
    total = positive_probability + neutral_probability + negative_probability
    positive_probability /= total
    neutral_probability /= total
    negative_probability /= total

    outcome_id, _ = weighted_random_select(
        [(1, positive_probability), (2, negative_probability), (3, neutral_probability)],
        rng=rng,
    )

    personal_affinity_delta = 0.0
    trust_delta = 0.0
    outcome = "neutral"
    if outcome_id == 1:
        outcome = "positive"
        personal_affinity_delta = rng.uniform(1.0, 5.0)
        trust_delta = rng.uniform(0.0, 2.0)
    elif outcome_id == 2:
        outcome = "negative"
        personal_affinity_delta = -rng.uniform(1.0, 5.0)
        trust_delta = -rng.uniform(0.0, 2.0)

    if personal_affinity_delta != 0.0:
        update_relationship(
            hg_a.id,
            hg_b.id,
            "personal_affinity",
            personal_affinity_delta,
            relationships=relationships,
            connection=connection,
            season_id=season_id,
            week_id=week_id,
            day_number=day_number,
            reason=f"social_interaction_{outcome}",
            source_event_type="social_interaction",
        )
        update_relationship(
            hg_b.id,
            hg_a.id,
            "personal_affinity",
            personal_affinity_delta,
            relationships=relationships,
            connection=connection,
            season_id=season_id,
            week_id=week_id,
            day_number=day_number,
            reason=f"social_interaction_{outcome}",
            source_event_type="social_interaction",
        )
    if trust_delta != 0.0:
        update_relationship(
            hg_a.id,
            hg_b.id,
            "trust",
            trust_delta,
            relationships=relationships,
            connection=connection,
            season_id=season_id,
            week_id=week_id,
            day_number=day_number,
            reason=f"social_interaction_{outcome}",
            source_event_type="social_interaction",
        )
        update_relationship(
            hg_b.id,
            hg_a.id,
            "trust",
            trust_delta,
            relationships=relationships,
            connection=connection,
            season_id=season_id,
            week_id=week_id,
            day_number=day_number,
            reason=f"social_interaction_{outcome}",
            source_event_type="social_interaction",
        )

    return SocialInteractionResult(
        houseguest_a_id=hg_a.id,
        houseguest_b_id=hg_b.id,
        positive_probability=positive_probability,
        neutral_probability=neutral_probability,
        negative_probability=negative_probability,
        outcome=outcome,
        personal_affinity_delta=personal_affinity_delta,
        trust_delta=trust_delta,
    )


def _create_event(
    *,
    season_id: int,
    week_id: int | None,
    day_number: int,
    event_type: EventType,
    description: str,
    involved_ids: list[int],
    data: dict[str, object],
    connection: sqlite3.Connection | None,
) -> Event:
    """Create (and optionally persist) one event."""
    event_id: int | None = None
    if connection is not None:
        event_id = insert_event(
            connection=connection,
            season_id=season_id,
            week_id=week_id,
            day_number=day_number,
            event_type=event_type.value,
            description=description,
            involved_houseguests_json=json.dumps(involved_ids),
            data_json=json.dumps(data),
        )
    return Event(
        id=event_id,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        event_type=event_type,
        description=description,
        involved_houseguests=involved_ids,
        data=data,
    )


def argument_probability(
    trust_a: float, trust_b: float, composure_a: float, composure_b: float, outcome: str = "neutral"
) -> float:
    """One escalation roll. Either guest can cool a tense exchange."""
    spark = {"positive": 0.02, "neutral": 0.05, "negative": 0.20}[outcome]
    distrust = min(1.0, max(0.0, (-30.0 - min(trust_a, trust_b)) / 70.0))
    response = (emotional_response(composure_a) * emotional_response(composure_b)) ** 0.5
    return min(0.95, (spark + 0.45 * distrust) * response)


def check_argument_probability(
    hg_a: Houseguest,
    hg_b: Houseguest,
    relationships: RelationshipNetwork,
    *,
    rng: Random,
    connection: sqlite3.Connection | None = None,
    season_id: int | None = None,
    week_id: int | None = None,
    day_number: int = 1,
    outcome: str = "neutral",
) -> Event | None:
    """Run argument trigger check for a pair and apply fallout when triggered."""
    rel_a_to_b = relationships.get_relationship(hg_a.id, hg_b.id)
    rel_b_to_a = relationships.get_relationship(hg_b.id, hg_a.id)
    trust_a = rel_a_to_b.trust if rel_a_to_b is not None else 0.0
    trust_b = rel_b_to_a.trust if rel_b_to_a is not None else 0.0
    probability = argument_probability(
        trust_a, trust_b, current_composure(hg_a, connection), current_composure(hg_b, connection), outcome
    )
    if rng.random() >= probability:
        return None

    affinity_delta = -rng.uniform(8.0, 15.0)
    trust_delta = -rng.uniform(6.0, 12.0)
    update_relationship(
        hg_a.id,
        hg_b.id,
        "personal_affinity",
        affinity_delta,
        relationships=relationships,
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        reason="argument",
        source_event_type=EventType.ARGUMENT.value,
    )
    update_relationship(
        hg_b.id,
        hg_a.id,
        "personal_affinity",
        affinity_delta,
        relationships=relationships,
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        reason="argument",
        source_event_type=EventType.ARGUMENT.value,
    )
    update_relationship(
        hg_a.id,
        hg_b.id,
        "trust",
        trust_delta,
        relationships=relationships,
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        reason="argument",
        source_event_type=EventType.ARGUMENT.value,
    )
    update_relationship(
        hg_b.id,
        hg_a.id,
        "trust",
        trust_delta,
        relationships=relationships,
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        reason="argument",
        source_event_type=EventType.ARGUMENT.value,
    )

    if connection is not None:
        apply_modifier(hg_a.id, AttributeName.COMPOSURE, -5.0, 2, None, connection=connection)
        apply_modifier(hg_b.id, AttributeName.COMPOSURE, -5.0, 2, None, connection=connection)

    return _create_event(
        season_id=season_id or hg_a.season_id,
        week_id=week_id,
        day_number=day_number,
        event_type=EventType.ARGUMENT,
        description=f"{hg_a.name} and {hg_b.name} got into an argument.",
        involved_ids=[hg_a.id, hg_b.id],
        data={"probability": probability, "trust_delta": trust_delta, "affinity_delta": affinity_delta},
        connection=connection,
    )


def check_bonding_probability(
    hg_a: Houseguest,
    hg_b: Houseguest,
    relationships: RelationshipNetwork,
    *,
    rng: Random,
    connection: sqlite3.Connection | None = None,
    season_id: int | None = None,
    week_id: int | None = None,
    day_number: int = 1,
) -> Event | None:
    """Run bonding trigger check and apply gains when triggered."""
    rel_a_to_b = relationships.get_relationship(hg_a.id, hg_b.id)
    rel_b_to_a = relationships.get_relationship(hg_b.id, hg_a.id)
    affinity_a = rel_a_to_b.personal_affinity if rel_a_to_b is not None else 0.0
    affinity_b = rel_b_to_a.personal_affinity if rel_b_to_a is not None else 0.0
    empathy_a = hg_a.attributes.get(AttributeName.EMPATHY).effective_value
    empathy_b = hg_b.attributes.get(AttributeName.EMPATHY).effective_value

    affinity_factor = max(0.0, min(1.0, ((min(affinity_a, affinity_b) - 20.0) / 80.0)))
    empathy_factor = max(0.0, min(1.0, ((min(empathy_a, empathy_b) - 60.0) / 40.0)))
    bonding_probability = min(0.95, 0.05 + (affinity_factor * 0.40) + (empathy_factor * 0.45))
    if rng.random() > bonding_probability:
        return None

    affinity_delta = rng.uniform(10.0, 20.0)
    trust_delta = rng.uniform(5.0, 10.0)
    update_relationship(
        hg_a.id,
        hg_b.id,
        "personal_affinity",
        affinity_delta,
        relationships=relationships,
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        reason="bonding",
        source_event_type=EventType.BONDING.value,
    )
    update_relationship(
        hg_b.id,
        hg_a.id,
        "personal_affinity",
        affinity_delta,
        relationships=relationships,
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        reason="bonding",
        source_event_type=EventType.BONDING.value,
    )
    update_relationship(
        hg_a.id,
        hg_b.id,
        "trust",
        trust_delta,
        relationships=relationships,
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        reason="bonding",
        source_event_type=EventType.BONDING.value,
    )
    update_relationship(
        hg_b.id,
        hg_a.id,
        "trust",
        trust_delta,
        relationships=relationships,
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        reason="bonding",
        source_event_type=EventType.BONDING.value,
    )

    return _create_event(
        season_id=season_id or hg_a.season_id,
        week_id=week_id,
        day_number=day_number,
        event_type=EventType.BONDING,
        description=f"{hg_a.name} and {hg_b.name} bonded deeply.",
        involved_ids=[hg_a.id, hg_b.id],
        data={"probability": bonding_probability, "trust_delta": trust_delta, "affinity_delta": affinity_delta},
        connection=connection,
    )


def simulate_day(
    day_number: int,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork,
    similarity_bonuses: Mapping[tuple[int, int], float] | None,
    alliances: Sequence[Alliance],
    modifiers: Sequence[Modifier],
    *,
    rng: Random,
    connection: sqlite3.Connection | None = None,
    season_id: int | None = None,
    week_id: int | None = None,
    active_only_alliances: bool = False,
) -> list[Event]:
    """
    Simulate one day of social activity and return generated events.

    `active_only_alliances` leaves evicted houseguests out of every alliance
    check. Legacy seasons counted them as if still in the house.
    """
    alliance_house = (
        [houseguest for houseguest in houseguests if houseguest.status == HouseguestStatus.ACTIVE]
        if active_only_alliances
        else list(houseguests)
    )
    events: list[Event] = []
    interaction_pairs = generate_daily_interactions(
        houseguests=houseguests,
        relationships=relationships,
        similarity_bonuses=similarity_bonuses,
        rng=rng,
    )

    for hg_a, hg_b in interaction_pairs:
        similarity_bonus = _lookup_similarity_bonus(
            hg_a.id,
            hg_b.id,
            similarity_bonuses,
            connection=connection,
        )
        interaction_result = resolve_interaction(
            hg_a=hg_a,
            hg_b=hg_b,
            relationships=relationships,
            similarity_bonus=similarity_bonus,
            rng=rng,
            connection=connection,
            season_id=season_id or hg_a.season_id,
            week_id=week_id,
            day_number=day_number,
        )
        social_event = _create_event(
            season_id=season_id or hg_a.season_id,
            week_id=week_id,
            day_number=day_number,
            event_type=EventType.DIARY_ROOM,
            description=f"{hg_a.name} and {hg_b.name} had a {interaction_result.outcome} interaction.",
            involved_ids=[hg_a.id, hg_b.id],
            data={
                "positive_probability": interaction_result.positive_probability,
                "neutral_probability": interaction_result.neutral_probability,
                "negative_probability": interaction_result.negative_probability,
                "outcome": interaction_result.outcome,
            },
            connection=connection,
        )
        events.append(social_event)

        argument_event = check_argument_probability(
            hg_a,
            hg_b,
            relationships,
            outcome=interaction_result.outcome,
            rng=rng,
            connection=connection,
            season_id=season_id or hg_a.season_id,
            week_id=week_id,
            day_number=day_number,
        )
        if argument_event is not None:
            events.append(argument_event)

        bonding_event = check_bonding_probability(
            hg_a,
            hg_b,
            relationships,
            rng=rng,
            connection=connection,
            season_id=season_id or hg_a.season_id,
            week_id=week_id,
            day_number=day_number,
        )
        if bonding_event is not None:
            events.append(bonding_event)

    if connection is not None:
        tick_modifiers(modifiers, connection=connection)
        # Competitions later in this week use the in-memory guests.
        for guest in houseguests:
            guest.attributes.get(AttributeName.COMPOSURE).current_value = current_composure(guest, connection)

    week_number_for_day: int | None = None
    if connection is not None and week_id is not None:
        week_row = connection.execute(
            "SELECT week_number FROM weeks WHERE id = ?;",
            (week_id,),
        ).fetchone()
        if week_row is not None:
            week_number_for_day = int(week_row["week_number"])

    for alliance in alliances:
        if not alliance.is_active:
            continue
        if connection is None:
            continue
        check_secrecy(
            alliance=alliance,
            all_houseguests=alliance_house,
            relationships=relationships,
            connection=connection,
            rng=rng,
            day_number=day_number,
            week_id=week_id,
        )
        fracture_result = check_fracture(
            alliance=alliance,
            relationships=relationships,
            rng=rng,
            trust_threshold=45.0,
            houseguests=alliance_house,
        )
        if week_number_for_day is None:
            persist_alliance_integrity_state(alliance, connection=connection)
            continue
        apply_fracture_outcome(
            alliance=alliance,
            fracture_result=fracture_result,
            week_number=week_number_for_day,
            connection=connection,
            day_number=day_number,
            week_id=week_id,
        )

    if connection is not None and week_id is not None:
        if week_number_for_day is not None:
            week_number = week_number_for_day
            # Keep alliance formation trust-gated per roadmap while allowing
            # late-season flexibility as relationships evolve.
            formation_trust_threshold = max(18.0, 30.0 - ((week_number - 1) * 1.5))
            formation_attempts = check_alliance_formation_probability(
                houseguests=alliance_house,
                relationships=relationships,
                similarity_bonuses=similarity_bonuses,
                connection=connection,
                season_id=season_id or houseguests[0].season_id,
                week_number=week_number,
                rng=rng,
                trust_threshold=formation_trust_threshold,
                day_number=day_number,
                week_id=week_id,
            )
            if not any(attempt.formed_alliance_id is not None for attempt in formation_attempts):
                relaxed_threshold = max(12.0, formation_trust_threshold - 10.0)
                if relaxed_threshold < formation_trust_threshold:
                    check_alliance_formation_probability(
                        houseguests=alliance_house,
                        relationships=relationships,
                        similarity_bonuses=similarity_bonuses,
                        connection=connection,
                        season_id=season_id or houseguests[0].season_id,
                        week_number=week_number,
                        rng=rng,
                        trust_threshold=relaxed_threshold,
                        day_number=day_number,
                        week_id=week_id,
                    )

    return events


__all__ = [
    "SocialInteractionResult",
    "check_argument_probability",
    "check_bonding_probability",
    "generate_daily_interactions",
    "resolve_interaction",
    "simulate_day",
]
