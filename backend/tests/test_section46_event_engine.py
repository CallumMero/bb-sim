"""Section 46 tests: rule-based event engine core + wrapper compatibility."""

from __future__ import annotations

from pathlib import Path
import random

import pytest
from backend.app.database import transaction
from backend.app.engine.relationships import initialize_relationships
from backend.app.engine.similarity import initialize_similarity_bonuses
from backend.app.engine.weekly_loop import run_week
from backend.app.engine.event_engine import (
    _select_template,
    clear_template_cooldowns,
    generate_event_narrative,
    load_event_template_library,
    validate_event_templates,
)
from backend.app.engine.narrative import generate_confessional, generate_narrative
from backend.app.generation.generator import generate_cast
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest
from backend.app.models.season import Season, SeasonStatus
from backend.db.migrations import init_database
from backend.db.queries import insert_season


@pytest.fixture(autouse=True)
def _reset_event_engine_cooldowns() -> None:
    """Keep template cooldown state isolated across tests."""
    clear_template_cooldowns()


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Return complete baseline attribute set."""
    attributes: dict[AttributeName, Attribute] = {}
    for stat_name in AttributeName:
        attributes[stat_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=stat_name,
            base_value=50,
            current_value=50.0,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(houseguest_id: int, name: str, archetype: str) -> Houseguest:
    """Build a basic houseguest model."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=name,
        age=28,
        hometown="Vancouver, BC",
        occupation="Analyst",
        archetype=archetype,
        attributes=_build_attribute_set(houseguest_id),
    )


def _setup_weekly_state(tmp_path: Path, houseguest_count: int = 8) -> tuple[Path, Season, object]:
    """Build one weekly-loop-compatible season state."""
    db_path = tmp_path / "section46_weekly.db"
    init_database(str(db_path))
    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Section46 Weekly",
            status=SeasonStatus.ACTIVE.value,
            houseguest_count=houseguest_count,
            config_json="{}",
            current_week=0,
        )

    cast = generate_cast(
        season_id=season_id,
        count=houseguest_count,
        rng=random.Random(46),
        db_path=db_path,
    )
    with transaction(db_path=db_path) as connection:
        relationships = initialize_relationships(
            cast,
            rng=random.Random(406),
            connection=connection,
            season_id=season_id,
        )
        initialize_similarity_bonuses(cast, connection=connection)

    season = Season(
        id=season_id,
        name="Section46 Weekly",
        status=SeasonStatus.ACTIVE,
        houseguest_count=houseguest_count,
        current_week=0,
        config={},
        houseguests=cast,
    )
    return db_path, season, relationships


def test_event_template_library_validates_against_section46_schema() -> None:
    """`data/events` templates should satisfy the v2 schema contract."""
    library = load_event_template_library(force_reload=True)
    errors = validate_event_templates(template_library=library)
    assert "competition" in library
    assert "diary_room" in library
    assert errors == []


def test_rule_engine_resolves_continuity_placeholder_in_competition_line(tmp_path: Path) -> None:
    """Competition template continuity placeholders should resolve into readable text."""
    db_path = tmp_path / "section46_continuity.db"
    init_database(str(db_path))

    alex = _build_houseguest(1, "Alex", "COMP_BEAST")
    jordan = _build_houseguest(2, "Jordan", "STRATEGIST")
    riley = _build_houseguest(3, "Riley", "MANIPULATOR")

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Section46", "active", 3, "{}", 1)
        week_1_id = int(
            connection.execute(
                "INSERT INTO weeks (season_id, week_number, status) VALUES (?, 1, 'complete');",
                (season_id,),
            ).lastrowid
        )
        week_2_id = int(
            connection.execute(
                "INSERT INTO weeks (season_id, week_number, status) VALUES (?, 2, 'active');",
                (season_id,),
            ).lastrowid
        )
        connection.execute(
            """
            INSERT INTO events (id, season_id, week_id, day_number, event_type, description, involved_houseguests_json, data_json)
            VALUES (41, ?, ?, 7, ?, 'Previous eviction.', '[]', ?);
            """,
            (
                season_id,
                week_1_id,
                EventType.EVICTION.value,
                '{"evicted_id": 2, "vote_tally": {"2": 5, "3": 2}}',
            ),
        )

        event = Event(
            id=42,
            season_id=season_id,
            week_id=week_2_id,
            day_number=1,
            event_type=EventType.COMPETITION,
            description="HoH comp finished.",
            involved_houseguests=[1, 3],
            data={
                "winner_id": alex.id,
                "winner_probability": 0.12,
                "runner_up_id": riley.id,
                "runner_up_probability": 0.34,
                "comp_type": "HOH",
                "category": "mental",
            },
        )
        result = generate_event_narrative(
            event,
            houseguest_lookup={alex.id: alex, jordan.id: jordan, riley.id: riley},
            connection=connection,
            rng=random.Random(2),
            persist=False,
        )
        assert "Jordan" in result.text
        assert "{" not in result.text
        assert "}" not in result.text


