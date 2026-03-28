"""Section 47 tests: event template library rollout, cooldown/freshness, and integration."""

from __future__ import annotations

from pathlib import Path
import random

import pytest
import backend.app.engine.event_engine as event_engine
from backend.app.database import transaction
from backend.app.engine.relationships import initialize_relationships
from backend.app.engine.similarity import initialize_similarity_bonuses
from backend.app.engine.weekly_loop import run_week
from backend.app.generation.generator import generate_cast
from backend.app.models.season import Season, SeasonStatus
from backend.db.migrations import init_database
from backend.db.queries import insert_season


@pytest.fixture(autouse=True)
def _reset_event_engine_state() -> None:
    """Keep event-engine selector state isolated across tests."""
    event_engine.clear_template_cooldowns()


def _setup_weekly_state(tmp_path: Path, houseguest_count: int = 8) -> tuple[Path, Season, object]:
    """Build one weekly-loop-compatible season state."""
    db_path = tmp_path / "section47_weekly.db"
    init_database(str(db_path))
    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Section47 Weekly",
            status=SeasonStatus.ACTIVE.value,
            houseguest_count=houseguest_count,
            config_json="{}",
            current_week=0,
        )

    cast = generate_cast(
        season_id=season_id,
        count=houseguest_count,
        rng=random.Random(47),
        db_path=db_path,
    )
    with transaction(db_path=db_path) as connection:
        relationships = initialize_relationships(
            cast,
            rng=random.Random(704),
            connection=connection,
            season_id=season_id,
        )
        initialize_similarity_bonuses(cast, connection=connection)

    season = Season(
        id=season_id,
        name="Section47 Weekly",
        status=SeasonStatus.ACTIVE,
        houseguest_count=houseguest_count,
        current_week=0,
        config={},
        houseguests=cast,
    )
    return db_path, season, relationships


def test_event_library_has_tier_and_fallback_coverage_for_mandatory_categories() -> None:
    """Each mandatory event category should include specific/standard/fallback coverage."""
    library = event_engine.load_event_template_library(force_reload=True)
    errors = event_engine.validate_event_templates(template_library=library)
    assert errors == []

    required_categories = {"competition", "nomination", "veto_ceremony", "eviction", "social", "diary_room"}
    for category in required_categories:
        assert category in library
        tiers = {str(template["tier"]) for template in library[category]}
        assert {"specific", "standard", "fallback"}.issubset(tiers)


def test_per_template_cooldown_moves_selection_to_next_candidate() -> None:
    """Per-template cooldown should force an alternate template when possible."""
    templates = [
        {
            "id": "a",
            "tier": "specific",
            "priority": 90,
            "cooldown_weeks": 2,
            "tag_cooldown_weeks": 0,
            "tags": ["alpha"],
            "conditions": {},
            "text": "A",
        },
        {
            "id": "b",
            "tier": "specific",
            "priority": 84,
            "cooldown_weeks": 0,
            "tag_cooldown_weeks": 0,
            "tags": ["beta"],
            "conditions": {},
            "text": "B",
        },
    ]
    first = event_engine._select_template(  # noqa: SLF001
        season_id=1,
        current_week=1,
        templates=templates,
        context={},
        rng=random.Random(1),
    )
    second = event_engine._select_template(  # noqa: SLF001
        season_id=1,
        current_week=2,
        templates=templates,
        context={},
        rng=random.Random(1),
    )
    assert first["id"] == "a"
    assert second["id"] == "b"


def test_tag_level_cooldown_blocks_related_templates() -> None:
    """Tag cooldown should block all templates sharing a hot tag in the cooldown window."""
    templates = [
        {
            "id": "shock_a",
            "tier": "specific",
            "priority": 92,
            "cooldown_weeks": 0,
            "tag_cooldown_weeks": 2,
            "tags": ["shock"],
            "conditions": {},
            "text": "Shock A",
        },
        {
            "id": "shock_b",
            "tier": "specific",
            "priority": 90,
            "cooldown_weeks": 0,
            "tag_cooldown_weeks": 2,
            "tags": ["shock"],
            "conditions": {},
            "text": "Shock B",
        },
        {
            "id": "fallback",
            "tier": "fallback",
            "priority": 20,
            "cooldown_weeks": 0,
            "tag_cooldown_weeks": 0,
            "tags": ["fallback"],
            "conditions": {},
            "text": "Fallback",
        },
    ]
    first = event_engine._select_template(  # noqa: SLF001
        season_id=2,
        current_week=1,
        templates=templates,
        context={},
        rng=random.Random(2),
    )
    second = event_engine._select_template(  # noqa: SLF001
        season_id=2,
        current_week=2,
        templates=templates,
        context={},
        rng=random.Random(2),
    )
    assert first["id"] == "shock_a"
    assert second["id"] == "fallback"


def test_freshness_weighting_reduces_repetition_within_season() -> None:
    """Freshness weighting should favor less-used templates when base score ties."""
    templates = [
        {
            "id": "x",
            "tier": "standard",
            "priority": 70,
            "cooldown_weeks": 0,
            "tag_cooldown_weeks": 0,
            "tags": ["neutral"],
            "conditions": {},
            "text": "X",
        },
        {
            "id": "y",
            "tier": "standard",
            "priority": 70,
            "cooldown_weeks": 0,
            "tag_cooldown_weeks": 0,
            "tags": ["neutral"],
            "conditions": {},
            "text": "Y",
        },
    ]
    first = event_engine._select_template(  # noqa: SLF001
        season_id=3,
        current_week=1,
        templates=templates,
        context={},
        rng=random.Random(7),
    )
    second = event_engine._select_template(  # noqa: SLF001
        season_id=3,
        current_week=2,
        templates=templates,
        context={},
        rng=random.Random(7),
    )
    assert first["id"] != second["id"]


def test_weekly_loop_persists_major_and_social_narrative_without_placeholders(tmp_path: Path) -> None:
    """One full week should log major beats + social beats with fully resolved text."""
    db_path, season, relationships = _setup_weekly_state(tmp_path, houseguest_count=8)
    with transaction(db_path=db_path) as connection:
        week = run_week(
            season=season,
            week_number=1,
            relationships=relationships,
            connection=connection,
            rng=random.Random(947),
            similarity_bonuses={},
        )
        rows = connection.execute(
            """
            SELECT e.event_type, n.content
            FROM narrative_log n
            INNER JOIN events e ON e.id = n.event_id
            WHERE n.week_id = ?
            ORDER BY n.id ASC;
            """,
            (week.id,),
        ).fetchall()
        assert len(rows) >= 8

        event_type_counts: dict[str, int] = {}
        for row in rows:
            event_type = str(row["event_type"])
            event_type_counts[event_type] = event_type_counts.get(event_type, 0) + 1
            content = str(row["content"])
            assert "{" not in content
            assert "}" not in content

        assert event_type_counts.get("competition", 0) >= 2
        assert event_type_counts.get("nomination", 0) >= 1
        assert event_type_counts.get("veto_ceremony", 0) >= 1
        assert event_type_counts.get("eviction", 0) >= 1
        social_count = (
            event_type_counts.get("diary_room", 0)
            + event_type_counts.get("argument", 0)
            + event_type_counts.get("bonding", 0)
        )
        assert social_count > 0
