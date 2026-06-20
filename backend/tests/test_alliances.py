"""Tests for the Section 10 alliance formation and management engine."""

from __future__ import annotations

from pathlib import Path
import random

import pytest

from backend.app.database import transaction
from backend.app.engine.alliances import (
    check_alliance_formation_probability,
    check_secrecy,
    dissolve_alliance,
    form_alliance,
)
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.db.migrations import init_database
from backend.db.queries import insert_houseguest, insert_season


def _build_attribute_set(
    houseguest_id: int,
    overrides: dict[AttributeName, float] | None = None,
) -> AttributeSet:
    """Return a complete 18-attribute set with optional value overrides."""
    attributes: dict[AttributeName, Attribute] = {}
    override_map = overrides or {}
    for attribute_name in AttributeName:
        value = float(override_map.get(attribute_name, 50.0))
        attributes[attribute_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=attribute_name,
            base_value=int(round(value)),
            current_value=value,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(
    *,
    houseguest_id: int,
    season_id: int,
    name: str,
    age: int = 28,
    hometown: str = "Vancouver, BC",
    occupation: str = "Software Engineer",
    archetype: str = "STRATEGIST",
    attribute_overrides: dict[AttributeName, float] | None = None,
) -> Houseguest:
    """Return a houseguest model for alliance tests."""
    return Houseguest(
        id=houseguest_id,
        season_id=season_id,
        name=name,
        age=age,
        hometown=hometown,
        occupation=occupation,
        archetype=archetype,
        attributes=_build_attribute_set(houseguest_id, overrides=attribute_overrides),
    )


def _insert_houseguests_for_test(
    *,
    connection,
    season_id: int,
    names: list[str],
) -> list[int]:
    """Insert fixture houseguest rows and return ids."""
    ids: list[int] = []
    for index, name in enumerate(names):
        houseguest_id = insert_houseguest(
            connection=connection,
            season_id=season_id,
            name=name,
            age=25 + index,
            hometown=f"City {index}, ST",
            occupation="Software Engineer",
            archetype="STRATEGIST",
        )
        ids.append(houseguest_id)
    return ids


def _build_high_trust_network(member_ids: list[int]) -> RelationshipNetwork:
    """Create a directed relationship network with high internal trust."""
    relationships: list[Relationship] = []
    for source_id in member_ids:
        for target_id in member_ids:
            if source_id == target_id:
                continue
            relationships.append(
                Relationship(
                    houseguest_a_id=source_id,
                    houseguest_b_id=target_id,
                    personal_affinity=35.0,
                    strategic_assessment=30.0,
                    trust=60.0,
                )
            )
    return RelationshipNetwork(season_id=1, relationships=relationships)


def test_alliance_formation_probability_nonzero_for_eligible_trio(tmp_path: Path) -> None:
    """Eligible trio should produce a nonzero alliance formation probability."""
    db_path = tmp_path / "alliances_probability.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Alliance Probability",
            status="setup",
            houseguest_count=3,
            config_json="{}",
            current_week=1,
        )
        member_ids = _insert_houseguests_for_test(
            connection=connection,
            season_id=season_id,
            names=["A", "B", "C"],
        )
        houseguests = [
            _build_houseguest(
                houseguest_id=member_ids[0],
                season_id=season_id,
                name="A",
                attribute_overrides={AttributeName.GAME_AWARENESS: 72.0},
            ),
            _build_houseguest(houseguest_id=member_ids[1], season_id=season_id, name="B"),
            _build_houseguest(houseguest_id=member_ids[2], season_id=season_id, name="C"),
        ]
        relationships = _build_high_trust_network(member_ids)
        similarity_bonuses = {
            (min(member_ids[0], member_ids[1]), max(member_ids[0], member_ids[1])): 0.15,
            (min(member_ids[0], member_ids[2]), max(member_ids[0], member_ids[2])): 0.12,
            (min(member_ids[1], member_ids[2]), max(member_ids[1], member_ids[2])): 0.10,
        }

        attempts = check_alliance_formation_probability(
            houseguests=houseguests,
            relationships=relationships,
            similarity_bonuses=similarity_bonuses,
            connection=connection,
            season_id=season_id,
            week_number=1,
            rng=random.Random(42),
            trust_threshold=30.0,
        )

        trio_attempt = next(
            attempt for attempt in attempts if attempt.member_ids == tuple(sorted(member_ids))
        )
        assert trio_attempt.probability > 0.0


