"""Tests for Pass 1 alliance stability: metric, formation gate, per-person cap."""

from __future__ import annotations

from pathlib import Path
import random

import pytest

from backend.app.database import transaction
from backend.app.engine.alliances import (
    MAX_ALLIANCES_PER_PERSON,
    calculate_alliance_stability,
    check_alliance_formation_probability,
    form_alliance,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.db.migrations import init_database
from backend.db.queries import insert_houseguest, insert_season


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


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
    name: str = "HG",
    attribute_overrides: dict[AttributeName, float] | None = None,
) -> Houseguest:
    return Houseguest(
        id=houseguest_id,
        season_id=season_id,
        name=name,
        age=28,
        hometown="Testville, TS",
        occupation="Tester",
        archetype="STRATEGIST",
        attributes=_build_attribute_set(houseguest_id, overrides=attribute_overrides),
    )


def _build_network(member_ids: list[int], *, trust: float) -> RelationshipNetwork:
    """Fully-connected directed network with uniform trust."""
    relationships: list[Relationship] = []
    for a in member_ids:
        for b in member_ids:
            if a == b:
                continue
            relationships.append(
                Relationship(
                    houseguest_a_id=a,
                    houseguest_b_id=b,
                    personal_affinity=0.0,
                    strategic_assessment=0.0,
                    trust=trust,
                )
            )
    return RelationshipNetwork(season_id=1, relationships=relationships)


def _insert_houseguests(*, connection, season_id: int, count: int) -> list[int]:
    ids: list[int] = []
    for i in range(count):
        hid = insert_houseguest(
            connection=connection,
            season_id=season_id,
            name=f"HG{i}",
            age=25 + i,
            hometown=f"City {i}, ST",
            occupation="Engineer",
            archetype="STRATEGIST",
        )
        ids.append(hid)
    return ids


# ---------------------------------------------------------------------------
# 1. calculate_alliance_stability behaviour asserts
# ---------------------------------------------------------------------------


def test_loyal_duo_scores_very_high() -> None:
    """A duo of high-loyalty, high-trust members should score >= 85."""
    ids = [1, 2]
    houseguests = [
        _build_houseguest(
            houseguest_id=i,
            season_id=1,
            name=f"H{i}",
            attribute_overrides={AttributeName.LOYALTY: 85.0},
        )
        for i in ids
    ]
    network = _build_network(ids, trust=80.0)
    score = calculate_alliance_stability(ids, houseguests, network)
    assert score >= 85.0, f"Expected loyal duo >= 85, got {score:.2f}"


def test_big_mixed_group_scores_low() -> None:
    """A 6-person group with mixed/low loyalty and moderate trust should score <= 45."""
    ids = list(range(1, 7))
    # Mix of loyalties averaging around 40, trust at 40
    loyalty_values = [30.0, 35.0, 40.0, 42.0, 45.0, 48.0]
    houseguests = [
        _build_houseguest(
            houseguest_id=ids[i],
            season_id=1,
            name=f"H{ids[i]}",
            attribute_overrides={AttributeName.LOYALTY: loyalty_values[i]},
        )
        for i in range(6)
    ]
    network = _build_network(ids, trust=40.0)
    score = calculate_alliance_stability(ids, houseguests, network)
    assert score <= 45.0, f"Expected big mixed group <= 45, got {score:.2f}"


def test_weakest_link_drags_otherwise_good_group_down() -> None:
    """One low-loyalty member drags an otherwise loyal group to a lower score."""
    ids = [1, 2, 3]
    # All high loyalty
    houseguests_loyal = [
        _build_houseguest(
            houseguest_id=i,
            season_id=1,
            name=f"H{i}",
            attribute_overrides={AttributeName.LOYALTY: 80.0},
        )
        for i in ids
    ]
    # Same group but member 3 has very low loyalty
    houseguests_weak = [
        _build_houseguest(
            houseguest_id=i,
            season_id=1,
            name=f"H{i}",
            attribute_overrides={AttributeName.LOYALTY: 80.0 if i != 3 else 20.0},
        )
        for i in ids
    ]
    network = _build_network(ids, trust=70.0)

    score_loyal = calculate_alliance_stability(ids, houseguests_loyal, network)
    score_weak = calculate_alliance_stability(ids, houseguests_weak, network)

    assert score_weak < score_loyal, (
        f"Weakest-link group ({score_weak:.2f}) should score lower than all-loyal ({score_loyal:.2f})"
    )
    # The drag should be meaningful — at least 5 points
    assert score_loyal - score_weak >= 5.0, (
        f"Weakest-link drag should be >= 5 pts, got {score_loyal - score_weak:.2f}"
    )


