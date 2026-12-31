"""Mechanics at fixed sentiment, including real SQLite modifier and ballot paths."""

import random
from unittest.mock import patch

import pytest

from backend.app.database import transaction
from backend.app.engine import nominations
from backend.app.engine.emotion_regulation import current_composure
from backend.app.engine.jury_perception import apply_personality_decay, build_jury_vote_tickets, initial_bitterness
from backend.app.engine.modifiers import apply_modifier, get_active_modifiers, tick_modifiers
from backend.app.engine.personality_drift import apply_weekly_personality_drift
from backend.app.engine.social import argument_probability, check_argument_probability
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import AttributeName as A
from backend.db.migrations import init_database
from backend.db.queries import insert_season
from backend.tests.test_modifiers import _insert_houseguest_with_attributes
from backend.tests.test_nominations import _build_houseguest, _build_relationship_network


@pytest.fixture
def game(tmp_path):
    db = tmp_path / "test.db"
    init_database(str(db))
    with transaction(db_path=db) as conn:
        sid = insert_season(conn, "Response", "active", 3, "{}", 1)
        guests = []
        for name in ("A", "B", "C"):
            key = _insert_houseguest_with_attributes(connection=conn, season_id=sid, name=name, adaptability=50)
            guests.append(_build_houseguest(key, name))
        yield conn, guests


@pytest.mark.parametrize("outcome,base", [("negative", 0.20), ("neutral", 0.05), ("positive", 0.02)])
def test_argument_deescalation_is_symmetric_and_continuous(outcome, base):
    def odds(a, b):
        return argument_probability(0, 0, a, b, outcome)

    assert odds(50, 50) == pytest.approx(base)
    assert odds(10, 90) == odds(90, 10)
    assert odds(10, 10) > odds(10, 90) > odds(90, 90) > 0
    assert odds(45, 50) > odds(46, 50) > odds(100, 50)
    assert argument_probability(-100, 0, 1, 1, "negative") == 0.95


def test_argument_reads_live_state_between_interactions(game):
    conn, guests = game
    a, b = guests[:2]
    network = _build_relationship_network(guests, a.id, b.id, target_trust=0)
    apply_modifier(a.id, A.COMPOSURE, -20, 2, None, connection=conn)
    event = check_argument_probability(a, b, network, rng=random.Random(1), connection=conn, outcome="negative")
    assert event and event.data["probability"] == pytest.approx(0.20 * 1.32**0.5)
    assert current_composure(a, conn) == 25
    assert current_composure(b, conn) == 45


@pytest.mark.parametrize("adapt", [1, 50, 100])
@pytest.mark.parametrize("amount", [-15, 15])
def test_recovery_is_monotone_and_expires_without_reversing(game, adapt, amount):
    conn, guests = game
    guest = guests[0]
    conn.execute(
        "UPDATE attributes SET current_value=? WHERE houseguest_id=? AND stat_name='adaptability'", (adapt, guest.id)
    )
    apply_modifier(guest.id, A.COMPOSURE, amount, 5, None, connection=conn)
    for days in reversed(range(5)):
        tick_modifiers(get_active_modifiers(guest.id, connection=conn), connection=conn)
        assert current_composure(guest, conn) == pytest.approx(50 + amount * (days / 5) ** (0.6 + 0.008 * adapt))
    assert not get_active_modifiers(guest.id, connection=conn)


@pytest.mark.parametrize("expired", [True, False])
def test_drift_preserves_live_modifier_and_does_not_resurrect_expired_one(game, expired):
    conn, guests = game
    guest = guests[0]
    week = conn.execute("INSERT INTO weeks(season_id,week_number,status) VALUES(1,1,'active')").lastrowid
    effect = apply_modifier(guest.id, A.COMPOSURE, -4, 1, None, connection=conn)
    if expired:
        guest.attributes.get(A.COMPOSURE).current_value = 46
        tick_modifiers([effect], connection=conn)
    apply_weekly_personality_drift(
        [guest],
        season_id=1,
        week_id=week,
        week_number=1,
        hoh_id=None,
        nominee_ids=[guest.id],
        replacement_nominee_id=None,
        evicted_id=None,
        connection=conn,
        rng=random.Random(1),
    )
    assert guest.attributes.get(A.COMPOSURE).base_value == 49
    assert current_composure(guest, conn) == current_composure(guest, None) == (49 if expired else 45)


def test_empathy_controls_forgiveness_independently_of_composure():
    guest = _build_houseguest(1, "Juror")
    for composure in (1, 50, 100):
        guest.attributes.get(A.COMPOSURE).current_value = composure
        for empathy, remaining in [(1, 68.94), (50, 66), (100, 61)]:
            guest.attributes.get(A.EMPATHY).current_value = empathy
            assert apply_personality_decay(juror=guest, respect=50, bitterness=70) == pytest.approx((50, remaining))
    assert all(initial_bitterness(x) > initial_bitterness(x + 1) for x in range(100))
    for threshold in (35, 40, 50):
        assert initial_bitterness(threshold - 1e-6) == pytest.approx(initial_bitterness(threshold))


def test_jury_vote_regulates_action_without_rewriting_bitterness(game):
    conn, guests = game
    juror, a, b = guests

    def vote():
        return dict(
            build_jury_vote_tickets(
                juror, [a, b], season_id=1, week_number=1, relationships=[], comp_wins={}, connection=conn
            )[0]
        )

    vote()
    conn.execute("UPDATE jury_bitterness SET bitterness=CASE WHEN finalist_id=? THEN 70 ELSE 0 END", (a.id,))
    for c in (1, 50, 100):
        conn.execute(
            "UPDATE attributes SET current_value=? WHERE houseguest_id=? AND stat_name='composure'", (c, juror.id)
        )
        weight = 0.5 ** (1.8 - 0.016 * c)
        assert vote() == pytest.approx({a.id: weight / (1 + weight), b.id: 1 / (1 + weight)})
        assert conn.execute("SELECT SUM(bitterness) FROM jury_bitterness").fetchone()[0] == 70


def test_pawn_odds_use_visible_support_preserve_floors_and_reward_safety():
    guests = [_build_houseguest(i, str(i)) for i in range(1, 6)]
    hoh = guests[0]
    network = _build_relationship_network(guests, 1, 2)
    alliance = Alliance(id=1, season_id=1, name="Pair", formation_week=1, member_ids=[3, 4], strength=70, secrecy=100)

    def odds(awareness, alliances):
        hoh.attributes.get(A.GAME_AWARENESS).current_value = awareness
        with patch.object(nominations, "_weighted_pick", side_effect=[2, 3]) as pick:
            nominations.select_nominees(hoh, guests, network, alliances, rng=random.Random(3))
        dist = dict(pick.call_args.args[0])
        assert sum(dist.values()) == pytest.approx(1)
        assert min(dist.values()) >= 0.02
        return dist

    neutral = odds(100, [])
    network.get_relationship(5, 3).personal_affinity = -100
    assert odds(100, [alliance]) == neutral
    alliance.secrecy = 10
    assert odds(100, [alliance])[3] > neutral[3]
    guests[4].threat_heat = 100
    assert odds(65, [])[5] > odds(80, [])[5] > odds(100, [])[5]
    assert odds(100, [])[3] > odds(100, [])[5]
