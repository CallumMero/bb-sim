"""Tests for Section 11 competition system and resolution behavior."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import random

import pytest

from backend.app.database import transaction
from backend.app.engine.competitions import (
    MINIMUM_COMPETITION_FLOOR,
    generate_competition_event,
    resolve_competition,
    select_competition_category,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.competition import CompetitionCategory, CompetitionType
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.season import Season, SeasonStatus
from backend.db.migrations import init_database
from backend.db.queries import insert_attribute, insert_houseguest, insert_season


def _build_attribute_set(
    *,
    strength: float,
    endurance: float,
    agility: float,
    focus: float,
) -> AttributeSet:
    """Return a full 18-stat set with targeted competition overrides."""
    attributes: dict[AttributeName, Attribute] = {}
    for stat_name in AttributeName:
        value = 50.0
        if stat_name == AttributeName.STRENGTH:
            value = strength
        elif stat_name == AttributeName.ENDURANCE:
            value = endurance
        elif stat_name == AttributeName.AGILITY:
            value = agility
        elif stat_name == AttributeName.FOCUS:
            value = focus

        attributes[stat_name] = Attribute(
            houseguest_id=1,
            stat_name=stat_name,
            base_value=int(round(value)),
            current_value=value,
        )
    return AttributeSet(attributes=attributes)


def _insert_houseguest_with_attributes(
    *,
    connection,
    season_id: int,
    name: str,
    attribute_set: AttributeSet,
) -> Houseguest:
    """Insert one houseguest + attributes and return its model."""
    houseguest_id = insert_houseguest(
        connection=connection,
        season_id=season_id,
        name=name,
        age=29,
        hometown="Vancouver, BC",
        occupation="Engineer",
        archetype="STRATEGIST",
        status=HouseguestStatus.ACTIVE.value,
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
        name=name,
        age=29,
        hometown="Vancouver, BC",
        occupation="Engineer",
        archetype="STRATEGIST",
        status=HouseguestStatus.ACTIVE,
        attributes=AttributeSet(
            attributes={
                stat_name: Attribute(
                    houseguest_id=houseguest_id,
                    stat_name=stat_name,
                    base_value=attribute.base_value,
                    current_value=attribute.current_value,
                )
                for stat_name, attribute in attribute_set.attributes.items()
            }
        ),
    )


def _insert_week_row(connection, season_id: int, week_number: int) -> int:
    """Insert and return one week id."""
    cursor = connection.execute(
        """
        INSERT INTO weeks (season_id, week_number, status)
        VALUES (?, ?, 'active');
        """,
        (season_id, week_number),
    )
    return int(cursor.lastrowid)


def _setup_six_competitors(db_path: Path) -> tuple[Season, list[Houseguest]]:
    """Create season + six fixed-attribute competitors in SQLite."""
    init_database(str(db_path))
    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Competition Test Season",
            status=SeasonStatus.ACTIVE.value,
            houseguest_count=6,
            config_json="{}",
            current_week=1,
        )
        houseguests = [
            _insert_houseguest_with_attributes(
                connection=connection,
                season_id=season_id,
                name="A",
                attribute_set=_build_attribute_set(
                    strength=85,
                    endurance=80,
                    agility=82,
                    focus=76,
                ),
            ),
            _insert_houseguest_with_attributes(
                connection=connection,
                season_id=season_id,
                name="B",
                attribute_set=_build_attribute_set(
                    strength=76,
                    endurance=70,
                    agility=74,
                    focus=71,
                ),
            ),
            _insert_houseguest_with_attributes(
                connection=connection,
                season_id=season_id,
                name="C",
                attribute_set=_build_attribute_set(
                    strength=67,
                    endurance=63,
                    agility=66,
                    focus=62,
                ),
            ),
            _insert_houseguest_with_attributes(
                connection=connection,
                season_id=season_id,
                name="D",
                attribute_set=_build_attribute_set(
                    strength=59,
                    endurance=56,
                    agility=58,
                    focus=55,
                ),
            ),
            _insert_houseguest_with_attributes(
                connection=connection,
                season_id=season_id,
                name="E",
                attribute_set=_build_attribute_set(
                    strength=52,
                    endurance=50,
                    agility=49,
                    focus=48,
                ),
            ),
            _insert_houseguest_with_attributes(
                connection=connection,
                season_id=season_id,
                name="F",
                attribute_set=_build_attribute_set(
                    strength=44,
                    endurance=42,
                    agility=41,
                    focus=40,
                ),
            ),
        ]
        season = Season(
            id=season_id,
            name="Competition Test Season",
            status=SeasonStatus.ACTIVE,
            houseguest_count=6,
            current_week=1,
            config={},
            houseguests=houseguests,
        )
    return season, houseguests


def test_resolve_competition_persists_distribution_and_entries(tmp_path: Path) -> None:
    """Competition resolver should produce valid probabilities and DB records."""
    db_path = tmp_path / "competitions_core.db"
    season, competitors = _setup_six_competitors(db_path)

    with transaction(db_path=db_path) as connection:
        week_id = _insert_week_row(connection, season.id, 1)
        result = resolve_competition(
            competitors=competitors,
            category=CompetitionCategory.PHYSICAL,
            comp_type=CompetitionType.HOH,
            week_id=week_id,
            connection=connection,
            rng=random.Random(77),
        )

        distribution_sum = sum(probability for _, probability in result.probability_distribution)
        assert distribution_sum == pytest.approx(1.0, abs=1e-10)
        assert all(probability >= MINIMUM_COMPETITION_FLOOR for _, probability in result.probability_distribution)
        assert result.competition.winner_id in {houseguest.id for houseguest in competitors}

        competition_row = connection.execute(
            "SELECT * FROM competitions WHERE id = ?;",
            (result.competition.id,),
        ).fetchone()
        entry_count = connection.execute(
            "SELECT COUNT(*) AS c FROM competition_entries WHERE competition_id = ?;",
            (result.competition.id,),
        ).fetchone()["c"]
        assert competition_row is not None
        assert entry_count == len(competitors)

        event = generate_competition_event(
            result.competition,
            season_id=season.id,
            day_number=1,
            connection=connection,
        )
        assert event.id is not None


def test_select_competition_category_avoids_consecutive_repeat(tmp_path: Path) -> None:
    """Category selector should avoid repeating the previous week's HoH category."""
    db_path = tmp_path / "competitions_category.db"
    season, _ = _setup_six_competitors(db_path)

    with transaction(db_path=db_path) as connection:
        week_1_id = _insert_week_row(connection, season.id, 1)
        connection.execute(
            """
            INSERT INTO competitions (week_id, comp_type, category, winner_id, probability_distribution_json, roll_value)
            VALUES (?, ?, ?, NULL, '[]', 0.5);
            """,
            (week_1_id, CompetitionType.HOH.value, CompetitionCategory.MENTAL.value),
        )

        for seed in range(1, 80):
            category = select_competition_category(
                season=season,
                week_number=2,
                rng=random.Random(seed),
                connection=connection,
            )
            assert category != CompetitionCategory.MENTAL


def test_thousand_competitions_track_expected_distribution_within_three_percent(tmp_path: Path) -> None:
    """1,000 repeated competitions should align with expected probabilities."""
    db_path = tmp_path / "competitions_distribution.db"
    season, competitors = _setup_six_competitors(db_path)

    with transaction(db_path=db_path) as connection:
        week_id = _insert_week_row(connection, season.id, 1)
        baseline = resolve_competition(
            competitors=competitors,
            category=CompetitionCategory.PHYSICAL,
            comp_type=CompetitionType.HOH,
            week_id=week_id,
            connection=connection,
            rng=random.Random(123),
        )
        expected = dict(baseline.probability_distribution)
        wins: Counter[int] = Counter()

        rng = random.Random(20260325)
        for _ in range(1_000):
            result = resolve_competition(
                competitors=competitors,
                category=CompetitionCategory.PHYSICAL,
                comp_type=CompetitionType.HOH,
                week_id=week_id,
                connection=connection,
                rng=rng,
            )
            assert result.competition.winner_id is not None
            wins[result.competition.winner_id] += 1

        for houseguest_id, expected_probability in expected.items():
            observed_probability = wins[houseguest_id] / 1_000
            assert observed_probability == pytest.approx(expected_probability, abs=0.03)
