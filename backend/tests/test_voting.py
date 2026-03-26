"""Tests for Section 13 probability-based voting engine."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import random

import pytest

from backend.app.database import transaction
from backend.app.engine.probability import weighted_random_select
from backend.app.engine.voting import (
    VoteResult,
    calculate_campaign_effectiveness,
    calculate_vote_probability,
    run_eviction_vote,
)
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.db.migrations import init_database
from backend.db.queries import insert_attribute, insert_houseguest, insert_season


def _build_attribute_set(houseguest_id: int) -> AttributeSet:
    """Return full 18-stat baseline attribute set."""
    attributes: dict[AttributeName, Attribute] = {}
    for stat_name in AttributeName:
        attributes[stat_name] = Attribute(
            houseguest_id=houseguest_id,
            stat_name=stat_name,
            base_value=50,
            current_value=50.0,
        )
    return AttributeSet(attributes=attributes)


def _build_houseguest(houseguest_id: int, name: str) -> Houseguest:
    """Return baseline houseguest model."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=name,
        age=30,
        hometown="Seattle, WA",
        occupation="Engineer",
        archetype="STRATEGIST",
        status=HouseguestStatus.ACTIVE,
        attributes=_build_attribute_set(houseguest_id),
    )


def _build_relationship_network(houseguests: list[Houseguest]) -> RelationshipNetwork:
    """Create complete directed relationship graph with neutral defaults."""
    relationships: list[Relationship] = []
    for source in houseguests:
        for target in houseguests:
            if source.id == target.id:
                continue
            relationships.append(
                Relationship(
                    houseguest_a_id=source.id,
                    houseguest_b_id=target.id,
                    personal_affinity=0.0,
                    strategic_assessment=0.0,
                    trust=0.0,
                )
            )
    return RelationshipNetwork(season_id=1, relationships=relationships)


def _set_relationship(
    network: RelationshipNetwork,
    source_id: int,
    target_id: int,
    *,
    affinity: float,
    strategic: float,
    trust: float,
) -> None:
    """Set one directed relationship in an existing network."""
    relationship = network.get_relationship(source_id, target_id)
    if relationship is None:
        raise ValueError("relationship missing")
    relationship.personal_affinity = affinity
    relationship.strategic_assessment = strategic
    relationship.trust = trust


def test_alliance_member_has_lower_probability_of_being_evicted() -> None:
    """Alliance loyalty should lower eviction probability against ally nominee."""
    voter = _build_houseguest(1, "Voter")
    nominee_a = _build_houseguest(2, "Nominee A")
    nominee_b = _build_houseguest(3, "Nominee B")
    relationships = _build_relationship_network([voter, nominee_a, nominee_b])

    # Voter likes/trusts nominee A more than nominee B.
    _set_relationship(relationships, voter.id, nominee_a.id, affinity=45.0, strategic=15.0, trust=35.0)
    _set_relationship(relationships, voter.id, nominee_b.id, affinity=-35.0, strategic=-25.0, trust=-30.0)

    alliances = [
        Alliance(
            id=1,
            season_id=1,
            name="Core",
            formation_week=1,
            member_ids=[voter.id, nominee_a.id],
            strength=60.0,
            secrecy=55.0,
        )
    ]
    prob_evict_a, prob_evict_b = calculate_vote_probability(
        voter=voter,
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        relationships=relationships,
        alliances=alliances,
    )
    assert prob_evict_a < prob_evict_b
    assert (prob_evict_a + prob_evict_b) == pytest.approx(1.0, abs=1e-10)


def test_ten_thousand_vote_rolls_match_probability_within_two_percent() -> None:
    """Repeated weighted vote rolls should match expected probability."""
    voter = _build_houseguest(1, "Voter")
    nominee_a = _build_houseguest(2, "Nominee A")
    nominee_b = _build_houseguest(3, "Nominee B")
    relationships = _build_relationship_network([voter, nominee_a, nominee_b])

    _set_relationship(relationships, voter.id, nominee_a.id, affinity=-45.0, strategic=-40.0, trust=-35.0)
    _set_relationship(relationships, voter.id, nominee_b.id, affinity=30.0, strategic=15.0, trust=20.0)
    prob_evict_a, prob_evict_b = calculate_vote_probability(
        voter=voter,
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        relationships=relationships,
        alliances=None,
    )

    rng = random.Random(20260325)
    wins: Counter[int] = Counter()
    for _ in range(10_000):
        voted_id, _ = weighted_random_select([(nominee_a.id, prob_evict_a), (nominee_b.id, prob_evict_b)], rng=rng)
        wins[voted_id] += 1

    observed_a = wins[nominee_a.id] / 10_000
    observed_b = wins[nominee_b.id] / 10_000
    assert observed_a == pytest.approx(prob_evict_a, abs=0.02)
    assert observed_b == pytest.approx(prob_evict_b, abs=0.02)


