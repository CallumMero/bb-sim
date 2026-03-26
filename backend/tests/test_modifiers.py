"""Tests for Section 14 temporary modifier system."""

from __future__ import annotations

from pathlib import Path
import random

import pytest

from backend.app.database import transaction
from backend.app.engine.modifiers import (
    apply_event_modifiers,
    apply_modifier,
    get_active_modifiers,
    tick_modifiers,
)
from backend.app.models.attributes import AttributeName
from backend.app.models.event import Event, EventType
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.db.migrations import init_database
from backend.db.queries import insert_attribute, insert_event, insert_houseguest, insert_relationship, insert_season


def _insert_houseguest_with_attributes(
    *,
    connection,
    season_id: int,
    name: str,
    adaptability: int,
) -> int:
    """Insert one houseguest with full 18 attributes and configurable adaptability."""
    houseguest_id = insert_houseguest(
        connection=connection,
        season_id=season_id,
        name=name,
        age=30,
        hometown="Seattle, WA",
        occupation="Engineer",
        archetype="STRATEGIST",
    )
    for stat_name in AttributeName:
        value = adaptability if stat_name == AttributeName.ADAPTABILITY else 50
        insert_attribute(
            connection=connection,
            houseguest_id=houseguest_id,
            stat_name=stat_name.value,
            base_value=value,
            current_value=float(value),
        )
    return houseguest_id


def _get_attribute_current_value(connection, houseguest_id: int, stat_name: AttributeName) -> float:
    """Fetch one attribute current_value."""
    row = connection.execute(
        """
        SELECT current_value
        FROM attributes
        WHERE houseguest_id = ? AND stat_name = ?;
        """,
        (houseguest_id, stat_name.value),
    ).fetchone()
    if row is None:
        raise ValueError("attribute row missing")
    return float(row["current_value"])


def test_apply_modifier_sets_expected_decay_and_updates_current_value(tmp_path: Path) -> None:
    """-15 over 3 days should produce -5/day decay and immediate value update."""
    db_path = tmp_path / "modifier_apply.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Modifiers", "active", 1, "{}", 1)
        houseguest_id = _insert_houseguest_with_attributes(
            connection=connection,
            season_id=season_id,
            name="HG1",
            adaptability=50,
        )
        modifier = apply_modifier(
            houseguest_id=houseguest_id,
            stat_name=AttributeName.COMPOSURE,
            magnitude=-15.0,
            duration_days=3,
            source_event_id=None,
            connection=connection,
        )

        assert modifier.decay_per_day == pytest.approx(-5.0, abs=1e-10)
        current_value = _get_attribute_current_value(connection, houseguest_id, AttributeName.COMPOSURE)
        assert current_value == pytest.approx(35.0, abs=1e-10)


def test_tick_modifiers_removes_modifier_after_full_duration(tmp_path: Path) -> None:
    """After three ticks, a 3-day modifier should be removed."""
    db_path = tmp_path / "modifier_tick.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Tick", "active", 1, "{}", 1)
        houseguest_id = _insert_houseguest_with_attributes(
            connection=connection,
            season_id=season_id,
            name="HG1",
            adaptability=50,
        )
        apply_modifier(
            houseguest_id=houseguest_id,
            stat_name=AttributeName.FOCUS,
            magnitude=-9.0,
            duration_days=3,
            source_event_id=None,
            connection=connection,
        )

        for _ in range(3):
            active_modifiers = get_active_modifiers(houseguest_id, connection=connection)
            tick_modifiers(active_modifiers, connection=connection)

        assert get_active_modifiers(houseguest_id, connection=connection) == []


def test_high_adaptability_recovers_faster_than_low_adaptability(tmp_path: Path) -> None:
    """Higher adaptability should produce faster decay/recovery."""
    db_path = tmp_path / "modifier_adaptability.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Adapt", "active", 2, "{}", 1)
        high_id = _insert_houseguest_with_attributes(
            connection=connection,
            season_id=season_id,
            name="High",
            adaptability=80,
        )
        low_id = _insert_houseguest_with_attributes(
            connection=connection,
            season_id=season_id,
            name="Low",
            adaptability=30,
        )

        apply_modifier(high_id, AttributeName.COMPOSURE, -20.0, 4, None, connection=connection)
        apply_modifier(low_id, AttributeName.COMPOSURE, -20.0, 4, None, connection=connection)

        high_mod = get_active_modifiers(high_id, connection=connection)[0]
        low_mod = get_active_modifiers(low_id, connection=connection)[0]
        tick_modifiers([high_mod, low_mod], connection=connection)

        high_current = _get_attribute_current_value(connection, high_id, AttributeName.COMPOSURE)
        low_current = _get_attribute_current_value(connection, low_id, AttributeName.COMPOSURE)
        assert high_current > low_current