def test_formed_alliance_persists_with_member_count_and_initial_strength(tmp_path: Path) -> None:
    """Formed alliance should persist with correct members and strength."""
    db_path = tmp_path / "alliances_form.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Alliance Persist",
            status="setup",
            houseguest_count=3,
            config_json="{}",
            current_week=1,
        )
        member_ids = _insert_houseguests_for_test(
            connection=connection,
            season_id=season_id,
            names=["P1", "P2", "P3"],
        )
        houseguests = [
            _build_houseguest(houseguest_id=member_ids[0], season_id=season_id, name="P1"),
            _build_houseguest(houseguest_id=member_ids[1], season_id=season_id, name="P2"),
            _build_houseguest(houseguest_id=member_ids[2], season_id=season_id, name="P3"),
        ]
        relationships = _build_high_trust_network(member_ids)

        alliance = form_alliance(
            member_ids=member_ids,
            season_id=season_id,
            week_number=2,
            houseguests=houseguests,
            relationships=relationships,
            connection=connection,
            rng=random.Random(7),
        )

        alliance_row = connection.execute("SELECT * FROM alliances WHERE id = ?;", (alliance.id,)).fetchone()
        member_count = connection.execute(
            "SELECT COUNT(*) AS c FROM alliance_members WHERE alliance_id = ?;",
            (alliance.id,),
        ).fetchone()["c"]

        assert alliance_row is not None
        assert member_count == 3
        assert float(alliance_row["strength"]) == pytest.approx(60.0, abs=1e-10)


def test_alliance_secrecy_uses_minimum_member_deceptiveness(tmp_path: Path) -> None:
    """Initial alliance secrecy should equal minimum member deceptiveness."""
    db_path = tmp_path / "alliances_secrecy.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Alliance Secrecy",
            status="setup",
            houseguest_count=3,
            config_json="{}",
            current_week=1,
        )
        member_ids = _insert_houseguests_for_test(
            connection=connection,
            season_id=season_id,
            names=["S1", "S2", "S3"],
        )
        houseguests = [
            _build_houseguest(
                houseguest_id=member_ids[0],
                season_id=season_id,
                name="S1",
                attribute_overrides={AttributeName.DECEPTIVENESS: 82.0},
            ),
            _build_houseguest(
                houseguest_id=member_ids[1],
                season_id=season_id,
                name="S2",
                attribute_overrides={AttributeName.DECEPTIVENESS: 47.0},
            ),
            _build_houseguest(
                houseguest_id=member_ids[2],
                season_id=season_id,
                name="S3",
                attribute_overrides={AttributeName.DECEPTIVENESS: 68.0},
            ),
        ]
        relationships = _build_high_trust_network(member_ids)

        alliance = form_alliance(
            member_ids=member_ids,
            season_id=season_id,
            week_number=2,
            houseguests=houseguests,
            relationships=relationships,
            connection=connection,
            rng=random.Random(11),
        )
        db_secrecy = connection.execute(
            "SELECT secrecy FROM alliances WHERE id = ?;",
            (alliance.id,),
        ).fetchone()["secrecy"]

        assert alliance.secrecy == pytest.approx(47.0, abs=1e-10)
        assert float(db_secrecy) == pytest.approx(47.0, abs=1e-10)


