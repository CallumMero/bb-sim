"""RULE-07: compare the same legal replacement pool under different HoHs."""

import random
from unittest.mock import patch

import pytest

from backend.app.engine import nominations
from backend.app.engine.nomination_emotions import NominationEmotions
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import AttributeName as A
from backend.app.models.houseguest import HouseguestStatus
from backend.tests.test_nominations import _build_houseguest, _recognition_case


@pytest.mark.parametrize("stat", [1, 25, 50, 75, 100])
def test_response_depends_on_the_candidate_and_hoh(stat: int) -> None:
    cast, network = _recognition_case(100, -80)
    hoh = cast[0]
    target = network.get_relationship(1, 2)
    assert target
    hoh.attributes.get(A.ADAPTABILITY).current_value = stat
    hoh.attributes.get(A.RISK_TOLERANCE).current_value = 101 - stat

    def share() -> float:
        odds = dict(nominations.calculate_nomination_probabilities(hoh, cast, network, disruption=1))
        assert sum(odds.values()) == pytest.approx(1)
        return odds[2]

    threat = 2 + 0.4 * stat / 100
    assert share() == pytest.approx(threat / (1 + threat))
    target.strategic_assessment = 0
    assert share() == 0.5
    target.trust = 80
    trusted = 1 - 0.4 * (1 - (101 - stat) / 100) * 0.8
    assert share() == pytest.approx(trusted / (1 + trusted))
    target.trust = 0
    target.personal_affinity = -80
    hoh.attributes.get(A.COMPOSURE).current_value = stat
    rival = 1 + 2 * (1.8 - 0.016 * stat) * (1 + 0.4 * (1 - stat / 100))
    assert share() == pytest.approx(rival / (1 + rival))


@pytest.mark.parametrize(
    "saved,winner,weight", [(4, 4, 1), (4, 6, 0.5), (4, 5, 0.5), (5, 6, 0), (4, 1, 0), (5, 5, 0), (4, None, 0)]
)
def test_actual_replacement_selection(saved: int, winner: int | None, weight: float) -> None:
    cast, network = _recognition_case(100, -80)
    rival = network.get_relationship(1, 3)
    assert rival
    rival.personal_affinity = -80
    cast.extend(_build_houseguest(i, str(i)) for i in (4, 5, 6, 7))
    cast[6].status = HouseguestStatus.EVICTED
    if winner != 6:
        cast[5].status = HouseguestStatus.EVICTED
    before = network.model_dump()
    rng = random.Random(29)
    control = random.Random(29)
    # The decision uses current Composure 80 under pressure from the rival.
    # Effective control is 40. The self-save boost uses 80, avoiding double counting.
    grudge = 1 + 2 * 1.16 * (1 + 0.08 * weight)
    threat = 2 + 0.2 * weight
    with patch.object(nominations, "_weighted_pick", wraps=nominations._weighted_pick) as pick:
        result = nominations.select_replacement_nominee(
            cast[0],
            (cast[3], cast[4]),
            cast[saved - 1],
            cast,
            network,
            veto_winner_id=winner,
            rng=rng,
            emotions=NominationEmotions(80, {3: 0.5}),
        )
    odds = dict(pick.call_args.args[0])
    assert odds == pytest.approx({2: threat / (threat + grudge), 3: grudge / (threat + grudge)})
    assert result == (3 if control.random() < odds[3] else 2)
    assert rng.getstate() == control.getstate()
    assert network.model_dump() == before


def test_forced_and_impossible_replacements() -> None:
    cast, network = _recognition_case(100, -80)
    saved = _build_houseguest(4, "Saved")
    guests = [*cast, saved]
    assert (
        nominations.select_replacement_nominee(
            cast[0], (saved, cast[1]), saved, guests, network, veto_winner_id=4, rng=random.Random(3)
        )
        == 3
    )
    with pytest.raises(ValueError, match="No eligible"):
        nominations.select_replacement_nominee(
            cast[0], (saved, cast[1]), saved, guests, network, veto_winner_id=3, rng=random.Random(3)
        )


def test_same_roll_can_switch_the_replacement_after_a_self_save() -> None:
    cast, network = _recognition_case(100, -80)
    saved, other = _build_houseguest(4, "Saved"), _build_houseguest(5, "Other")
    hoh = cast[0]
    # Seed 19 draws 0.6771 between 2/3 and 2.4/3.4.
    for adaptability, winner, expected in [(1, 4, 3), (100, 4, 2), (100, 1, 3)]:
        hoh.attributes.get(A.ADAPTABILITY).current_value = adaptability
        assert (
            nominations.select_replacement_nominee(
                hoh,
                (saved, other),
                saved,
                [*cast, saved, other],
                network,
                veto_winner_id=winner,
                rng=random.Random(19),
            )
            == expected
        )


def test_disruption_preserves_floor_for_protected_candidate() -> None:
    cast, network = _recognition_case(100, -100)
    ally = network.get_relationship(1, 3)
    rival = network.get_relationship(1, 2)
    assert ally and rival
    ally.trust = ally.personal_affinity = 100
    rival.personal_affinity = -100
    alliance = Alliance(id=1, season_id=1, name="Core", formation_week=1, member_ids=[1, 3], strength=60, secrecy=80)
    odds = dict(
        nominations.calculate_nomination_probabilities(
            cast[0],
            cast,
            network,
            [alliance],
            current_week=1,
            disruption=1,
        )
    )
    assert odds == pytest.approx({2: 0.98, 3: 0.02})


