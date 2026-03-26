"""Relationship engine for the three-scale social graph."""

from __future__ import annotations

import json
import sqlite3
from random import Random
from typing import Literal, Sequence

from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import (
    RELATIONSHIP_MAX_VALUE,
    RELATIONSHIP_MIN_VALUE,
    Relationship,
    RelationshipNetwork,
)
from backend.db.queries import (
    insert_event,
    insert_relationship as insert_relationship_row,
    update_relationship as update_relationship_row,
)

RelationshipScale = Literal["personal_affinity", "strategic_assessment", "trust"]

_DEFAULT_COMPATIBILITY: float = 0.0
_RAW_ARCHETYPE_COMPATIBILITY_MATRIX: dict[tuple[str, str], float] = {
    ("SOCIAL_BUTTERFLY", "MANIPULATOR"): 0.30,
    ("COMP_BEAST", "COMP_BEAST"): -0.20,
    ("STRATEGIST", "WILDCARD"): -0.40,
    ("STRATEGIST", "MANIPULATOR"): 0.25,
    ("STRATEGIST", "FLOATER"): 0.20,
    ("SOCIAL_BUTTERFLY", "SHOWMANCE"): 0.35,
    ("FLOATER", "SHOWMANCE"): 0.15,
    ("UNDERDOG", "SOCIAL_BUTTERFLY"): 0.18,
    ("UNDERDOG", "COMP_BEAST"): -0.10,
    ("VILLAIN", "MANIPULATOR"): 0.10,
    ("VILLAIN", "SOCIAL_BUTTERFLY"): -0.25,
    ("VILLAIN", "UNDERDOG"): -0.30,
    ("SHOWMANCE", "MANIPULATOR"): -0.15,
    ("WILDCARD", "COMP_BEAST"): -0.15,
    ("FLOATER", "FLOATER"): 0.10,
    ("STRATEGIST", "STRATEGIST"): -0.05,
}
_ARCHETYPE_COMPATIBILITY_MATRIX: dict[tuple[str, str], float] = {
    tuple(sorted((pair[0].strip().upper(), pair[1].strip().upper()))): value
    for pair, value in _RAW_ARCHETYPE_COMPATIBILITY_MATRIX.items()
}


def _clamp_relationship_value(value: float) -> float:
    """Clamp one relationship scale value to allowed bounds."""
    return max(RELATIONSHIP_MIN_VALUE, min(RELATIONSHIP_MAX_VALUE, value))


def _pair_key(archetype_a: str, archetype_b: str) -> tuple[str, str]:
    """Return a canonical pair key for symmetric compatibility lookup."""
    normalized_a = archetype_a.strip().upper()
    normalized_b = archetype_b.strip().upper()
    return tuple(sorted((normalized_a, normalized_b)))


def get_archetype_compatibility(archetype_a: str, archetype_b: str) -> float:
    """Return a compatibility score in the range -1.0 to +1.0."""
    key = _pair_key(archetype_a, archetype_b)
    if key in _ARCHETYPE_COMPATIBILITY_MATRIX:
        return _ARCHETYPE_COMPATIBILITY_MATRIX[key]

    # Mild defaults for unknown pairings keep initialization stable.
    if key[0] == key[1]:
        return 0.05
    return _DEFAULT_COMPATIBILITY


def _initial_personal_affinity(compatibility: float, rng: Random) -> float:
    """Generate initial personal affinity from compatibility sign."""
    if compatibility > 0:
        return rng.uniform(5.0, 15.0)
    if compatibility < 0:
        return rng.uniform(-15.0, -5.0)
    return rng.uniform(-3.0, 3.0)