def test_stability_size_ordering() -> None:
    """Smaller alliances should score higher than larger ones (all else equal)."""
    loyalty = 60.0
    trust = 60.0
    sizes = [2, 3, 4, 5, 6]
    scores: list[float] = []
    for size in sizes:
        ids = list(range(1, size + 1))
        houseguests = [
            _build_houseguest(
                houseguest_id=i,
                season_id=1,
                name=f"H{i}",
                attribute_overrides={AttributeName.LOYALTY: loyalty},
            )
            for i in ids
        ]
        network = _build_network(ids, trust=trust)
        scores.append(calculate_alliance_stability(ids, houseguests, network))

    for i in range(len(scores) - 1):
        assert scores[i] > scores[i + 1], (
            f"Size {sizes[i]} score {scores[i]:.2f} should exceed size {sizes[i+1]} score {scores[i+1]:.2f}"
        )


def test_stability_clamped_to_0_100() -> None:
    """Stability must stay within [0, 100] for extreme inputs."""
    ids = [1, 2]
    # Max loyalty, max trust
    houseguests_max = [
        _build_houseguest(
            houseguest_id=i,
            season_id=1,
            attribute_overrides={AttributeName.LOYALTY: 100.0},
        )
        for i in ids
    ]
    network_max = _build_network(ids, trust=100.0)
    score_max = calculate_alliance_stability(ids, houseguests_max, network_max)
    assert 0.0 <= score_max <= 100.0, f"Expected clamped, got {score_max}"

    # Min loyalty, min trust
    houseguests_min = [
        _build_houseguest(
            houseguest_id=i,
            season_id=1,
            attribute_overrides={AttributeName.LOYALTY: 1.0},
        )
        for i in ids
    ]
    network_min = _build_network(ids, trust=1.0)
    score_min = calculate_alliance_stability(ids, houseguests_min, network_min)
    assert 0.0 <= score_min <= 100.0, f"Expected clamped, got {score_min}"


# ---------------------------------------------------------------------------
# 2. Stability is persisted and round-trips through the loader
# ---------------------------------------------------------------------------


def test_stability_persisted_and_round_trips(tmp_path: Path) -> None:
    """Stability computed at formation should be stored and reloaded correctly."""
    db_path = tmp_path / "stability_persist.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as conn:
        season_id = insert_season(
            connection=conn,
            name="Stability RT",
            status="setup",
            houseguest_count=2,
            config_json="{}",
            current_week=1,
        )
        ids = _insert_houseguests(connection=conn, season_id=season_id, count=2)
        houseguests = [
            _build_houseguest(
                houseguest_id=ids[i],
                season_id=season_id,
                attribute_overrides={AttributeName.LOYALTY: 80.0},
            )
            for i in range(2)
        ]
        network = _build_network(ids, trust=75.0)

        formed = form_alliance(
            member_ids=ids,
            season_id=season_id,
            week_number=1,
            houseguests=houseguests,
            relationships=network,
            connection=conn,
            rng=random.Random(42),
        )
        # stability should be non-default and persisted
        expected_stability = formed.stability
        assert expected_stability > 50.0, f"Expected computed stability > 50 for loyal duo, got {expected_stability}"

        # Read directly from DB
        row = conn.execute(
            "SELECT stability FROM alliances WHERE id = ?;",
            (formed.id,),
        ).fetchone()
        assert row is not None
        assert float(row["stability"]) == pytest.approx(expected_stability, abs=1e-9)


# ---------------------------------------------------------------------------
# 3. High-trust trio CAN form under the relaxed gate
# ---------------------------------------------------------------------------


def test_high_trust_trio_can_form(tmp_path: Path) -> None:
    """A trio where all pairs have high mutual trust should be able to form."""
    db_path = tmp_path / "trio_form.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as conn:
        season_id = insert_season(
            connection=conn,
            name="Trio Form",
            status="setup",
            houseguest_count=3,
            config_json="{}",
            current_week=1,
        )
        ids = _insert_houseguests(connection=conn, season_id=season_id, count=3)
        # High game_awareness so the game_awareness gate passes
        houseguests = [
            _build_houseguest(
                houseguest_id=ids[i],
                season_id=season_id,
                name=f"T{i}",
                attribute_overrides={
                    AttributeName.GAME_AWARENESS: 72.0,
                    AttributeName.LOYALTY: 75.0,
                    AttributeName.CHARISMA: 70.0,
                },
            )
            for i in range(3)
        ]
        # Trust well above threshold (30) for all pairs
        network = _build_network(ids, trust=65.0)

        # Force a formation by using a guaranteed RNG (roll will be 0.0 or near it)
        # We guarantee formation by forming directly
        alliance = form_alliance(
            member_ids=ids,
            season_id=season_id,
            week_number=1,
            houseguests=houseguests,
            relationships=network,
            connection=conn,
            rng=random.Random(7),
        )

        member_count = conn.execute(
            "SELECT COUNT(*) AS c FROM alliance_members WHERE alliance_id = ?;",
            (alliance.id,),
        ).fetchone()["c"]
        assert member_count == 3, f"Expected 3-member alliance row, got {member_count}"
        assert alliance.size == 3


