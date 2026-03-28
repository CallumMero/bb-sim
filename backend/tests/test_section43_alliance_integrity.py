"""Section 43 tests for alliance integrity and dynamic fracture behavior."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import random

from backend.app.database import get_connection, transaction
from backend.app.engine.alliance_integrity import choose_fracture_outcome
from backend.app.engine.alliances import (
    FractureCheckResult,
    apply_fracture_outcome,
    check_fracture,
    form_alliance,
)
from backend.app.models.alliance import Alliance, AllianceFractureOutcome
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.db.migrations import init_database
from backend.db.queries import insert_houseguest, insert_season


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Build a complete baseline attribute set for one houseguest."""
    attributes: dict[AttributeName, Attribute] = {}
    for stat_name in AttributeName:
        attributes[stat_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=stat_name,
            base_value=50,
            current_value=50.0,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(houseguest_id: int, *, season_id: int) -> Houseguest:
    """Build one houseguest fixture for alliance tests."""
    return Houseguest(
        id=houseguest_id,
        season_id=season_id,
        name=f"HG{houseguest_id}",
        age=28,
        hometown="Seattle, WA",
        occupation="Engineer",
        archetype="STRATEGIST",
        attributes=_build_attribute_set(houseguest_id),
    )


def _build_network(member_ids: list[int], *, trust: float, strategic: float) -> RelationshipNetwork:
    """Build directed relationship network with uniform trust/strategic values."""
    relationships: list[Relationship] = []
    for source_id in member_ids:
        for target_id in member_ids:
            if source_id == target_id:
                continue
            relationships.append(
                Relationship(
                    houseguest_a_id=source_id,
                    houseguest_b_id=target_id,
                    personal_affinity=0.0,
                    strategic_assessment=strategic,
                    trust=trust,
                )
            )
    return RelationshipNetwork(season_id=1, relationships=relationships)


def test_alliance_schema_includes_integrity_columns(tmp_path: Path) -> None:
    """Section 43 migration should expose integrity and fracture metadata columns."""
    db_path = tmp_path / "section43_schema.db"
    init_database(str(db_path))

    connection = get_connection(db_path=db_path)
    try:
        columns = {
            str(row["name"])
            for row in connection.execute("PRAGMA table_info('alliances');").fetchall()
        }
    finally:
        connection.close()

    assert {"integrity", "fracture_risk", "last_fracture_week", "last_fracture_outcome"}.issubset(columns)


def test_form_alliance_persists_integrity_and_risk(tmp_path: Path) -> None:
    """New alliances should persist integrity and fracture risk fields."""
    db_path = tmp_path / "section43_form.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Section 43 Form",
            status="active",
            houseguest_count=3,
            config_json="{}",
            current_week=1,
        )
        member_ids: list[int] = []
        for index in range(3):
            member_ids.append(
                insert_houseguest(
                    connection=connection,
                    season_id=season_id,
                    name=f"HG{index+1}",
                    age=26 + index,
                    hometown="Seattle, WA",
                    occupation="Engineer",
                    archetype="STRATEGIST",
                )
            )

        houseguests = [_build_houseguest(member_id, season_id=season_id) for member_id in member_ids]
        relationships = _build_network(member_ids, trust=55.0, strategic=45.0)
        alliance = form_alliance(
            member_ids=member_ids,
            season_id=season_id,
            week_number=2,
            houseguests=houseguests,
            relationships=relationships,
            connection=connection,
            rng=random.Random(42),
        )
        row = connection.execute(
            "SELECT integrity, fracture_risk FROM alliances WHERE id = ?;",
            (alliance.id,),
        ).fetchone()

    assert row is not None
    assert 0.0 <= alliance.integrity <= 100.0
    assert 0.0 <= alliance.fracture_risk <= 1.0
    assert float(row["integrity"]) == alliance.integrity
    assert float(row["fracture_risk"]) == alliance.fracture_risk