def initialize_relationships(
    houseguests: Sequence[Houseguest],
    rng: Random | None = None,
    *,
    connection: sqlite3.Connection | None = None,
    season_id: int | None = None,
) -> RelationshipNetwork:
    """
    Initialize the full directed relationship network for a cast.

    For each unordered pair (A, B), creates both A->B and B->A entries.
    """
    random_generator = rng or Random()
    relationships: list[Relationship] = []

    if houseguests and season_id is None:
        season_id = houseguests[0].season_id

    for source in houseguests:
        for target in houseguests:
            if source.id == target.id:
                continue

            compatibility = get_archetype_compatibility(source.archetype, target.archetype)
            relationship = Relationship(
                houseguest_a_id=source.id,
                houseguest_b_id=target.id,
                personal_affinity=_initial_personal_affinity(compatibility, random_generator),
                strategic_assessment=random_generator.uniform(-5.0, 5.0),
                trust=random_generator.uniform(-5.0, 5.0),
            )
            relationships.append(relationship)

            if connection is not None:
                if season_id is None:
                    raise ValueError("season_id is required when persisting initialized relationships.")
                insert_relationship_row(
                    connection=connection,
                    season_id=season_id,
                    houseguest_a_id=relationship.houseguest_a_id,
                    houseguest_b_id=relationship.houseguest_b_id,
                    personal_affinity=relationship.personal_affinity,
                    strategic_assessment=relationship.strategic_assessment,
                    trust=relationship.trust,
                )

    return RelationshipNetwork(season_id=season_id, relationships=relationships)


def _log_relationship_change(
    *,
    connection: sqlite3.Connection | None,
    season_id: int,
    week_id: int | None,
    day_number: int,
    source_id: int,
    target_id: int,
    scale: RelationshipScale,
    delta: float,
    old_value: float,
    new_value: float,
    reason: str,
    source_event_type: str | None,
) -> None:
    """Persist one relationship change event when a DB connection is available."""
    if connection is None:
        return

    insert_event(
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        event_type="relationship_change",
        description=(
            f"Relationship change: {source_id}->{target_id} {scale} "
            f"{old_value:.2f}->{new_value:.2f} ({delta:+.2f})"
        ),
        involved_houseguests_json=json.dumps([source_id, target_id]),
        data_json=json.dumps(
            {
                "source_houseguest_id": source_id,
                "target_houseguest_id": target_id,
                "scale": scale,
                "delta": delta,
                "old_value": old_value,
                "new_value": new_value,
                "reason": reason,
                "source_event_type": source_event_type,
            }
        ),
    )


def update_relationship(
    a_id: int,
    b_id: int,
    scale: RelationshipScale,
    delta: float,
    *,
    relationships: RelationshipNetwork,
    connection: sqlite3.Connection | None = None,
    season_id: int | None = None,
    week_id: int | None = None,
    day_number: int = 1,
    reason: str = "manual_update",
    source_event_type: str | None = None,
) -> Relationship:
    """
    Apply a relationship delta for one directed pair and one scale.

    Values are clamped to the range -100..100.
    """
    relationship = relationships.get_relationship(a_id, b_id)
    if relationship is None:
        raise ValueError(f"Relationship {a_id}->{b_id} was not found in network.")

    if scale not in {"personal_affinity", "strategic_assessment", "trust"}:
        raise ValueError("scale must be one of: personal_affinity, strategic_assessment, trust.")

    old_value = float(getattr(relationship, scale))
    new_value = _clamp_relationship_value(old_value + float(delta))
    setattr(relationship, scale, new_value)

    resolved_season_id = season_id if season_id is not None else relationships.season_id
    if connection is not None:
        if resolved_season_id is None:
            raise ValueError("season_id is required to log relationship changes to the events table.")
        updated_rows = update_relationship_row(
            connection=connection,
            houseguest_a_id=a_id,
            houseguest_b_id=b_id,
            personal_affinity=relationship.personal_affinity,
            strategic_assessment=relationship.strategic_assessment,
            trust=relationship.trust,
        )
        if updated_rows == 0:
            # Keep DB and in-memory state aligned even if this pair was not
            # pre-seeded in the relationships table.
            insert_relationship_row(
                connection=connection,
                season_id=resolved_season_id,
                houseguest_a_id=a_id,
                houseguest_b_id=b_id,
                personal_affinity=relationship.personal_affinity,
                strategic_assessment=relationship.strategic_assessment,
                trust=relationship.trust,
            )
        _log_relationship_change(
            connection=connection,
            season_id=resolved_season_id,
            week_id=week_id,
            day_number=day_number,
            source_id=a_id,
            target_id=b_id,
            scale=scale,
            delta=float(delta),
            old_value=old_value,
            new_value=new_value,
            reason=reason,
            source_event_type=source_event_type,
        )

    return relationship