def test_narrative_wrappers_preserve_narrative_log_contract(tmp_path: Path) -> None:
    """Wrappers should route through rule engine without breaking narrative_log contract."""
    db_path = tmp_path / "section46_wrapper_contract.db"
    init_database(str(db_path))

    winner = _build_houseguest(1, "Mina", "STRATEGIST")
    runner = _build_houseguest(2, "Theo", "COMP_BEAST")

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Section46", "active", 2, "{}", 1)
        week_id = int(
            connection.execute(
                "INSERT INTO weeks (season_id, week_number, status) VALUES (?, 1, 'active');",
                (season_id,),
            ).lastrowid
        )
        event_id = int(
            connection.execute(
                """
                INSERT INTO events (season_id, week_id, day_number, event_type, description, involved_houseguests_json, data_json)
                VALUES (?, ?, 1, ?, 'Competition done.', '[]', '{}');
                """,
                (season_id, week_id, EventType.COMPETITION.value),
            ).lastrowid
        )
        event = Event(
            id=event_id,
            season_id=season_id,
            week_id=week_id,
            day_number=1,
            event_type=EventType.COMPETITION,
            description="Competition done.",
            involved_houseguests=[winner.id, runner.id],
            data={
                "winner_id": winner.id,
                "winner_probability": 0.54,
                "runner_up_id": runner.id,
                "runner_up_probability": 0.31,
                "comp_type": "HOH",
                "category": "physical",
            },
        )
        generated = generate_narrative(
            event,
            houseguest_lookup={winner.id: winner, runner.id: runner},
            connection=connection,
            rng=random.Random(8),
        )
        assert "{" not in generated
        assert "}" not in generated

        log_row = connection.execute(
            "SELECT narrative_type, source, content FROM narrative_log WHERE event_id = ? ORDER BY id DESC LIMIT 1;",
            (event_id,),
        ).fetchone()
        assert log_row is not None
        assert log_row["narrative_type"] == "commentary"
        assert log_row["source"] == "template"
        assert "{" not in str(log_row["content"])


def test_generate_confessional_wrapper_uses_rule_engine_templates(tmp_path: Path) -> None:
    """Confessional wrapper should produce a resolved diary-room line and persist it."""
    db_path = tmp_path / "section46_confessional.db"
    init_database(str(db_path))
    narrator = _build_houseguest(7, "Vera", "MANIPULATOR")

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Section46", "active", 1, "{}", 1)
        week_id = int(
            connection.execute(
                "INSERT INTO weeks (season_id, week_number, status) VALUES (?, 1, 'active');",
                (season_id,),
            ).lastrowid
        )
        connection.execute(
            """
            INSERT INTO houseguests (id, season_id, name, age, hometown, occupation, archetype, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active');
            """,
            (
                narrator.id,
                season_id,
                narrator.name,
                narrator.age,
                narrator.hometown,
                narrator.occupation,
                narrator.archetype,
            ),
        )
        event_id = int(
            connection.execute(
                """
                INSERT INTO events (season_id, week_id, day_number, event_type, description, involved_houseguests_json, data_json)
                VALUES (?, ?, 2, ?, 'Noms announced.', '[]', '{}');
                """,
                (season_id, week_id, EventType.NOMINATION.value),
            ).lastrowid
        )
        event = Event(
            id=event_id,
            season_id=season_id,
            week_id=week_id,
            day_number=2,
            event_type=EventType.NOMINATION,
            description="Nominations were announced.",
            involved_houseguests=[],
            data={},
        )
        line = generate_confessional(
            narrator,
            event,
            connection=connection,
            rng=random.Random(11),
        )
        assert narrator.name in line
        assert "{" not in line
        assert "}" not in line

        row = connection.execute(
            """
            SELECT narrative_type, houseguest_id, source
            FROM narrative_log
            WHERE event_id = ?
            ORDER BY id DESC
            LIMIT 1;
            """,
            (event_id,),
        ).fetchone()
        assert row is not None
        assert row["narrative_type"] == "confessional"
        assert row["houseguest_id"] == narrator.id
        assert row["source"] == "template"


def test_weekly_loop_narrative_has_no_unresolved_placeholders(tmp_path: Path) -> None:
    """Weekly loop should emit persisted narrative without unresolved braces."""
    db_path, season, relationships = _setup_weekly_state(tmp_path, houseguest_count=8)
    with transaction(db_path=db_path) as connection:
        week = run_week(
            season=season,
            week_number=1,
            relationships=relationships,
            connection=connection,
            rng=random.Random(946),
            similarity_bonuses={},
        )
        rows = connection.execute(
            """
            SELECT content
            FROM narrative_log
            WHERE week_id = ?
            ORDER BY id ASC;
            """,
            (week.id,),
        ).fetchall()
        assert len(rows) >= 4
        assert all("{" not in str(row["content"]) and "}" not in str(row["content"]) for row in rows)


def test_tied_fallback_templates_do_not_repeat_across_usage_ties() -> None:
    templates = [{"id": name, "tier": "fallback", "text": name} for name in ("A", "B")]
    rng = random.Random(4)
    picks = [
        _select_template(season_id=1, current_week=1, templates=templates, context={}, rng=rng)["id"]
        for _ in range(12)
    ]
    assert all(a != b for a, b in zip(picks, picks[1:]))
