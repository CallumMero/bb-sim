"""Tests for Section 5 houseguest generation."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import random

import pytest

from backend.app.generation import generator
from backend.app.database import get_connection, transaction
from backend.app.generation.archetypes import classify, secondary_label
from backend.app.generation.generator import generate_cast, generate_houseguest
from backend.app.models.attributes import AttributeName
from backend.db.migrations import init_database
from backend.db.queries import get_attributes_by_houseguest, get_houseguests_by_season, insert_season


def _create_season(db_path: Path, name: str, *, houseguest_count: int = 14) -> int:
    """Create and return a season id for tests."""
    with transaction(db_path=db_path) as connection:
        return insert_season(
            connection=connection,
            name=name,
            status="setup",
            houseguest_count=houseguest_count,
            config_json="{}",
            current_week=0,
        )


def test_generate_cast_persists_and_respects_constraints(tmp_path: Path) -> None:
    """generate_cast should satisfy all core Section 5 cast constraints."""
    db_path = tmp_path / "generation.db"
    init_database(str(db_path))
    season_id = _create_season(db_path, "Cast Validation")

    cast = generate_cast(
        season_id=season_id,
        count=14,
        rng=random.Random(12345),
        db_path=db_path,
    )

    assert len(cast) == 14
    assert len({houseguest.name for houseguest in cast}) == 14

    for houseguest in cast:
        assert len(houseguest.attributes.attributes) == 18
        for attribute in houseguest.attributes.attributes.values():
            assert 1 <= attribute.base_value <= 100
            assert 1.0 <= attribute.current_value <= 100.0

    cast_by_id = {houseguest.id: houseguest for houseguest in cast}
    with get_connection(db_path=db_path) as connection:
        stored_houseguests = get_houseguests_by_season(connection, season_id)
        assert len(stored_houseguests) == 14

        for stored_houseguest in stored_houseguests:
            stored_attributes = get_attributes_by_houseguest(connection, stored_houseguest["id"])
            assert len(stored_attributes) == 18

            attribute_by_name = {row["stat_name"]: row for row in stored_attributes}
            expected_houseguest = cast_by_id[stored_houseguest["id"]]
            scores = {name: expected_houseguest.attributes.get(name).base_value for name in AttributeName}
            primary, secondary = classify(scores)
            assert stored_houseguest["archetype"] == expected_houseguest.archetype == primary
            assert secondary_label(scores, primary) == secondary != primary
            for attribute_name in AttributeName:
                persisted_row = attribute_by_name[attribute_name.value]
                expected_attribute = expected_houseguest.attributes.get(attribute_name)
                assert persisted_row["base_value"] == expected_attribute.base_value
                assert float(persisted_row["current_value"]) == expected_attribute.current_value


def test_single_and_cast_classify_after_capping(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "order.db"
    init_database(str(db_path))
    season_id = _create_season(db_path, "Order")
    base = dict.fromkeys(AttributeName, 50.0)
    base.update({AttributeName.CREATIVITY: -8.25, AttributeName.ADAPTABILITY: 120.5})
    expected = dict.fromkeys(AttributeName, 50)
    expected.update({AttributeName.CREATIVITY: 1, AttributeName.ADAPTABILITY: 100})
    labels = []

    def inspect_scores(scores):
        assert scores == expected
        assert all(isinstance(value, int) for value in scores.values())
        labels.append(classify(scores))
        return labels[-1]

    monkeypatch.setattr(generator, "draw_base", lambda rng: base)
    monkeypatch.setattr(generator, "classify", inspect_scores)
    guest = generate_houseguest(season_id, rng=random.Random(5), db_path=db_path)
    cast = generate_cast(season_id, 3, rng=random.Random(10), db_path=db_path)
    assert labels == [classify(expected)] * 4
    assert all(item.archetype == labels[0][0] for item in [guest, *cast])


def test_legacy_label_cannot_constrain_rookie_or_shift_rng(tmp_path: Path) -> None:
    db_path = tmp_path / "description.db"
    init_database(str(db_path))
    signatures = set()
    for label in (None, "COMP_BEAST", "STRATEGIST"):
        season_id = _create_season(db_path, str(label))
        rng = random.Random(77)
        guest = generate_houseguest(season_id, archetype=label, rng=rng, db_path=db_path)
        scores = {name: guest.attributes.get(name).base_value for name in AttributeName}
        assert guest.archetype == classify(scores)[0]
        signatures.add((guest.name, guest.age, guest.hometown, guest.occupation, guest.archetype,
                        tuple(scores.values()), rng.random()))
    assert len(signatures) == 1


def test_generate_cast_seed_determinism(tmp_path: Path) -> None:
    """Two generate_cast calls with the same seed must produce identical attribute signatures."""
    db_a = tmp_path / "det_a.db"
    db_b = tmp_path / "det_b.db"
    for db_path in (db_a, db_b):
        init_database(str(db_path))
        with transaction(db_path=db_path) as connection:
            insert_season(connection=connection, name="Det", status="setup", houseguest_count=14, config_json="{}", current_week=0)

    cast_a = generate_cast(season_id=1, count=14, rng=random.Random(99), db_path=db_a)
    cast_b = generate_cast(season_id=1, count=14, rng=random.Random(99), db_path=db_b)

    for hg_a, hg_b in zip(cast_a, cast_b):
        for attr_name in AttributeName:
            assert hg_a.attributes.get(attr_name).base_value == hg_b.attributes.get(attr_name).base_value, (
                f"Mismatch on {attr_name.value} for {hg_a.name}"
            )


def test_generate_cast_allows_unbounded_archetype_repeats(tmp_path: Path) -> None:
    """Large casts should allow repeated archetypes beyond two occurrences."""
    db_path = tmp_path / "unbounded_archetypes.db"
    init_database(str(db_path))
    season_id = _create_season(db_path, "Unbounded Archetypes", houseguest_count=24)

    cast = generate_cast(
        season_id=season_id,
        count=24,
        rng=random.Random(4242),
        db_path=db_path,
    )

    assert len(cast) == 24
    archetype_counts = Counter(houseguest.archetype for houseguest in cast)
    assert max(archetype_counts.values()) >= 3


def test_generation_varies_across_multiple_runs(tmp_path: Path) -> None:
    """Repeated generation should produce non-identical attribute signatures."""
    db_path = tmp_path / "variation.db"
    init_database(str(db_path))

    signatures: set[tuple[int, ...]] = set()
    for run_index, seed in enumerate((11, 22, 33), start=1):
        season_id = _create_season(db_path, f"Variation {run_index}")
        houseguest = generate_houseguest(
            season_id=season_id,
            rng=random.Random(seed),
            used_names=set(),
            db_path=db_path,
        )
        signature = tuple(
            houseguest.attributes.get(attribute_name).base_value for attribute_name in AttributeName
        )
        signatures.add(signature)

    assert len(signatures) > 1