def test_trio_formation_via_probability_check(tmp_path: Path) -> None:
    """check_alliance_formation_probability must produce a trio attempt with nonzero probability."""
    db_path = tmp_path / "trio_prob.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as conn:
        season_id = insert_season(
            connection=conn,
            name="Trio Prob",
            status="setup",
            houseguest_count=3,
            config_json="{}",
            current_week=1,
        )
        ids = _insert_houseguests(connection=conn, season_id=season_id, count=3)
        houseguests = [
            _build_houseguest(
                houseguest_id=ids[i],
                season_id=season_id,
                name=f"TP{i}",
                attribute_overrides={AttributeName.GAME_AWARENESS: 72.0},
            )
            for i in range(3)
        ]
        # Trust above threshold on all pairs
        network = _build_network(ids, trust=65.0)

        attempts = check_alliance_formation_probability(
            houseguests=houseguests,
            relationships=network,
            connection=conn,
            season_id=season_id,
            week_number=1,
            rng=random.Random(999),
            trust_threshold=30.0,
        )

        trio_attempt = next(
            (a for a in attempts if len(a.member_ids) == 3),
            None,
        )
        assert trio_attempt is not None, "Expected a 3-member attempt"
        assert trio_attempt.probability > 0.0, (
            f"Expected nonzero probability for trio, got {trio_attempt.probability}"
        )


# ---------------------------------------------------------------------------
# 4. Per-person cap: houseguest in 3 alliances is not added to a 4th
# ---------------------------------------------------------------------------


def test_per_person_cap_blocks_fourth_alliance(tmp_path: Path) -> None:
    """A houseguest already in 3 active alliances must not be included in a new one."""
    db_path = tmp_path / "cap_test.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as conn:
        season_id = insert_season(
            connection=conn,
            name="Cap Test",
            status="setup",
            houseguest_count=4,
            config_json="{}",
            current_week=1,
        )
        ids = _insert_houseguests(connection=conn, season_id=season_id, count=4)
        hg0, hg1, hg2, hg3 = ids

        # Build houseguests and a high-trust network
        all_ids = ids
        houseguests_map = {
            i: _build_houseguest(
                houseguest_id=i,
                season_id=season_id,
                name=f"C{i}",
                attribute_overrides={AttributeName.GAME_AWARENESS: 72.0},
            )
            for i in all_ids
        }
        network = _build_network(all_ids, trust=70.0)

        def _hgs(member_ids: list[int]) -> list[Houseguest]:
            return [houseguests_map[i] for i in member_ids]

        # Form 3 alliances all containing hg0
        for partner in [hg1, hg2, hg3]:
            form_alliance(
                member_ids=[hg0, partner],
                season_id=season_id,
                week_number=1,
                houseguests=_hgs([hg0, partner]),
                relationships=network,
                connection=conn,
                rng=random.Random(1),
            )

        # Verify hg0 is in exactly 3 active alliances
        count_row = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM alliance_members am
            INNER JOIN alliances a ON a.id = am.alliance_id
            WHERE am.houseguest_id = ?
              AND am.left_week IS NULL
              AND a.status = 'active';
            """,
            (hg0,),
        ).fetchone()
        assert int(count_row["cnt"]) == MAX_ALLIANCES_PER_PERSON

        # Now run formation check — no attempt involving hg0 should succeed
        # (because hg0 is at the cap, any group containing hg0 is skipped)
        all_houseguests = list(houseguests_map.values())
        attempts = check_alliance_formation_probability(
            houseguests=all_houseguests,
            relationships=network,
            connection=conn,
            season_id=season_id,
            week_number=2,
            rng=random.Random(42),
            trust_threshold=30.0,
        )

        # Any attempt that includes hg0 should have been skipped (not appear in results)
        attempts_with_hg0 = [a for a in attempts if hg0 in a.member_ids]
        assert len(attempts_with_hg0) == 0, (
            f"Expected no attempts containing over-cap hg0, found {len(attempts_with_hg0)}"
        )


def test_per_person_cap_constant_is_three() -> None:
    """MAX_ALLIANCES_PER_PERSON must be 3 per design."""
    assert MAX_ALLIANCES_PER_PERSON == 3