def _normalize_event_type(event: Event) -> str:
    """Return a lowercase event type identifier string."""
    if isinstance(event.event_type, EventType):
        return event.event_type.value
    return str(event.event_type).strip().lower()


def _as_list(value: object) -> list[int]:
    """Normalize scalar/list event fields into a list of int ids."""
    if value is None:
        return []
    if isinstance(value, list):
        return [int(item) for item in value]
    return [int(value)]


def _nomination_updates(
    event: Event,
    relationships: RelationshipNetwork,
    rng: Random,
    connection: sqlite3.Connection | None,
) -> int:
    """Apply nomination-ceremony relationship penalties."""
    hoh_id = event.data.get("hoh_id")
    nominee_ids = _as_list(event.data.get("nominee_ids"))
    if not nominee_ids and "nominee_id" in event.data:
        nominee_ids = _as_list(event.data.get("nominee_id"))
    if hoh_id is None:
        return 0

    update_count = 0
    for nominee_id in nominee_ids:
        update_relationship(
            nominee_id,
            int(hoh_id),
            "trust",
            -rng.uniform(20.0, 40.0),
            relationships=relationships,
            connection=connection,
            season_id=event.season_id,
            week_id=event.week_id,
            day_number=event.day_number,
            reason="nominated_by_hoh",
            source_event_type="nomination",
        )
        update_count += 1
        update_relationship(
            nominee_id,
            int(hoh_id),
            "strategic_assessment",
            -rng.uniform(15.0, 25.0),
            relationships=relationships,
            connection=connection,
            season_id=event.season_id,
            week_id=event.week_id,
            day_number=event.day_number,
            reason="nominated_by_hoh",
            source_event_type="nomination",
        )
        update_count += 1
        update_relationship(
            nominee_id,
            int(hoh_id),
            "personal_affinity",
            -rng.uniform(5.0, 15.0),
            relationships=relationships,
            connection=connection,
            season_id=event.season_id,
            week_id=event.week_id,
            day_number=event.day_number,
            reason="nominated_by_hoh",
            source_event_type="nomination",
        )
        update_count += 1

    return update_count


def _veto_updates(
    event: Event,
    relationships: RelationshipNetwork,
    rng: Random,
    connection: sqlite3.Connection | None,
) -> int:
    """Apply saved-by-veto relationship boosts."""
    saved_id = event.data.get("saved_id")
    veto_user_id = event.data.get("veto_user_id")
    if saved_id is None or veto_user_id is None:
        return 0

    update_relationship(
        int(saved_id),
        int(veto_user_id),
        "trust",
        rng.uniform(15.0, 25.0),
        relationships=relationships,
        connection=connection,
        season_id=event.season_id,
        week_id=event.week_id,
        day_number=event.day_number,
        reason="saved_by_veto",
        source_event_type="veto_ceremony",
    )
    update_relationship(
        int(saved_id),
        int(veto_user_id),
        "personal_affinity",
        rng.uniform(10.0, 20.0),
        relationships=relationships,
        connection=connection,
        season_id=event.season_id,
        week_id=event.week_id,
        day_number=event.day_number,
        reason="saved_by_veto",
        source_event_type="veto_ceremony",
    )
    return 2


