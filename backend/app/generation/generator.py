"""Houseguest generation orchestrator."""

from __future__ import annotations

from pathlib import Path
import random
import sqlite3
from typing import Sequence

from backend.app.database import transaction
from backend.app.generation.archetypes import ArchetypeDefinition, rank_labels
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
from backend.app.engine.correlation_matrix import CORRELATION_RULES
from backend.app.engine.correlations import CorrelationRule
from backend.app.models.attributes import (
    Attribute,
    AttributeName,
    AttributeSet,
)
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.db.queries import insert_attribute, insert_houseguest

# Each tuple is published atomically. Inputs within a cycle use the original
# draw. Other inputs see completed upstream groups, including coin modifiers.
A = AttributeName
GROUPS = (
    (A.STRENGTH, A.INTELLIGENCE),
    (A.MEMORY, A.GAME_AWARENESS, A.PERSUASION, A.ENDURANCE, A.AGILITY, A.STAMINA),
    (A.EMPATHY, A.LOYALTY, A.DECEPTIVENESS),
    (A.FOCUS, A.COMPOSURE),
)


def draw_base(rng: random.Random) -> dict[A, float]:
    return {name: rng.normalvariate(50, 20) for name in A}


def combine(changes: list[tuple[int, float]]) -> float:
    """Rank both signs together. A lower rule ID wins a magnitude tie."""
    ordered = sorted(changes, key=lambda pair: (-abs(pair[1]), pair[0]))
    return sum(delta / 2**index for index, (_, delta) in enumerate(ordered))


def apply_correlations(
    base: dict[A, float], rng: random.Random, age: int | None,
    *, rules: Sequence[CorrelationRule] = CORRELATION_RULES,
    trace: dict[int, float] | None = None,
) -> dict[A, float]:
    """Evaluate exactly once per rule, in stable ID order within each group."""
    values = base.copy()
    for group in GROUPS:
        incoming: dict[A, list[tuple[int, float]]] = {stat: [] for stat in group}
        for number, rule in enumerate(rules, 1):
            if rule.target not in incoming:
                continue
            delta = rule.compute_nudge(
                source_value=values[rule.source], generated_values=values, age=age, rng=rng
            )
            incoming[rule.target].append((number, delta))
            if trace is not None:
                trace[number] = delta
        for stat, changes in incoming.items():
            values[stat] += combine(changes)
    return values


def final_scores(values: dict[A, float]) -> dict[A, int]:
    return {name: max(1, min(100, round(value))) for name, value in values.items()}


def _attributes(scores: dict[A, int], houseguest_id: int) -> AttributeSet:
    return AttributeSet(attributes={
        name: Attribute(houseguest_id=houseguest_id, stat_name=name, base_value=value, current_value=value)
        for name, value in scores.items()
    })


def generate_attributes(
    archetype: ArchetypeDefinition | None, houseguest_id: int, rng: random.Random, *, age: int | None = None
) -> AttributeSet:
    """Keep the legacy argument for callers, without letting it affect scores."""
    del archetype
    return _attributes(final_scores(apply_correlations(draw_base(rng), rng, age)), houseguest_id)


def _generate_houseguest_with_connection(
    connection: sqlite3.Connection,
    season_id: int,
    rng: random.Random,
    used_names: set[str],
    name_pools: NamePools,
    hometown_records: list[HometownRecord],
    occupation_records: list[OccupationRecord],
    preferred_name: str | None = None,
) -> Houseguest:
    """Generate and persist one houseguest using an existing database connection."""
    normalized_preferred_name = (preferred_name or "").strip()
    if normalized_preferred_name and normalized_preferred_name not in used_names:
        full_name = normalized_preferred_name
        used_names.add(full_name)
    else:
        full_name = generate_name(rng=rng, used_names=used_names, name_pools=name_pools)
    age = generate_age(rng=rng)
    hometown_record = generate_hometown(rng=rng, hometowns=hometown_records)
    occupation_record = generate_occupation(rng=rng, occupations=occupation_records)
    _interests = generate_interests(rng=rng)

    hometown_label = f"{hometown_record['city']}, {hometown_record['state']}"
    occupation_title = occupation_record["title"]

    scores = final_scores(apply_correlations(draw_base(rng), rng, age))
    primary = rank_labels(scores)[0]
    houseguest_id = insert_houseguest(
        connection=connection,
        season_id=season_id,
        name=full_name,
        age=age,
        hometown=hometown_label,
        occupation=occupation_title,
        archetype=primary,
        status=HouseguestStatus.ACTIVE.value,
        eviction_week=None,
        finish_position=None,
    )

    attribute_set = _attributes(scores, houseguest_id)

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
        archetype=primary,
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
    preferred_name: str | None = None,
) -> Houseguest:
    """Generate one houseguest and persist it to SQLite."""
    random_generator = rng or random.Random()
    used_name_pool = used_names if used_names is not None else set()
    name_pools = load_name_pools()
    hometown_records = load_hometowns()
    occupation_records = load_occupations()

    del archetype  # Retained for call compatibility only.

    if connection is not None:
        return _generate_houseguest_with_connection(
            connection=connection,
            season_id=season_id,
            rng=random_generator,
            used_names=used_name_pool,
            name_pools=name_pools,
            hometown_records=hometown_records,
            occupation_records=occupation_records,
            preferred_name=preferred_name,
        )

    with transaction(db_path=db_path) as managed_connection:
        return _generate_houseguest_with_connection(
            connection=managed_connection,
            season_id=season_id,
            rng=random_generator,
            used_names=used_name_pool,
            name_pools=name_pools,
            hometown_records=hometown_records,
            occupation_records=occupation_records,
            preferred_name=preferred_name,
        )


def generate_cast(
    season_id: int,
    count: int,
    rng: random.Random | None = None,
    db_path: str | Path | None = None,
    preferred_names: Sequence[str] | None = None,
) -> list[Houseguest]:
    """Generate and persist a full season cast with descriptive labels assigned after scoring."""
    if count <= 0:
        raise ValueError("Cast count must be positive.")

    random_generator = rng or random.Random()
    used_names: set[str] = set()
    name_pools = load_name_pools()
    hometown_records = load_hometowns()
    occupation_records = load_occupations()
    cast: list[Houseguest] = []

    with transaction(db_path=db_path) as connection:
        preferred_name_list = list(preferred_names) if preferred_names is not None else []
        for index in range(count):
            preferred_name = preferred_name_list[index] if index < len(preferred_name_list) else None
            houseguest = _generate_houseguest_with_connection(
                connection=connection,
                season_id=season_id,
                rng=random_generator,
                used_names=used_names,
                name_pools=name_pools,
                hometown_records=hometown_records,
                occupation_records=occupation_records,
                preferred_name=preferred_name,
            )
            cast.append(houseguest)

    return cast
