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
from backend.app.engine.correlation_matrix import (
    ARCHETYPE_ANCHORS,
    ARCHETYPE_PRIMARY_ANCHORS,
    CORRELATION_FIRST_PASS_RULES,
    CORRELATION_SECOND_PASS_RULES,
    CORRELATION_THIRD_PASS_RULES,
    SPEC_CORRELATION_CLUSTERS,
)
from backend.app.engine.correlations import (
    ArchetypeAnchor,
    BellCurveCorrelation,
    CoinFlipCorrelation,
    CorrelationRule,
    StandardCorrelation,
)
from backend.app.models.attributes import (
    MAX_ATTRIBUTE_VALUE,
    MIN_ATTRIBUTE_VALUE,
    Attribute,
    AttributeName,
    AttributeSet,
)
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.db.queries import insert_attribute, insert_houseguest

ATTRIBUTE_STDDEV_FACTOR = 0.50
MULTIPLE_CORRELATION_RULE = "strongest"
MAX_ARCHETYPE_OCCURRENCES_PER_CAST = 2


def _clamp_attribute_value(value: int, minimum_value: int, maximum_value: int) -> int:
    """Clamp a value to an archetype range and global attribute bounds."""
    bounded_to_range = max(minimum_value, min(maximum_value, value))
    return max(
        int(MIN_ATTRIBUTE_VALUE),
        min(int(MAX_ATTRIBUTE_VALUE), bounded_to_range),
    )


def _sample_archetype_value(
    minimum_value: int,
    maximum_value: int,
    *,
    rng: random.Random,
) -> float:
    """Sample one independent archetype value using spec SD scaling."""
    range_width = maximum_value - minimum_value
    midpoint = (minimum_value + maximum_value) / 2.0
    stddev = max(1.0, range_width * ATTRIBUTE_STDDEV_FACTOR)
    return rng.normalvariate(midpoint, stddev)


def _pick_nudge_to_apply(nudges: list[float]) -> float:
    """Apply strongest pull by absolute magnitude (spec rule)."""
    if not nudges:
        return 0.0
    if MULTIPLE_CORRELATION_RULE == "strongest":
        return max(nudges, key=abs)
    return sum(nudges) / len(nudges)


def _compute_rule_nudge(
    rule: CorrelationRule,
    *,
    source_value: float,
    rng: random.Random,
    generated_values: dict[AttributeName, float],
    archetype_name: str,
    age: int | None,
) -> float:
    """Compute nudge for any rule type with shared context."""
    if isinstance(rule, (StandardCorrelation, BellCurveCorrelation, CoinFlipCorrelation)):
        return rule.compute_nudge(
            source_value=source_value,
            rng=rng,
            generated_values=generated_values,
            archetype_name=archetype_name,
            age=age,
        )
    raise TypeError(f"Unsupported correlation rule type: {type(rule)!r}")


def generate_attributes(
    archetype: ArchetypeDefinition,
    houseguest_id: int,
    rng: random.Random,
    *,
    age: int | None = None,
) -> AttributeSet:
    """Generate a correlated AttributeSet using anchor-first, ordered pass logic."""
    anchor: ArchetypeAnchor = ARCHETYPE_ANCHORS.get(archetype.name, ArchetypeAnchor())
    available_attributes = [attribute_name for attribute_name in AttributeName if attribute_name in archetype.attribute_ranges]
    primary_anchors = [
        attribute_name
        for attribute_name in ARCHETYPE_PRIMARY_ANCHORS.get(archetype.name, ())
        if attribute_name in archetype.attribute_ranges
    ]
    if not primary_anchors:
        primary_anchors = available_attributes[:3]
    anchor_set = set(primary_anchors)

    # Step 1: Generate anchor stats first.
    generated_values: dict[AttributeName, float] = {}
    for attribute_name in primary_anchors:
        minimum_value, maximum_value = archetype.attribute_ranges[attribute_name]
        generated_values[attribute_name] = _sample_archetype_value(
            minimum_value,
            maximum_value,
            rng=rng,
        )

    # Step 2: Generate all remaining stats independently.
    remaining_attributes = [attribute_name for attribute_name in available_attributes if attribute_name not in anchor_set]
    for attribute_name in remaining_attributes:
        minimum_value, maximum_value = archetype.attribute_ranges[attribute_name]
        generated_values[attribute_name] = _sample_archetype_value(
            minimum_value,
            maximum_value,
            rng=rng,
        )

    adjusted_values: dict[AttributeName, float] = dict(generated_values)

    # Step 3: First pass (anchor-driven same-cluster standard + bell-curve).
    for target in remaining_attributes:
        nudges: list[float] = []
        for rule in CORRELATION_FIRST_PASS_RULES:
            if rule.target != target:
                continue
            if rule.source not in adjusted_values:
                continue
            if rule.source not in anchor_set:
                continue
            if SPEC_CORRELATION_CLUSTERS.get(rule.source) != SPEC_CORRELATION_CLUSTERS.get(rule.target):
                continue
            nudges.append(
                _compute_rule_nudge(
                    rule,
                    source_value=adjusted_values[rule.source],
                    rng=rng,
                    generated_values=adjusted_values,
                    archetype_name=archetype.name,
                    age=age,
                )
                * anchor.correlation_scale
            )
        adjusted_values[target] += _pick_nudge_to_apply(nudges)

    # Step 4: Second pass (cross-cluster standard correlations).
    for target in remaining_attributes:
        nudges = []
        for rule in CORRELATION_SECOND_PASS_RULES:
            if rule.target != target:
                continue
            if rule.source not in adjusted_values:
                continue
            if SPEC_CORRELATION_CLUSTERS.get(rule.source) == SPEC_CORRELATION_CLUSTERS.get(rule.target):
                continue
            nudges.append(
                _compute_rule_nudge(
                    rule,
                    source_value=adjusted_values[rule.source],
                    rng=rng,
                    generated_values=adjusted_values,
                    archetype_name=archetype.name,
                    age=age,
                )
                * anchor.correlation_scale
            )
        adjusted_values[target] += _pick_nudge_to_apply(nudges)

    # Step 5: Third pass (character-driven coin-flips).
    for target in remaining_attributes:
        nudges = []
        for rule in CORRELATION_THIRD_PASS_RULES:
            if rule.target != target:
                continue
            if rule.source not in adjusted_values:
                continue
            nudges.append(
                _compute_rule_nudge(
                    rule,
                    source_value=adjusted_values[rule.source],
                    rng=rng,
                    generated_values=adjusted_values,
                    archetype_name=archetype.name,
                    age=age,
                )
                * anchor.correlation_scale
            )
        adjusted_values[target] += _pick_nudge_to_apply(nudges)

    # Step 6: Clamp and build AttributeSet.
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
        age=age,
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
