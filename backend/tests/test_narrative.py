"""Tests for Section 17 template narrative engine."""

from __future__ import annotations

from pathlib import Path
import random

from backend.app.database import transaction
from backend.app.engine.narrative import (
    generate_confessional,
    generate_narrative,
    load_templates,
    render_template,
    select_template,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest
from backend.db.migrations import init_database
from backend.db.queries import insert_season


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Return complete baseline 18-stat set."""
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
    """Build a basic houseguest model for narrative tests."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=name,
        age=29,
        hometown="Seattle, WA",
        occupation="Engineer",
        archetype=archetype,
        attributes=_build_attribute_set(houseguest_id),
    )


def test_all_template_files_load_without_parse_errors() -> None:
    """All template JSON files should parse and load."""
    templates = load_templates()
    assert set(templates.keys()) == {"competition", "nomination", "eviction", "diary_room", "social"}
    assert all(len(entries) >= 8 for entries in templates.values())


def test_select_template_prefers_upset_specific_template() -> None:
    """Upset conditions should return an upset-matching template line."""
    templates = load_templates()
    selected = select_template(
        event_type="competition",
        conditions={"is_upset": True, "is_dominant": False, "is_moderate": False, "is_close_finish": False},
        templates=templates,
        rng=random.Random(7),
    )
    assert "Upset" in selected or "upset" in selected or "miracle" in selected


def test_render_template_replaces_placeholders() -> None:
    """render_template should replace all provided variables."""
    rendered = render_template(
        "{winner_name} beats {runner_up_name} at {winner_prob}%.",
        {"winner_name": "Alex", "runner_up_name": "Jordan", "winner_prob": 42.5},
    )
    assert rendered == "Alex beats Jordan at 42.5%."


def test_generate_narrative_for_competition_event_is_readable() -> None:
    """Competition narrative should include names and probability numbers."""
    winner = _build_houseguest(1, "Alex", "COMP_BEAST")
    runner_up = _build_houseguest(2, "Jordan", "STRATEGIST")
    event = Event(
        id=1,
        season_id=1,
        week_id=1,
        day_number=1,
        event_type=EventType.COMPETITION,
        description="Competition resolved.",
        involved_houseguests=[winner.id, runner_up.id],
        data={
            "winner_id": winner.id,
            "winner_probability": 0.42,
            "runner_up_id": runner_up.id,
            "runner_up_probability": 0.31,
            "comp_type": "HOH",
            "category": "mental",
        },
    )
    text = generate_narrative(
        event=event,
        houseguest_lookup={winner.id: winner, runner_up.id: runner_up},
        rng=random.Random(3),
    )
    assert "Alex" in text
    assert "Jordan" in text
    assert "42" in text or "42.0" in text


def test_generate_confessional_varies_by_archetype() -> None:
    """Different archetypes should produce different diary-room voice."""
    event = Event(
        id=2,
        season_id=1,
        week_id=1,
        day_number=2,
        event_type=EventType.NOMINATION,
        description="Nominations were announced.",
        involved_houseguests=[],
        data={},
    )
    comp_beast = _build_houseguest(1, "Rex", "COMP_BEAST")
    manipulator = _build_houseguest(2, "Vera", "MANIPULATOR")

    beast_line = generate_confessional(comp_beast, event, rng=random.Random(1))
    manip_line = generate_confessional(manipulator, event, rng=random.Random(1))
    assert beast_line != manip_line


def test_narrative_rows_persist_with_event_linkage(tmp_path: Path) -> None:
    """Generated narrative should be persisted with event and week linkage."""
    db_path = tmp_path / "narrative_persist.db"
    init_database(str(db_path))
    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Narrative", "active", 2, "{}", 1)
        event = Event(
            id=None,
            season_id=season_id,
            week_id=1,
            day_number=1,
            event_type=EventType.EVICTION,
            description="Eviction happened.",
            involved_houseguests=[1],
            data={"evicted_id": 1, "vote_tally": {1: 5, 2: 2}},
        )
        # Create a week row and event row so FK links are valid.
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
                VALUES (?, ?, ?, ?, ?, '[]', '{}');
                """,
                (season_id, week_id, 1, EventType.EVICTION.value, "Eviction happened."),
            ).lastrowid
        )
        event.id = event_id
        event.week_id = week_id

        text = generate_narrative(event=event, connection=connection, rng=random.Random(5))
        assert len(text) > 10
        row = connection.execute(
            "SELECT * FROM narrative_log WHERE event_id = ?;",
            (event_id,),
        ).fetchone()
        assert row is not None
        assert row["week_id"] == week_id


def test_major_week_events_each_receive_narrative_line(tmp_path: Path) -> None:
    """A week with comp, nomination, veto, and eviction should each render narrative."""
    db_path = tmp_path / "narrative_week.db"
    init_database(str(db_path))
    with transaction(db_path=db_path) as connection:
        season_id = insert_season(connection, "Week Narrative", "active", 2, "{}", 1)
        week_id = int(
            connection.execute(
                "INSERT INTO weeks (season_id, week_number, status) VALUES (?, 1, 'active');",
                (season_id,),
            ).lastrowid
        )

        events = [
            Event(
                id=10,
                season_id=season_id,
                week_id=week_id,
                day_number=1,
                event_type=EventType.COMPETITION,
                description="HoH comp done.",
                involved_houseguests=[1, 2],
                data={
                    "winner_id": 1,
                    "winner_probability": 0.55,
                    "runner_up_id": 2,
                    "runner_up_probability": 0.27,
                    "comp_type": "HOH",
                    "category": "physical",
                },
            ),
            Event(
                id=11,
                season_id=season_id,
                week_id=week_id,
                day_number=2,
                event_type=EventType.NOMINATION,
                description="Noms set.",
                involved_houseguests=[1, 2],
                data={"hoh_id": 1, "nominee_ids": [2, 3], "nomination_style": "strategic"},
            ),
            Event(
                id=12,
                season_id=season_id,
                week_id=week_id,
                day_number=3,
                event_type=EventType.VETO_CEREMONY,
                description="Veto ceremony happened.",
                involved_houseguests=[1, 2],
                data={"event_subtype": "alliance_talk"},
            ),
            Event(
                id=13,
                season_id=season_id,
                week_id=week_id,
                day_number=4,
                event_type=EventType.EVICTION,
                description="Eviction done.",
                involved_houseguests=[2],
                data={"evicted_id": 2, "vote_tally": {2: 4, 3: 3}},
            ),
        ]
        for event in events:
            connection.execute(
                """
                INSERT INTO events (id, season_id, week_id, day_number, event_type, description, involved_houseguests_json, data_json)
                VALUES (?, ?, ?, ?, ?, ?, '[]', '{}');
                """,
                (event.id, season_id, week_id, event.day_number, event.event_type.value, event.description),
            )
            generate_narrative(event=event, connection=connection, rng=random.Random(event.id))

        count = connection.execute(
            """
            SELECT COUNT(*) AS c
            FROM narrative_log
            WHERE week_id = ?;
            """,
            (week_id,),
        ).fetchone()["c"]
        assert count == 4
