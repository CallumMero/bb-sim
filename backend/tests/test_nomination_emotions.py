"""Decision-local pressure, recovery and modifier visibility in nominations."""

import json
from pathlib import Path
import random

import pytest

from backend.app.database import transaction
from backend.app.engine.modifiers import apply_modifier, tick_modifiers
from backend.app.engine.nomination_emotions import NominationEmotions, nomination_emotions
from backend.app.engine.nominations import (
    calculate_nomination_probabilities,
    select_nominees,
    select_replacement_nominee,
)
from backend.app.engine.season_manager import create_season, restore_snapshot
from backend.app.models.attributes import AttributeName
from backend.db.queries import insert_event
from backend.tests.test_nominations import _build_houseguest, _recognition_case


def test_pressure_is_personal_and_cannot_create_dislike() -> None:
    normal = NominationEmotions(100)
    upset = NominationEmotions(100, {2: 0.5})
    assert normal.grudge_multiplier(2, -80) == pytest.approx(1.4)
    assert upset.grudge_multiplier(2, -80) == pytest.approx(3)
    assert upset.grudge_multiplier(3, -80) == normal.grudge_multiplier(3, -80)
    for affinity in (0, 80):
        assert upset.grudge_multiplier(2, affinity) == 1
    for composure in range(1, 101):
        calm = NominationEmotions(composure)
        shaken = NominationEmotions(composure, {2: 0.5})
        for dislike in range(1, 101):
            assert 1 < calm.grudge_multiplier(2, -dislike) < shaken.grudge_multiplier(2, -dislike) <= 5.5


def test_trigger_history_and_modifiers_recover_without_changing_the_guest(tmp_path: Path) -> None:
    db = tmp_path / "history.db"
    create_season({"seed": 3, "houseguest_count": 12}, db_path=db)
    hoh = _build_houseguest(1, "HoH")
    with transaction(db_path=db) as conn:
        conn.execute(
            "UPDATE attributes SET base_value=100, current_value=100 WHERE houseguest_id=1 AND stat_name='composure'"
        )
        for week in (1, 2, 3):
            conn.execute(
                "INSERT INTO weeks(id,season_id,week_number,hoh_id) VALUES (?,1,?,?)",
                (week, week, 2 if week != 2 else 3),
            )

        def event(week: int, kind: str, **data: object) -> None:
            insert_event(conn, 1, week, 1, kind, "Fixture", data_json=json.dumps(data))

        event(1, "nomination", hoh_id=2, nominee_ids=[1, 4])
        event(1, "nomination", hoh_id=2, nominee_ids=[1, 4])
        event(2, "nomination", hoh_id=3, nominee_1_id=1, nominee_2_id=4)
        event(2, "betrayal", betrayer_id=2, betrayed_id=4)
        event(3, "veto_ceremony", veto_used=True, replacement_id=1)
        assert nomination_emotions(conn, hoh, 2).pressure == {}
        assert nomination_emotions(conn, hoh, 3).pressure == {2: 0.35}
        event(3, "nomination", automatic=True, hoh_id=3, nominee_ids=[1, 4])
        event(3, "eviction", nominee_ids=[1, 4])
        assert nomination_emotions(conn, hoh, 3).pressure == {2: 0.35}
        event(3, "eviction", second_hoh_id=3, nominee_ids=[1, 4])
        assert nomination_emotions(conn, hoh, 3).pressure == {2: 0.35, 3: 0.35}
        event(3, "betrayal", betrayer_id=2, betrayed_id=1)
        event(3, "betrayal", betrayer_id=2, betrayed_id=1)
        for week, pressure in [(3, 0.5), (4, 0.25), (5, 0.125)]:
            assert nomination_emotions(conn, hoh, week).pressure == {2: pressure, 3: 0.35 / 2 ** (week - 3)}
        assert nomination_emotions(conn, hoh, 6).pressure == {}
        penalty = apply_modifier(1, AttributeName.COMPOSURE, -5, 1, None, connection=conn)
        assert nomination_emotions(conn, hoh, 3).composure == 95
        tick_modifiers([penalty], connection=conn)
        assert nomination_emotions(conn, hoh, 3).composure == 100
        assert hoh.attributes.get(AttributeName.COMPOSURE).current_value == 50

    restore_snapshot(1, 0, db_path=db)
    with transaction(db_path=db) as conn:
        assert nomination_emotions(conn, hoh, 3).pressure == {}


def test_pressure_changes_choices_without_overwriting_affinity_or_assessment() -> None:
    cast, network = _recognition_case(100, 0)
    hoh = cast[0]
    hoh.attributes.get(AttributeName.COMPOSURE).current_value = 100
    rival = network.get_relationship(1, 2)
    threat = network.get_relationship(1, 3)
    assert rival and threat
    rival.personal_affinity = -80
    threat.strategic_assessment = -80
    original = network.model_dump()
    saved, other = _build_houseguest(4, "Saved"), _build_houseguest(5, "Other")
    for context, share, expected in [(None, 1.4 / 3.4, 3), (NominationEmotions(100, {2: 0.5}), 0.6, 2)]:
        odds = dict(calculate_nomination_probabilities(hoh, cast, network, emotions=context))
        assert odds[2] == pytest.approx(share)
        first, second = select_nominees(hoh, cast, network, emotions=context, rng=random.Random(1))
        assert first == expected
        assert {first, second} == {2, 3}
        assert (
            select_replacement_nominee(
                hoh,
                (other, saved),
                saved,
                [*cast, other, saved],
                network,
                veto_winner_id=4,
                emotions=context,
                rng=random.Random(1),
            )
            == expected
        )
    assert network.model_dump() == original
