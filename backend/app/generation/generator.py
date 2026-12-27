"""Houseguest generation orchestrator."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
import random
import sqlite3
from typing import Sequence

from backend.app.database import transaction
from backend.app.engine.correlation_matrix import CORRELATION_RULES, FORMER_PHYSICAL_RULES
from backend.app.engine.correlations import CoinFlipCorrelation
from backend.app.generation.archetypes import classify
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
from backend.app.models.attributes import (
    MAX_ATTRIBUTE_VALUE,
    MIN_ATTRIBUTE_VALUE,
    Attribute,
    AttributeName,
    AttributeSet,
)
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.db.queries import insert_attribute, insert_houseguest

@dataclass(frozen=True)
class ScoreResult:
    """Intermediate values for auditing one profile. Only final scores are persisted."""

    raw: dict[AttributeName, float]
    rounded: dict[AttributeName, int]
    final: dict[AttributeName, int]
    effects: dict[int, float]
    applied: dict[int, float]


def draw_base(rng: random.Random) -> dict[AttributeName, float]:
    return {name: rng.normalvariate(50.0, 20.0) for name in AttributeName}


# Publish a stage only after all its effects have been computed. Cycles therefore
# read original values within the stage and adjusted values from earlier stages.
_STAGES = (
    (AttributeName.STRENGTH, AttributeName.INTELLIGENCE, AttributeName.PERSUASION),
    (AttributeName.MEMORY, AttributeName.GAME_AWARENESS, AttributeName.ENDURANCE,
     AttributeName.AGILITY, AttributeName.STAMINA),
    # Rule 16 reads adjusted Intelligence and Game Awareness, but original Loyalty.
    (AttributeName.EMPATHY, AttributeName.LOYALTY, AttributeName.DECEPTIVENESS, AttributeName.FOCUS),
    (AttributeName.COMPOSURE,),
)
_INCOMING = {
    name: tuple(i for i, rule in enumerate(CORRELATION_RULES, 1) if rule.target == name)
    for name in AttributeName
}
_COIN_RULES = tuple(i for i, rule in enumerate(CORRELATION_RULES, 1) if isinstance(rule, CoinFlipCorrelation))


def _diminish(effects: Mapping[int, float]) -> dict[int, float]:
    """Rank both signs together. Earlier matrix entries win exact ties."""
    ranked = sorted(effects, key=lambda i: (-abs(effects[i]), i))
    return {i: effects[i] / (2 ** rank) for rank, i in enumerate(ranked)}


def resolve_scores(
    base: Mapping[AttributeName, float],
    rng: random.Random,
    *,
    age: int | None,
    former_physical: bool = False,
) -> ScoreResult:
    """Resolve a complete base draw. The former physical range is for matched diagnostics only."""
    rules = FORMER_PHYSICAL_RULES if former_physical else CORRELATION_RULES
    # Bind draws by rule number before traversal, including no-effect branches.
    intensities = [rng.random() for _ in rules]
    coins = {i: rng.random() for i in _COIN_RULES}
    raw = dict(base)
    effects: dict[int, float] = {}
    applied: dict[int, float] = {}
    for stage in _STAGES:
        updates: dict[AttributeName, float] = {}
        for target in stage:
            incoming: dict[int, float] = {}
            for i in _INCOMING[target]:
                rule = rules[i - 1]
                roll = intensities[i - 1]
                if isinstance(rule, CoinFlipCorrelation):
                    incoming[i] = rule.effect(raw, roll, coins[i], age)
                else:
                    incoming[i] = rule.effect(raw, roll)
            weighted = _diminish(incoming)
            effects.update(incoming)
            applied.update(weighted)
            updates[target] = base[target] + sum(weighted.values())
        raw.update(updates)

    rounded = {name: round(value) for name, value in raw.items()}
    final = {
        name: max(int(MIN_ATTRIBUTE_VALUE), min(int(MAX_ATTRIBUTE_VALUE), value))
        for name, value in rounded.items()
    }
    return ScoreResult(raw, rounded, final, effects, applied)


def _attribute_set(houseguest_id: int, scores: Mapping[AttributeName, int]) -> AttributeSet:
    return AttributeSet(attributes={
        name: Attribute(houseguest_id=houseguest_id, stat_name=name, base_value=value, current_value=float(value))
        for name, value in scores.items()
    })


def generate_attributes(
    houseguest_id: int, rng: random.Random, *, age: int | None = None
) -> AttributeSet:
    """Generate a complete attribute set for a known houseguest ID."""
    return _attribute_set(houseguest_id, resolve_scores(draw_base(rng), rng, age=age).final)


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

    scores = resolve_scores(draw_base(rng), rng, age=age).final
    primary, _ = classify(scores)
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

    attribute_set = _attribute_set(houseguest_id, scores)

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
    """Generate a rookie. The legacy archetype argument cannot constrain a profile."""
    del archetype
    random_generator = rng or random.Random()
    used_name_pool = used_names if used_names is not None else set()
    name_pools = load_name_pools()
    hometown_records = load_hometowns()
    occupation_records = load_occupations()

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
    """Generate and persist a full season cast without label quotas."""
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
