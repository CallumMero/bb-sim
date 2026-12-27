"""Tests for Section 5 houseguest generation."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import random

from backend.app.database import get_connection, transaction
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
            for attribute_name in AttributeName:
                persisted_row = attribute_by_name[attribute_name.value]
                expected_attribute = expected_houseguest.attributes.get(attribute_name)
                assert persisted_row["base_value"] == expected_attribute.base_value
                assert float(persisted_row["current_value"]) == expected_attribute.current_value


def test_generate_houseguest_labels_follow_scores(tmp_path: Path) -> None:
    """Legacy label hints cannot control scores or classification."""
    db_path = tmp_path / "comp_beast.db"
    init_database(str(db_path))
    season_id = _create_season(db_path, "Comp Beast Validation")

    houseguest = generate_houseguest(
        season_id=season_id,
        archetype="COMP_BEAST",
        rng=random.Random(77),
        used_names=set(),
        db_path=db_path,
    )

    from backend.app.generation.archetypes import rank_labels

    scores = {n: a.base_value for n, a in houseguest.attributes.attributes.items()}
    assert [houseguest.archetype, houseguest.secondary_archetype] == rank_labels(scores)[:2]
    other = generate_houseguest(season_id, "VILLAIN", random.Random(77), db_path=db_path)
    assert other.archetype == houseguest.archetype
    assert scores == {n: a.base_value for n, a in other.attributes.attributes.items()}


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
            archetype="STRATEGIST",
            rng=random.Random(seed),
            used_names=set(),
            db_path=db_path,
        )
        signature = tuple(
            houseguest.attributes.get(attribute_name).base_value for attribute_name in AttributeName
        )
        signatures.add(signature)

    assert len(signatures) > 1


def test_swapping_cast_labels_preserves_gameplay(tmp_path: Path) -> None:
    from backend.app.engine.season_manager import create_season
    from backend.tests.season_helpers import copy_save, play_out, rows

    baseline = tmp_path / "original.db"
    create_season({"houseguest_count": 12, "seed": 84}, db_path=baseline)
    changed = copy_save(baseline, tmp_path / "relabeled.db")
    with transaction(db_path=changed) as connection:
        connection.execute("UPDATE houseguests SET archetype = 'VILLAIN'")
    assert play_out(baseline)["winner_id"] == play_out(changed)["winner_id"]
    for query in (
        "SELECT id, eviction_week, finish_position FROM houseguests ORDER BY id",
        "SELECT * FROM votes ORDER BY id",
        "SELECT houseguest_a_id, houseguest_b_id, personal_affinity, strategic_assessment, trust FROM relationships ORDER BY id",
    ):
        assert [tuple(r) for r in rows(baseline, query)] == [tuple(r) for r in rows(changed, query)]