def _planned_cast(size=7):
    from backend.tests.test_nominations import _build_relationship_network

    cast = [_build_houseguest(i, str(i)) for i in range(1, size + 1)]
    cast[0].attributes.get(A.GAME_AWARENESS).current_value = 100
    network = _build_relationship_network(cast, 1, 4, target_trust=0, target_affinity=0)
    return cast, network


def test_contingent_backdoor_before_draw_and_immunity():
    cast, network = _planned_cast()
    hoh = cast[0]
    plan = nominations.plan_for_pair(hoh, (2, 3), cast, network, [])
    assert plan.backdoor == 4
    assert plan.disruption(1, 2, 2) == 0
    assert plan.disruption(1, 4, 2) == 1
    for winner in (2, 4):
        with patch.object(nominations, "_weighted_pick", wraps=nominations._weighted_pick) as pick:
            nominations.select_replacement_nominee(
                hoh,
                (cast[1], cast[2]),
                cast[1],
                cast,
                network,
                veto_winner_id=winner,
                plan=plan,
                rng=random.Random(1),
            )
        actual = dict(pick.call_args.args[0])
        if winner == 4:
            assert set(actual) == {5, 6, 7}
        else:
            base = dict(nominations.calculate_nomination_probabilities(hoh, cast, network, excluded_ids={2, 3}))
            assert actual[4] / actual[5] == pytest.approx(3 * base[4] / base[5])
    assert nominations.plan_for_pair(hoh, (2, 3), cast[:6], network, []).backdoor is None
    network.get_relationship(1, 5).strategic_assessment = -80
    assert nominations.plan_for_pair(hoh, (2, 3), cast, network, []).backdoor is None


def test_private_alliance_does_not_change_dual_intent_or_hoh_veto():
    cast, network = _planned_cast(5)
    hoh = cast[0]
    for guest in cast[1:]:
        network.get_relationship(1, guest.id).strategic_assessment = -40
    secret = Alliance(
        id=1, season_id=1, name="Hidden", formation_week=1, member_ids=[2, 3, 4], strength=60, secrecy=100
    )
    outcomes = []
    for alliances in ([], [secret]):
        plan = nominations.plan_for_pair(hoh, (2, 5), cast, network, alliances)
        assert plan.targets == (2, 5)
        assert plan.disruption(1, 5, 5) == 0.5
        assert plan.disruption(1, 4, 5) == 0.25
        outcomes.append(
            nominations.calculate_veto_decision_probability(
                hoh, (cast[1], cast[4]), hoh, network, alliances, plan=plan, houseguests=cast
            )
        )
    assert outcomes[0] == outcomes[1]
    secret.member_ids = [1, 2]
    plan = nominations.plan_for_pair(hoh, (2, 5), cast, network, [secret])
    assert plan.pawn == 2
    assert plan.disruption(1, 2, 2) == 0
    assert plan.disruption(1, 5, 5) == 1
    assert nominations.NominationPlan((2, 5)).disruption(1, 2, 2) == 0


def test_outside_winner_estimates_only_legal_off_block_risk():
    cast, network = _planned_cast()
    hoh, first, second, winner, friend = cast[:5]
    winner.attributes.get(A.GAME_AWARENESS).current_value = 100
    winner.attributes.get(A.RISK_TOLERANCE).current_value = 20

    def odds(guests, plan=None):
        return nominations.calculate_veto_decision_probability(
            winner, (first, second), hoh, network, houseguests=guests, plan=plan
        )

    assert odds(cast[:4]) == (0, 0, 1)
    baseline = odds(cast)
    network.get_relationship(winner.id, friend.id).personal_affinity = 80
    exposed = odds(cast)
    assert exposed[2] > baseline[2]
    assert odds(cast, nominations.NominationPlan((2, 3), backdoor=5)) == exposed
    friend.threat_heat = 100
    assert odds(cast)[2] > exposed[2]
    friend.status = HouseguestStatus.EVICTED
    assert odds(cast) == baseline


def test_retaliation_requires_visible_connection_and_spares_own_allies():
    cast, network = _planned_cast(6)
    alliance = Alliance(id=1, season_id=1, name="Pair", formation_week=1, member_ids=[2, 5], strength=60, secrecy=90)

    def odds(alliances):
        with patch.object(nominations, "_weighted_pick", wraps=nominations._weighted_pick) as pick:
            nominations.select_replacement_nominee(
                cast[0],
                (cast[1], cast[2]),
                cast[1],
                cast,
                network,
                alliances,
                veto_winner_id=2,
                rng=random.Random(3),
            )
        return dict(pick.call_args.args[0])

    baseline = odds([])
    assert odds([alliance]) == baseline
    alliance.secrecy = 10
    exposed = odds([alliance, alliance])
    assert exposed[5] / exposed[6] == pytest.approx(1.1 * baseline[5] / baseline[6])
    own = alliance.model_copy(update={"id": 2, "member_ids": [1, 5]})
    assert odds([own, alliance]) == odds([own])
