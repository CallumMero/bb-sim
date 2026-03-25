"""Tests for relationship models."""

from __future__ import annotations

from backend.app.models.relationship import (
    PERSONAL_AFFINITY_WEIGHT,
    STRATEGIC_ASSESSMENT_WEIGHT,
    TRUST_WEIGHT,
    Relationship,
    RelationshipNetwork,
)


def test_relationship_overall_sentiment_uses_weighted_average() -> None:
    """overall_sentiment should combine all scales with configured weights."""
    relationship = Relationship(
        houseguest_a_id=1,
        houseguest_b_id=2,
        personal_affinity=50.0,
        strategic_assessment=-30.0,
        trust=70.0,
    )
    expected = (
        50.0 * PERSONAL_AFFINITY_WEIGHT
        + (-30.0) * STRATEGIC_ASSESSMENT_WEIGHT
        + 70.0 * TRUST_WEIGHT
    )
    assert relationship.overall_sentiment == expected


def test_relationship_network_get_mutual_trust_returns_average() -> None:
    """RelationshipNetwork should average trust in both directions."""
    network = RelationshipNetwork(
        season_id=1,
        relationships=[
            Relationship(
                houseguest_a_id=1,
                houseguest_b_id=2,
                personal_affinity=10.0,
                strategic_assessment=5.0,
                trust=60.0,
            ),
            Relationship(
                houseguest_a_id=2,
                houseguest_b_id=1,
                personal_affinity=15.0,
                strategic_assessment=8.0,
                trust=40.0,
            ),
        ],
    )

    assert network.get_mutual_trust(1, 2) == 50.0