def test_run_eviction_vote_tallies_majority_and_records_votes(tmp_path: Path) -> None:
    """Eviction vote should record all votes and return majority evictee."""
    db_path = tmp_path / "voting_majority.db"
    init_database(str(db_path))

    with transaction(db_path=db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name="Voting Test",
            status="active",
            houseguest_count=6,
            config_json="{}",
            current_week=1,
        )
        week_id = int(
            connection.execute(
                "INSERT INTO weeks (season_id, week_number, status) VALUES (?, 1, 'active');",
                (season_id,),
            ).lastrowid
        )

        ids: list[int] = []
        for index in range(6):
            hg_id = insert_houseguest(
                connection=connection,
                season_id=season_id,
                name=f"HG{index+1}",
                age=28,
                hometown="Seattle, WA",
                occupation="Engineer",
                archetype="STRATEGIST",
            )
            ids.append(hg_id)
            for attribute in _build_attribute_set(hg_id).attributes.values():
                insert_attribute(
                    connection=connection,
                    houseguest_id=hg_id,
                    stat_name=attribute.stat_name.value,
                    base_value=attribute.base_value,
                    current_value=attribute.current_value,
                )

        houseguests = [_build_houseguest(hg_id, f"HG{index+1}") for index, hg_id in enumerate(ids)]
        for houseguest in houseguests:
            houseguest.season_id = season_id

        hoh = houseguests[0]
        nominee_a = houseguests[1]
        nominee_b = houseguests[2]
        voters = houseguests
        relationships = _build_relationship_network(houseguests)

        # Tilt all voters toward evicting nominee A.
        for voter in houseguests[3:]:
            _set_relationship(relationships, voter.id, nominee_a.id, affinity=-60.0, strategic=-45.0, trust=-50.0)
            _set_relationship(relationships, voter.id, nominee_b.id, affinity=20.0, strategic=15.0, trust=25.0)

        campaign_map = {
            nominee_a.id: calculate_campaign_effectiveness(nominee_a, houseguests[3:], relationships),
            nominee_b.id: calculate_campaign_effectiveness(nominee_b, houseguests[3:], relationships),
        }
        result = run_eviction_vote(
            voters=voters,
            nominee_a=nominee_a,
            nominee_b=nominee_b,
            hoh=hoh,
            week_id=week_id,
            connection=connection,
            rng=random.Random(77),
            relationships=relationships,
            alliances=None,
            campaign_effectiveness=campaign_map,
        )

        assert result.tally[result.evicted_id] > result.tally[
            nominee_b.id if result.evicted_id == nominee_a.id else nominee_a.id
        ]
        stored_vote_count = connection.execute(
            "SELECT COUNT(*) AS c FROM votes WHERE week_id = ?;",
            (week_id,),
        ).fetchone()["c"]
        assert stored_vote_count == 3  # six HGs total minus HoH and two nominees


def test_hoh_tiebreaker_is_used_on_even_split(monkeypatch: pytest.MonkeyPatch) -> None:
    """When votes tie, HoH tiebreak should resolve the eviction."""
    hoh = _build_houseguest(1, "HoH")
    nominee_a = _build_houseguest(2, "Nominee A")
    nominee_b = _build_houseguest(3, "Nominee B")
    voter_1 = _build_houseguest(4, "Voter 1")
    voter_2 = _build_houseguest(5, "Voter 2")
    relationships = _build_relationship_network([hoh, nominee_a, nominee_b, voter_1, voter_2])

    predetermined_votes = iter(
        [
            VoteResult(voter_id=voter_1.id, voted_to_evict_id=nominee_a.id, probability_evict_a=0.6, probability_evict_b=0.4, roll_value=0.4),
            VoteResult(voter_id=voter_2.id, voted_to_evict_id=nominee_b.id, probability_evict_a=0.4, probability_evict_b=0.6, roll_value=0.6),
        ]
    )

    def _fake_cast_vote(*args, **kwargs):  # noqa: ANN002, ANN003
        return next(predetermined_votes)

    monkeypatch.setattr("backend.app.engine.voting.cast_vote", _fake_cast_vote)

    class _StubConnection:
        def execute(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return self

    result = run_eviction_vote(
        voters=[hoh, nominee_a, nominee_b, voter_1, voter_2],
        nominee_a=nominee_a,
        nominee_b=nominee_b,
        hoh=hoh,
        week_id=1,
        connection=_StubConnection(),  # cast_vote patched, so connection is unused
        rng=random.Random(9),
        relationships=relationships,
        alliances=None,
        campaign_effectiveness=None,
    )

    assert result.tie_breaker_used is True
    assert result.hoh_tiebreak_vote in {nominee_a.id, nominee_b.id}
    assert result.evicted_id in {nominee_a.id, nominee_b.id}