def test_blindsided_event_applies_composure_focus_and_trust_effects(tmp_path: Path) -> None:
    """Blindside handling should apply COMPOSURE/FOCUS modifiers and Trust hit."""
    db_path = tmp_path / "modifier_blindside.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Blindside", "active", 2, "{}", 1)
        target_id = _insert_houseguest_with_attributes(
            connection=connection,
            season_id=season_id,
            name="Target",
            adaptability=50,
        )
        other_id = _insert_houseguest_with_attributes(
            connection=connection,
            season_id=season_id,
            name="Other",
            adaptability=50,
        )
        week_id = int(
            connection.execute(
                "INSERT INTO weeks (season_id, week_number, status) VALUES (?, 1, 'active');",
                (season_id,),
            ).lastrowid
        )
        insert_relationship(connection, season_id, target_id, other_id, 10.0, 5.0, 25.0)
        insert_relationship(connection, season_id, other_id, target_id, 10.0, 5.0, 25.0)
        network = RelationshipNetwork(
            season_id=season_id,
            relationships=[
                Relationship(
                    houseguest_a_id=target_id,
                    houseguest_b_id=other_id,
                    personal_affinity=10.0,
                    strategic_assessment=5.0,
                    trust=25.0,
                ),
                Relationship(
                    houseguest_a_id=other_id,
                    houseguest_b_id=target_id,
                    personal_affinity=10.0,
                    strategic_assessment=5.0,
                    trust=25.0,
                ),
            ],
        )

        event_id = insert_event(
            connection=connection,
            season_id=season_id,
            week_id=week_id,
            day_number=5,
            event_type=EventType.BETRAYAL.value,
            description="Blindside eviction",
            involved_houseguests_json=f"[{target_id}, {other_id}]",
            data_json='{"is_blindside": true}',
        )
        event = Event(
            id=event_id,
            season_id=season_id,
            week_id=week_id,
            day_number=5,
            event_type=EventType.BETRAYAL,
            description="Blindside eviction",
            involved_houseguests=[target_id, other_id],
            data={
                "is_blindside": True,
                "blindsided_houseguest_id": target_id,
                "trust_targets": [other_id],
                "duration_days": 3,
            },
        )
        result = apply_event_modifiers(
            event=event,
            connection=connection,
            rng=random.Random(1),
            relationships=network,
        )

        active_modifiers = get_active_modifiers(target_id, connection=connection)
        stat_names = {modifier.stat_name for modifier in active_modifiers}
        assert AttributeName.COMPOSURE in stat_names
        assert AttributeName.FOCUS in stat_names
        assert result.trust_updates == 1
        updated_relationship = network.get_relationship(target_id, other_id)
        assert updated_relationship is not None
        assert updated_relationship.trust == pytest.approx(15.0, abs=1e-10)


def test_current_value_reflects_sum_of_active_modifiers_and_cleans_after_expiry(tmp_path: Path) -> None:
    """Current value should track active sums and reset when modifiers expire."""
    db_path = tmp_path / "modifier_sum_cleanup.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Sum", "active", 1, "{}", 1)
        houseguest_id = _insert_houseguest_with_attributes(
            connection=connection,
            season_id=season_id,
            name="HG1",
            adaptability=50,
        )

        apply_modifier(houseguest_id, AttributeName.STRENGTH, +5.0, 2, None, connection=connection)
        apply_modifier(houseguest_id, AttributeName.STRENGTH, -2.0, 2, None, connection=connection)
        current_value = _get_attribute_current_value(connection, houseguest_id, AttributeName.STRENGTH)
        assert current_value == pytest.approx(53.0, abs=1e-10)

        apply_modifier(houseguest_id, AttributeName.ENDURANCE, +10.0, 1, None, connection=connection)
        active_endurance = get_active_modifiers(houseguest_id, connection=connection)
        tick_modifiers(active_endurance, connection=connection)
        endurance_value = _get_attribute_current_value(connection, houseguest_id, AttributeName.ENDURANCE)
        assert endurance_value == pytest.approx(50.0, abs=1e-10)
