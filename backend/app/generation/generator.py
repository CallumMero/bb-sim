"""Houseguest generation orchestrator."""

from __future__ import annotations

from pathlib import Path
import random
import sqlite3

from backend.app.database import transaction
from backend.app.generation.archetypes import ARCHETYPES, ArchetypeDefinition, get_archetype, get_random_archetype
from backend.app.generation.demographics import (
    NamePools,
    OccupationRecord,
    HometownRecord,
    generate_age,
    generate_hometown,
    generate_interests,
    generate_name,
    generate_occupation,
    load_hometowns,
    load_name_pools,
    load_occupations,
)
from backend.app.engine.correlation_matrix import ARCHETYPE_ANCHORS, CORRELATION_RULES
from backend.app.engine.correlations import ArchetypeAnchor
from backend.app.models.attributes import (
    MAX_ATTRIBUTE_VALUE,
    MIN_ATTRIBUTE_VALUE,
    Attribute,
    AttributeName,
    AttributeSet,
)
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.db.queries import insert_attribute, insert_houseguest

ATTRIBUTE_STDDEV_FACTOR = 0.15
MAX_ARCHETYPE_OCCURRENCES_PER_CAST = 2


def _clamp_attribute_value(value: int, minimum_value: int, maximum_value: int) -> int:
    """Clamp a value to an archetype range and global attribute bounds."""
    bounded_to_range = max(minimum_value, min(maximum_value, value))
    return max(
        int(MIN_ATTRIBUTE_VALUE),
        min(int(MAX_ATTRIBUTE_VALUE), bounded_to_range),
    )


def generate_attributes(
    archetype: ArchetypeDefinition, houseguest_id: int, rng: random.Random
) -> AttributeSet:
    """Generate a correlated AttributeSet for a houseguest using archetype ranges.

    Pipeline:
      1. Sample each attribute independently from its archetype normal distribution.
      2. Apply correlation nudges: each rule adjusts a target attribute based on
         the source attribute's deviation from its archetype midpoint.
      3. Clamp all values to archetype bounds and global [1, 100] limits.
    """
    # Step 1: Independent baseline sampling.
    raw_values: dict[AttributeName, float] = {}
    for attribute_name, (minimum_value, maximum_value) in archetype.attribute_ranges.items():
        range_width = maximum_value - minimum_value
        midpoint = (minimum_value + maximum_value) / 2.0
        stddev = max(1.0, range_width * ATTRIBUTE_STDDEV_FACTOR)
        raw_values[attribute_name] = rng.normalvariate(midpoint, stddev)

    # Step 2: Apply correlation nudges.
    anchor: ArchetypeAnchor = ARCHETYPE_ANCHORS.get(archetype.name, ArchetypeAnchor())
    adjusted_values: dict[AttributeName, float] = dict(raw_values)

    for rule in CORRELATION_RULES:
        if rule.source not in archetype.attribute_ranges or rule.target not in archetype.attribute_ranges:
            continue
        source_min, source_max = archetype.attribute_ranges[rule.source]
        source_half_range = max(1.0, (source_max - source_min) / 2.0)
        source_midpoint = (source_min + source_max) / 2.0
        source_deviation = (raw_values[rule.source] - source_midpoint) / source_half_range
        source_deviation = max(-1.0, min(1.0, source_deviation))
        nudge = rule.compute_nudge(source_deviation, rng) * anchor.correlation_scale
        adjusted_values[rule.target] = adjusted_values[rule.target] + nudge

    # Step 3: Clamp and build AttributeSet.
    attributes: dict[AttributeName, Attribute] = {}
    for attribute_name, (minimum_value, maximum_value) in archetype.attribute_ranges.items():
        clamped_value = _clamp_attribute_value(
            int(round(adjusted_values[attribute_name])), minimum_value, maximum_value
        )
        attributes[attribute_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=attribute_name,
            base_value=clamped_value,
            current_value=float(clamped_value),
        )
    return AttributeSet(attributes=attributes)