def test_check_fracture_is_integrity_first() -> None:
    """Lower-integrity alliance should carry higher fracture probability."""
    member_ids = [1, 2, 3]
    high_alliance = Alliance(
        id=1,
        season_id=1,
        name="High",
        formation_week=1,
        member_ids=member_ids,
        strength=60.0,
        secrecy=70.0,
    )
    low_alliance = Alliance(
        id=2,
        season_id=1,
        name="Low",
        formation_week=1,
        member_ids=member_ids,
        strength=-20.0,
        secrecy=30.0,
    )
    high_network = _build_network(member_ids, trust=65.0, strategic=55.0)
    low_network = _build_network(member_ids, trust=-70.0, strategic=-40.0)

    high_result = check_fracture(high_alliance, high_network, rng=random.Random(11), trust_threshold=45.0)
    low_result = check_fracture(low_alliance, low_network, rng=random.Random(11), trust_threshold=45.0)

    assert low_result.integrity < high_result.integrity
    assert low_result.fracture_probability > high_result.fracture_probability


def test_fracture_outcomes_are_weighted_by_integrity() -> None:
    """Low-integrity samples should dissolve/split more than high-integrity samples."""
    rng = random.Random(7)
    low_counts: Counter[AllianceFractureOutcome] = Counter()
    high_counts: Counter[AllianceFractureOutcome] = Counter()

    for _ in range(600):
        low_counts[choose_fracture_outcome(integrity=20.0, rng=rng)] += 1
    for _ in range(600):
        high_counts[choose_fracture_outcome(integrity=85.0, rng=rng)] += 1

    assert low_counts[AllianceFractureOutcome.DISSOLUTION] > high_counts[AllianceFractureOutcome.DISSOLUTION]
    assert low_counts[AllianceFractureOutcome.DISSOLUTION] > low_counts[AllianceFractureOutcome.CONFRONTATION]
    assert high_counts[AllianceFractureOutcome.DEPARTURE] > high_counts[AllianceFractureOutcome.CONFRONTATION]


def test_apply_fracture_outcome_dissolves_alliance_when_selected(tmp_path: Path) -> None:
    """Dissolution outcomes should persist status + last fracture metadata."""
    db_path = tmp_path / "section43_outcome.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Section 43 Outcome",
            status="active",
            houseguest_count=3,
            config_json="{}",
            current_week=1,
        )
        member_ids: list[int] = []
        for index in range(3):
            member_ids.append(
                insert_houseguest(
                    connection=connection,
                    season_id=season_id,
                    name=f"HG{index+1}",
                    age=27 + index,
                    hometown="Seattle, WA",
                    occupation="Engineer",
                    archetype="STRATEGIST",
                )
            )

        houseguests = [_build_houseguest(member_id, season_id=season_id) for member_id in member_ids]
        relationships = _build_network(member_ids, trust=-40.0, strategic=-20.0)
        alliance = form_alliance(
            member_ids=member_ids,
            season_id=season_id,
            week_number=2,
            houseguests=houseguests,
            relationships=relationships,
            connection=connection,
            rng=random.Random(99),
        )

        result = FractureCheckResult(
            fracture_probability=0.9,
            roll_value=0.1,
            fractured=True,
            wavering_member_ids=(member_ids[0], member_ids[1]),
            betrayal_probability_bonus=0.22,
            integrity=18.0,
            fracture_risk=0.9,
            outcome=AllianceFractureOutcome.DISSOLUTION,
        )
        apply_fracture_outcome(
            alliance=alliance,
            fracture_result=result,
            week_number=4,
            connection=connection,
            day_number=3,
        )

        row = connection.execute(
            """
            SELECT status, dissolved_week, last_fracture_week, last_fracture_outcome
            FROM alliances
            WHERE id = ?;
            """,
            (alliance.id,),
        ).fetchone()

    assert row is not None
    assert str(row["status"]) == "dissolved"
    assert int(row["dissolved_week"]) == 4
    assert int(row["last_fracture_week"]) == 4
    assert str(row["last_fracture_outcome"]) == "dissolution"