def test_check_secrecy_probability_increases_with_lower_deceptiveness() -> None:
    """Lower member deceptiveness should produce higher exposure probability."""
    alliance = Alliance(
        id=1,
        season_id=1,
        name="Temp",
        formation_week=1,
        member_ids=[1, 2, 3],
        strength=50.0,
        secrecy=60.0,
    )
    # Stability now factors into exposure, so provide a real relationship
    # network (both calls share it, so the deceptiveness comparison still holds).
    relationships = _build_high_trust_network([1, 2, 3])

    high_deceptive_houseguests = [
        _build_houseguest(
            houseguest_id=1,
            season_id=1,
            name="H1",
            attribute_overrides={
                AttributeName.DECEPTIVENESS: 90.0,
                AttributeName.PERCEPTIVENESS: 55.0,
            },
        ),
        _build_houseguest(
            houseguest_id=2,
            season_id=1,
            name="H2",
            attribute_overrides={
                AttributeName.DECEPTIVENESS: 88.0,
                AttributeName.PERCEPTIVENESS: 55.0,
            },
        ),
        _build_houseguest(
            houseguest_id=3,
            season_id=1,
            name="H3",
            attribute_overrides={
                AttributeName.DECEPTIVENESS: 92.0,
                AttributeName.PERCEPTIVENESS: 55.0,
            },
        ),
    ]
    low_deceptive_houseguests = [
        _build_houseguest(
            houseguest_id=1,
            season_id=1,
            name="L1",
            attribute_overrides={
                AttributeName.DECEPTIVENESS: 35.0,
                AttributeName.PERCEPTIVENESS: 55.0,
            },
        ),
        _build_houseguest(
            houseguest_id=2,
            season_id=1,
            name="L2",
            attribute_overrides={
                AttributeName.DECEPTIVENESS: 33.0,
                AttributeName.PERCEPTIVENESS: 55.0,
            },
        ),
        _build_houseguest(
            houseguest_id=3,
            season_id=1,
            name="L3",
            attribute_overrides={
                AttributeName.DECEPTIVENESS: 31.0,
                AttributeName.PERCEPTIVENESS: 55.0,
            },
        ),
    ]

    high_result = check_secrecy(
        alliance=alliance,
        all_houseguests=high_deceptive_houseguests,
        relationships=relationships,
        rng=random.Random(3),
    )
    low_result = check_secrecy(
        alliance=alliance,
        all_houseguests=low_deceptive_houseguests,
        relationships=relationships,
        rng=random.Random(3),
    )

    assert low_result.exposure_probability > high_result.exposure_probability


def test_dissolving_alliance_updates_db_and_creates_event(tmp_path: Path) -> None:
    """Dissolving an alliance should update status and create an ALLIANCE_DISSOLVED event."""
    db_path = tmp_path / "alliances_dissolve.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Alliance Dissolve",
            status="setup",
            houseguest_count=3,
            config_json="{}",
            current_week=1,
        )
        member_ids = _insert_houseguests_for_test(
            connection=connection,
            season_id=season_id,
            names=["D1", "D2", "D3"],
        )
        houseguests = [
            _build_houseguest(houseguest_id=member_ids[0], season_id=season_id, name="D1"),
            _build_houseguest(houseguest_id=member_ids[1], season_id=season_id, name="D2"),
            _build_houseguest(houseguest_id=member_ids[2], season_id=season_id, name="D3"),
        ]
        relationships = _build_high_trust_network(member_ids)
        alliance = form_alliance(
            member_ids=member_ids,
            season_id=season_id,
            week_number=2,
            houseguests=houseguests,
            relationships=relationships,
            connection=connection,
            rng=random.Random(15),
        )

        did_dissolve = dissolve_alliance(alliance.id, week_number=4, connection=connection)

        row = connection.execute("SELECT status, dissolved_week FROM alliances WHERE id = ?;", (alliance.id,)).fetchone()
        event_count = connection.execute(
            "SELECT COUNT(*) AS c FROM events WHERE event_type = 'alliance_dissolved' AND season_id = ?;",
            (season_id,),
        ).fetchone()["c"]

        assert did_dissolve is True
        assert row is not None
        assert row["status"] == "dissolved"
        assert int(row["dissolved_week"]) == 4
        assert event_count == 1