def _generate_houseguest_with_connection(
    connection: sqlite3.Connection,
    season_id: int,
    archetype_definition: ArchetypeDefinition,
    rng: random.Random,
    used_names: set[str],
    name_pools: NamePools,
    hometown_records: list[HometownRecord],
    occupation_records: list[OccupationRecord],
) -> Houseguest:
    """Generate and persist one houseguest using an existing database connection."""
    full_name = generate_name(rng=rng, used_names=used_names, name_pools=name_pools)
    age = generate_age(rng=rng)
    hometown_record = generate_hometown(rng=rng, hometowns=hometown_records)
    occupation_record = generate_occupation(rng=rng, occupations=occupation_records)
    _interests = generate_interests(rng=rng)

    hometown_label = f"{hometown_record['city']}, {hometown_record['state']}"
    occupation_title = occupation_record["title"]

    houseguest_id = insert_houseguest(
        connection=connection,
        season_id=season_id,
        name=full_name,
        age=age,
        hometown=hometown_label,
        occupation=occupation_title,
        archetype=archetype_definition.name,
        status=HouseguestStatus.ACTIVE.value,
        eviction_week=None,
        finish_position=None,
    )

    attribute_set = generate_attributes(
        archetype=archetype_definition,
        houseguest_id=houseguest_id,
        rng=rng,
    )

    for attribute in attribute_set.attributes.values():
        insert_attribute(
            connection=connection,
            houseguest_id=houseguest_id,
            stat_name=attribute.stat_name.value,
            base_value=attribute.base_value,
            current_value=attribute.current_value,
        )

    return Houseguest(
        id=houseguest_id,
        season_id=season_id,
        name=full_name,
        age=age,
        hometown=hometown_label,
        occupation=occupation_title,
        archetype=archetype_definition.name,
        status=HouseguestStatus.ACTIVE,
        eviction_week=None,
        finish_position=None,
        attributes=attribute_set,
    )


def generate_houseguest(
    season_id: int,
    archetype: str | None = None,
    rng: random.Random | None = None,
    used_names: set[str] | None = None,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
) -> Houseguest:
    """Generate one houseguest and persist it to SQLite."""
    random_generator = rng or random.Random()
    used_name_pool = used_names if used_names is not None else set()
    name_pools = load_name_pools()
    hometown_records = load_hometowns()
    occupation_records = load_occupations()

    archetype_definition = (
        get_archetype(archetype) if archetype is not None else get_random_archetype(rng=random_generator)
    )

    if connection is not None:
        return _generate_houseguest_with_connection(
            connection=connection,
            season_id=season_id,
            archetype_definition=archetype_definition,
            rng=random_generator,
            used_names=used_name_pool,
            name_pools=name_pools,
            hometown_records=hometown_records,
            occupation_records=occupation_records,
        )

    with transaction(db_path=db_path) as managed_connection:
        return _generate_houseguest_with_connection(
            connection=managed_connection,
            season_id=season_id,
            archetype_definition=archetype_definition,
            rng=random_generator,
            used_names=used_name_pool,
            name_pools=name_pools,
            hometown_records=hometown_records,
            occupation_records=occupation_records,
        )


def _select_cast_archetype(
    rng: random.Random, archetype_counts: dict[str, int]
) -> ArchetypeDefinition:
    """Select a weighted archetype while honoring max-duplicate constraint."""
    eligible_names = [
        name
        for name, count in archetype_counts.items()
        if count < MAX_ARCHETYPE_OCCURRENCES_PER_CAST
    ]
    if not eligible_names:
        raise ValueError("No eligible archetypes remain under cast diversity constraints.")
    return get_random_archetype(rng=rng, allowed_names=eligible_names)


def generate_cast(
    season_id: int,
    count: int,
    rng: random.Random | None = None,
    db_path: str | Path | None = None,
) -> list[Houseguest]:
    """Generate and persist a full season cast with archetype diversity."""
    if count <= 0:
        raise ValueError("Cast count must be positive.")
    if count > len(ARCHETYPES) * MAX_ARCHETYPE_OCCURRENCES_PER_CAST:
        raise ValueError(
            "Requested cast size exceeds archetype diversity limits "
            f"({MAX_ARCHETYPE_OCCURRENCES_PER_CAST} max per archetype)."
        )

    random_generator = rng or random.Random()
    used_names: set[str] = set()
    name_pools = load_name_pools()
    hometown_records = load_hometowns()
    occupation_records = load_occupations()
    archetype_counts = {name: 0 for name in ARCHETYPES.keys()}
    cast: list[Houseguest] = []

    with transaction(db_path=db_path) as connection:
        for _ in range(count):
            selected_archetype = _select_cast_archetype(
                rng=random_generator,
                archetype_counts=archetype_counts,
            )
            houseguest = _generate_houseguest_with_connection(
                connection=connection,
                season_id=season_id,
                archetype_definition=selected_archetype,
                rng=random_generator,
                used_names=used_names,
                name_pools=name_pools,
                hometown_records=hometown_records,
                occupation_records=occupation_records,
            )
            archetype_counts[selected_archetype.name] += 1
            cast.append(houseguest)

    return cast