def _betrayal_updates(
    event: Event,
    relationships: RelationshipNetwork,
    rng: Random,
    connection: sqlite3.Connection | None,
) -> int:
    """Apply vote betrayal penalties."""
    betrayer_id = event.data.get("betrayer_id")
    betrayed_id = event.data.get("betrayed_id")
    betrayal_type = str(event.data.get("betrayal_type", "vote")).lower()
    if betrayer_id is None or betrayed_id is None or betrayal_type != "vote":
        return 0

    update_relationship(
        int(betrayed_id),
        int(betrayer_id),
        "trust",
        -rng.uniform(30.0, 50.0),
        relationships=relationships,
        connection=connection,
        season_id=event.season_id,
        week_id=event.week_id,
        day_number=event.day_number,
        reason="vote_betrayal",
        source_event_type="betrayal",
    )
    update_relationship(
        int(betrayed_id),
        int(betrayer_id),
        "strategic_assessment",
        -rng.uniform(20.0, 35.0),
        relationships=relationships,
        connection=connection,
        season_id=event.season_id,
        week_id=event.week_id,
        day_number=event.day_number,
        reason="vote_betrayal",
        source_event_type="betrayal",
    )
    return 2


def _kept_promise_updates(
    event: Event,
    relationships: RelationshipNetwork,
    rng: Random,
    connection: sqlite3.Connection | None,
) -> int:
    """Apply trust gain when a houseguest keeps a vote promise."""
    promiser_id = event.data.get("promiser_id")
    beneficiary_id = event.data.get("beneficiary_id")
    kept_promise = bool(event.data.get("kept_promise", False))
    if promiser_id is None or beneficiary_id is None or not kept_promise:
        return 0

    update_relationship(
        int(beneficiary_id),
        int(promiser_id),
        "trust",
        rng.uniform(5.0, 10.0),
        relationships=relationships,
        connection=connection,
        season_id=event.season_id,
        week_id=event.week_id,
        day_number=event.day_number,
        reason="kept_vote_promise",
        source_event_type="eviction",
    )
    return 1


def _competition_updates(
    event: Event,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork,
    connection: sqlite3.Connection | None,
) -> int:
    """Apply strategic threat shifts after a comp win."""
    winner_id = event.data.get("winner_id")
    if winner_id is None:
        return 0

    update_count = 0
    winner_id_int = int(winner_id)
    for houseguest in houseguests:
        if houseguest.id == winner_id_int:
            continue
        relationship = relationships.get_relationship(houseguest.id, winner_id_int)
        if relationship is None:
            continue

        # Existing strategic score influences the threat shift:
        # ally-like score -> closer to -5, threat-like score -> closer to -15.
        existing = relationship.strategic_assessment
        threat_factor = (100.0 - (existing + 100.0) / 2.0) / 100.0
        delta = -(5.0 + (10.0 * threat_factor))
        update_relationship(
            houseguest.id,
            winner_id_int,
            "strategic_assessment",
            delta,
            relationships=relationships,
            connection=connection,
            season_id=event.season_id,
            week_id=event.week_id,
            day_number=event.day_number,
            reason="competition_threat_shift",
            source_event_type="competition",
        )
        update_count += 1

    return update_count


def apply_event_to_relationships(
    event: Event,
    houseguests: Sequence[Houseguest],
    relationships: RelationshipNetwork,
    *,
    rng: Random | None = None,
    connection: sqlite3.Connection | None = None,
) -> int:
    """
    Apply event-driven relationship impacts and return number of updates applied.
    """
    random_generator = rng or Random()
    event_type = _normalize_event_type(event)

    updates_applied = 0
    if event_type == EventType.NOMINATION.value:
        updates_applied += _nomination_updates(event, relationships, random_generator, connection)
    elif event_type == EventType.VETO_CEREMONY.value:
        updates_applied += _veto_updates(event, relationships, random_generator, connection)
    elif event_type == EventType.BETRAYAL.value:
        updates_applied += _betrayal_updates(event, relationships, random_generator, connection)
    elif event_type == EventType.EVICTION.value:
        updates_applied += _kept_promise_updates(event, relationships, random_generator, connection)
    elif event_type == EventType.COMPETITION.value:
        updates_applied += _competition_updates(event, houseguests, relationships, connection)

    return updates_applied


__all__ = [
    "RelationshipScale",
    "apply_event_to_relationships",
    "get_archetype_compatibility",
    "initialize_relationships",
    "update_relationship",
]
