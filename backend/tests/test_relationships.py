"""Tests for relationship models."""

from __future__ import annotations

from pathlib import Path
import random

import pytest

from backend.app.database import transaction
from backend.app.engine.relationships import (
    apply_event_to_relationships,
    get_archetype_compatibility,
    initialize_relationships,
    update_relationship,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import (
    PERSONAL_AFFINITY_WEIGHT,
    STRATEGIC_ASSESSMENT_WEIGHT,
    TRUST_WEIGHT,
    Relationship,
    RelationshipNetwork,
)
from backend.db.migrations import init_database
from backend.db.queries import insert_houseguest, insert_season


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Return a complete 18-attribute set for test setup."""
    attributes: dict[AttributeName, Attribute] = {}
    for attribute_name in AttributeName:
        attributes[attribute_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=attribute_name,
            base_value=50,
            current_value=50.0,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(houseguest_id: int, archetype: str, season_id: int = 1) -> Houseguest:
    """Return a baseline houseguest for relationship engine tests."""
    return Houseguest(
        id=houseguest_id,
        season_id=season_id,
        name=f"Houseguest {houseguest_id}",
        age=25 + (houseguest_id % 10),
        hometown="Vancouver, BC",
        occupation="Engineer",
        archetype=archetype,
        attributes=_build_attribute_set(houseguest_id),
    )


def test_relationship_overall_sentiment_uses_weighted_average() -> None:
    """overall_sentiment should combine all scales with configured weights."""
    relationship = Relationship(
        houseguest_a_id=1,
        houseguest_b_id=2,
        personal_affinity=50.0,
        strategic_assessment=-30.0,
        trust=70.0,
    )
    expected = (
        50.0 * PERSONAL_AFFINITY_WEIGHT
        + (-30.0) * STRATEGIC_ASSESSMENT_WEIGHT
        + 70.0 * TRUST_WEIGHT
    )
    assert relationship.overall_sentiment == expected


def test_relationship_network_get_mutual_trust_returns_average() -> None:
    """RelationshipNetwork should average trust in both directions."""
    network = RelationshipNetwork(
        season_id=1,
        relationships=[
            Relationship(
                houseguest_a_id=1,
                houseguest_b_id=2,
                personal_affinity=10.0,
                strategic_assessment=5.0,
                trust=60.0,
            ),
            Relationship(
                houseguest_a_id=2,
                houseguest_b_id=1,
                personal_affinity=15.0,
                strategic_assessment=8.0,
                trust=40.0,
            ),
        ],
    )

    assert network.get_mutual_trust(1, 2) == 50.0


def test_initialize_relationships_creates_182_directed_rows_for_14_houseguests() -> None:
    """Section 8: 14 houseguests should produce 14 * 13 directed relationships."""
    archetypes = [
        "COMP_BEAST",
        "MANIPULATOR",
        "FLOATER",
        "STRATEGIST",
        "SOCIAL_BUTTERFLY",
        "WILDCARD",
        "SHOWMANCE",
        "UNDERDOG",
        "VILLAIN",
    ]
    houseguests = [
        _build_houseguest(houseguest_id=index + 1, archetype=archetypes[index % len(archetypes)])
        for index in range(14)
    ]

    network = initialize_relationships(houseguests, rng=random.Random(2026))
    assert len(network.relationships) == 14 * 13


def test_initialize_relationships_is_asymmetric_for_a_pair() -> None:
    """A->B and B->A values should not be forced identical."""
    houseguests = [
        _build_houseguest(1, "SOCIAL_BUTTERFLY"),
        _build_houseguest(2, "MANIPULATOR"),
        _build_houseguest(3, "STRATEGIST"),
    ]
    network = initialize_relationships(houseguests, rng=random.Random(99))

    relationship_1_to_2 = network.get_relationship(1, 2)
    relationship_2_to_1 = network.get_relationship(2, 1)
    assert relationship_1_to_2 is not None
    assert relationship_2_to_1 is not None
    assert (
        relationship_1_to_2.trust != relationship_2_to_1.trust
        or relationship_1_to_2.strategic_assessment != relationship_2_to_1.strategic_assessment
        or relationship_1_to_2.personal_affinity != relationship_2_to_1.personal_affinity
    )


def test_update_relationship_clamps_at_bounds() -> None:
    """Section 8: update_relationship should clamp values to -100/+100."""
    network = RelationshipNetwork(
        season_id=1,
        relationships=[
            Relationship(
                houseguest_a_id=1,
                houseguest_b_id=2,
                personal_affinity=0.0,
                strategic_assessment=0.0,
                trust=95.0,
            )
        ],
    )

    update_relationship(1, 2, "trust", 50.0, relationships=network)
    assert network.get_relationship(1, 2) is not None
    assert network.get_relationship(1, 2).trust == 100.0  # type: ignore[union-attr]

    update_relationship(1, 2, "trust", -250.0, relationships=network)
    assert network.get_relationship(1, 2).trust == -100.0  # type: ignore[union-attr]


def test_update_relationship_persists_changes_when_connection_is_provided(tmp_path: Path) -> None:
    """Relationship updates should persist to SQLite when a DB connection is supplied."""
    db_path = tmp_path / "relationship_persistence.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Relationship Persistence",
            status="setup",
            houseguest_count=2,
            config_json="{}",
            current_week=1,
        )
        houseguest_a_id = insert_houseguest(
            connection=connection,
            season_id=season_id,
            name="Rel A",
            age=30,
            hometown="Vancouver, BC",
            occupation="Engineer",
            archetype="STRATEGIST",
        )
        houseguest_b_id = insert_houseguest(
            connection=connection,
            season_id=season_id,
            name="Rel B",
            age=27,
            hometown="Seattle, WA",
            occupation="Teacher",
            archetype="UNDERDOG",
        )
        houseguests = [
            _build_houseguest(houseguest_a_id, "STRATEGIST", season_id=season_id),
            _build_houseguest(houseguest_b_id, "UNDERDOG", season_id=season_id),
        ]
        network = initialize_relationships(
            houseguests,
            rng=random.Random(12),
            connection=connection,
            season_id=season_id,
        )
        original_row = connection.execute(
            """
            SELECT trust FROM relationships
            WHERE houseguest_a_id = ? AND houseguest_b_id = ?;
            """,
            (houseguest_a_id, houseguest_b_id),
        ).fetchone()
        assert original_row is not None

        updated = update_relationship(
            houseguest_a_id,
            houseguest_b_id,
            "trust",
            8.5,
            relationships=network,
            connection=connection,
            season_id=season_id,
            reason="persistence_test",
        )

        persisted_row = connection.execute(
            """
            SELECT trust FROM relationships
            WHERE houseguest_a_id = ? AND houseguest_b_id = ?;
            """,
            (houseguest_a_id, houseguest_b_id),
        ).fetchone()
        assert persisted_row is not None
        assert float(persisted_row["trust"]) == pytest.approx(updated.trust, abs=1e-10)


def test_apply_event_to_relationships_nomination_reduces_nominee_trust_in_hoh() -> None:
    """NOMINATION should reduce nominee->HoH trust by the configured range."""
    houseguests = [
        _build_houseguest(1, "STRATEGIST"),
        _build_houseguest(2, "UNDERDOG"),
        _build_houseguest(3, "FLOATER"),
    ]
    network = initialize_relationships(houseguests, rng=random.Random(7))
    before = network.get_relationship(2, 1).trust  # type: ignore[union-attr]

    event = Event(
        season_id=1,
        week_id=1,
        day_number=1,
        event_type=EventType.NOMINATION,
        description="HoH nomination ceremony",
        involved_houseguests=[1, 2],
        data={"hoh_id": 1, "nominee_ids": [2]},
    )

    updates_applied = apply_event_to_relationships(
        event=event,
        houseguests=houseguests,
        relationships=network,
        rng=random.Random(1),
    )
    after = network.get_relationship(2, 1).trust  # type: ignore[union-attr]

    assert updates_applied == 3
    assert after < before
    assert (after - before) <= -20.0


def test_archetype_compatibility_matrix_varies_by_pairing() -> None:
    """Different archetype pairings should produce different compatibility values."""
    social_manipulator = get_archetype_compatibility("SOCIAL_BUTTERFLY", "MANIPULATOR")
    comp_comp = get_archetype_compatibility("COMP_BEAST", "COMP_BEAST")
    strategist_wildcard = get_archetype_compatibility("STRATEGIST", "WILDCARD")

    assert social_manipulator == pytest.approx(0.30, abs=1e-10)
    assert comp_comp == pytest.approx(-0.20, abs=1e-10)
    assert strategist_wildcard == pytest.approx(-0.40, abs=1e-10)
    assert len({social_manipulator, comp_comp, strategist_wildcard}) == 3


def test_relationship_changes_are_logged_to_events_table(tmp_path: Path) -> None:
    """All relationship updates should create relationship_change events in SQLite."""
    db_path = tmp_path / "relationships_events.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Relationship Logging",
            status="setup",
            houseguest_count=2,
            config_json="{}",
            current_week=1,
        )
        houseguest_a_id = insert_houseguest(
            connection=connection,
            season_id=season_id,
            name="Log A",
            age=31,
            hometown="Portland, OR",
            occupation="Designer",
            archetype="STRATEGIST",
        )
        houseguest_b_id = insert_houseguest(
            connection=connection,
            season_id=season_id,
            name="Log B",
            age=26,
            hometown="Calgary, AB",
            occupation="Nurse",
            archetype="UNDERDOG",
        )
        houseguests = [
            _build_houseguest(houseguest_a_id, "STRATEGIST", season_id=season_id),
            _build_houseguest(houseguest_b_id, "UNDERDOG", season_id=season_id),
        ]
        network = initialize_relationships(
            houseguests,
            rng=random.Random(5),
            connection=connection,
            season_id=season_id,
        )

        nomination_event = Event(
            season_id=season_id,
            week_id=None,
            day_number=1,
            event_type=EventType.NOMINATION,
            description="Nomination ceremony",
            involved_houseguests=[houseguest_a_id, houseguest_b_id],
            data={"hoh_id": houseguest_a_id, "nominee_ids": [houseguest_b_id]},
        )
        updates_applied = apply_event_to_relationships(
            event=nomination_event,
            houseguests=houseguests,
            relationships=network,
            rng=random.Random(2),
            connection=connection,
        )
        assert updates_applied == 3

        rows = list(
            connection.execute(
                "SELECT * FROM events WHERE season_id = ? AND event_type = 'relationship_change' ORDER BY id ASC;",
                (season_id,),
            )
        )
        assert len(rows) == updates_applied
