"""Tests for the Section 9 hidden similarity bonus system."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.database import transaction
from backend.app.engine.similarity import (
    MAX_TOTAL_SIMILARITY_BONUS,
    calculate_age_bonus,
    calculate_hometown_bonus,
    calculate_total_similarity,
    get_similarity_bonus,
    initialize_similarity_bonuses,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest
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


def _build_houseguest(
    *,
    houseguest_id: int,
    season_id: int,
    age: int,
    hometown: str,
    occupation: str,
    archetype: str = "FLOATER",
) -> Houseguest:
    """Build a houseguest model with deterministic test fields."""
    return Houseguest(
        id=houseguest_id,
        season_id=season_id,
        name=f"Houseguest {houseguest_id}",
        age=age,
        hometown=hometown,
        occupation=occupation,
        archetype=archetype,
        attributes=_build_attribute_set(houseguest_id),
    )


def test_same_city_hometown_bonus_is_point_fifteen() -> None:
    """Two houseguests from the same city should receive 0.15 hometown bonus."""
    hg_a = _build_houseguest(
        houseguest_id=1,
        season_id=1,
        age=26,
        hometown="New York, NY",
        occupation="Software Engineer",
    )
    hg_b = _build_houseguest(
        houseguest_id=2,
        season_id=1,
        age=28,
        hometown="New York, NY",
        occupation="Data Analyst",
    )

    assert calculate_hometown_bonus(hg_a, hg_b) == pytest.approx(0.15, abs=1e-10)


def test_age_bonus_for_25_and_27_is_point_twelve() -> None:
    """Ages 25 and 27 should produce the highest age bonus bucket."""
    hg_a = _build_houseguest(
        houseguest_id=1,
        season_id=1,
        age=25,
        hometown="Boston, MA",
        occupation="Software Engineer",
    )
    hg_b = _build_houseguest(
        houseguest_id=2,
        season_id=1,
        age=27,
        hometown="Chicago, IL",
        occupation="Data Analyst",
    )

    assert calculate_age_bonus(hg_a, hg_b) == pytest.approx(0.12, abs=1e-10)


def test_similarity_pair_symmetry_for_ids_3_and_7(tmp_path: Path) -> None:
    """Pair (3,7) should have the same total bonus as pair (7,3)."""
    db_path = tmp_path / "similarity_symmetry.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Similarity Symmetry",
            status="setup",
            houseguest_count=7,
            config_json="{}",
            current_week=0,
        )

        hometowns = [
            "New York, NY",
            "Boston, MA",
            "Chicago, IL",
            "Atlanta, GA",
            "Seattle, WA",
            "Denver, CO",
            "Dallas, TX",
        ]
        occupations = [
            "Software Engineer",
            "Registered Nurse",
            "Data Analyst",
            "Firefighter",
            "Graphic Designer",
            "Police Officer",
            "Cloud Architect",
        ]

        houseguests: list[Houseguest] = []
        for index in range(7):
            houseguest_id = insert_houseguest(
                connection=connection,
                season_id=season_id,
                name=f"Sym {index + 1}",
                age=24 + index,
                hometown=hometowns[index],
                occupation=occupations[index],
                archetype="FLOATER",
            )
            houseguests.append(
                _build_houseguest(
                    houseguest_id=houseguest_id,
                    season_id=season_id,
                    age=24 + index,
                    hometown=hometowns[index],
                    occupation=occupations[index],
                )
            )

        hg_3 = houseguests[2]
        hg_7 = houseguests[6]
        calculate_total_similarity(hg_3, hg_7, connection=connection)

        bonus_3_7 = get_similarity_bonus(hg_3.id, hg_7.id, connection=connection)
        bonus_7_3 = get_similarity_bonus(hg_7.id, hg_3.id, connection=connection)
        assert bonus_3_7 == pytest.approx(bonus_7_3, abs=1e-10)


def test_total_similarity_bonus_is_bounded_between_zero_and_max(tmp_path: Path) -> None:
    """Total bonus should never exceed the section-defined 0.45 maximum."""
    db_path = tmp_path / "similarity_bounds.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Similarity Bounds",
            status="setup",
            houseguest_count=2,
            config_json="{}",
            current_week=0,
        )
        a_id = insert_houseguest(
            connection=connection,
            season_id=season_id,
            name="Bound A",
            age=25,
            hometown="New York, NY",
            occupation="Software Engineer",
            archetype="SOCIAL_BUTTERFLY",
        )
        b_id = insert_houseguest(
            connection=connection,
            season_id=season_id,
            name="Bound B",
            age=27,
            hometown="New York, NY",
            occupation="Cloud Architect",
            archetype="STRATEGIST",
        )

        hg_a = _build_houseguest(
            houseguest_id=a_id,
            season_id=season_id,
            age=25,
            hometown="New York, NY",
            occupation="Software Engineer",
        )
        hg_b = _build_houseguest(
            houseguest_id=b_id,
            season_id=season_id,
            age=27,
            hometown="New York, NY",
            occupation="Cloud Architect",
        )
        interest_map = {
            hg_a.id: ["fitness", "music", "travel", "gaming"],
            hg_b.id: ["fitness", "music", "travel", "yoga"],
        }

        total_bonus = calculate_total_similarity(
            hg_a,
            hg_b,
            interest_map=interest_map,
            connection=connection,
        )

        assert 0.0 <= total_bonus <= MAX_TOTAL_SIMILARITY_BONUS
        assert total_bonus == pytest.approx(0.45, abs=1e-10)


def test_initialize_similarity_bonuses_for_14_creates_91_rows(tmp_path: Path) -> None:
    """14 houseguests should create 14 choose 2 = 91 similarity rows."""
    db_path = tmp_path / "similarity_init.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Similarity Init",
            status="setup",
            houseguest_count=14,
            config_json="{}",
            current_week=0,
        )

        city_state_pairs = [
            "New York, NY",
            "Boston, MA",
            "Chicago, IL",
            "Atlanta, GA",
            "Seattle, WA",
            "Denver, CO",
            "Dallas, TX",
            "Phoenix, AZ",
            "Portland, OR",
            "Nashville, TN",
            "Miami, FL",
            "Cleveland, OH",
            "San Diego, CA",
            "Vancouver, BC",
        ]
        occupation_titles = [
            "Software Engineer",
            "Registered Nurse",
            "Data Analyst",
            "Firefighter",
            "Graphic Designer",
            "Police Officer",
            "Cloud Architect",
            "Elementary Teacher",
            "Paramedic",
            "Photographer",
            "Lawyer",
            "Accountant",
            "Biologist",
            "Restaurant Manager",
        ]
        archetypes = ["FLOATER", "STRATEGIST", "SOCIAL_BUTTERFLY", "UNDERDOG", "COMP_BEAST", "MANIPULATOR"]

        houseguests: list[Houseguest] = []
        for index in range(14):
            houseguest_id = insert_houseguest(
                connection=connection,
                season_id=season_id,
                name=f"Init {index + 1}",
                age=22 + index,
                hometown=city_state_pairs[index],
                occupation=occupation_titles[index],
                archetype=archetypes[index % len(archetypes)],
            )
            houseguests.append(
                _build_houseguest(
                    houseguest_id=houseguest_id,
                    season_id=season_id,
                    age=22 + index,
                    hometown=city_state_pairs[index],
                    occupation=occupation_titles[index],
                    archetype=archetypes[index % len(archetypes)],
                )
            )

        initialized_pairs = initialize_similarity_bonuses(houseguests, connection=connection)
        row_count = connection.execute("SELECT COUNT(*) AS c FROM similarity_bonuses;").fetchone()["c"]
        valid_order_count = connection.execute(
            "SELECT COUNT(*) AS c FROM similarity_bonuses WHERE houseguest_a_id < houseguest_b_id;"
        ).fetchone()["c"]

        assert initialized_pairs == 91
        assert row_count == 91
        assert valid_order_count == 91


def test_similarity_bonus_not_exposed_on_public_houseguest_model() -> None:
    """Similarity bonuses should remain hidden from public-facing houseguest model fields."""
    assert "similarity_bonus" not in Houseguest.model_fields
    houseguest = _build_houseguest(
        houseguest_id=1,
        season_id=1,
        age=30,
        hometown="New York, NY",
        occupation="Software Engineer",
    )
    dumped = houseguest.model_dump(mode="json")
    assert "similarity_bonus" not in dumped
