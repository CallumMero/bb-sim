"""Relationship models for the three-scale social graph."""

from __future__ import annotations

from pydantic import BaseModel, Field, PrivateAttr

RELATIONSHIP_MIN_VALUE: float = -100.0
RELATIONSHIP_MAX_VALUE: float = 100.0
PERSONAL_AFFINITY_WEIGHT: float = 0.30
STRATEGIC_ASSESSMENT_WEIGHT: float = 0.30
TRUST_WEIGHT: float = 0.40


class Relationship(BaseModel):
    """A directed relationship from houseguest A to houseguest B."""

    houseguest_a_id: int = Field(gt=0)
    houseguest_b_id: int = Field(gt=0)
    personal_affinity: float = Field(default=0.0, ge=RELATIONSHIP_MIN_VALUE, le=RELATIONSHIP_MAX_VALUE)
    strategic_assessment: float = Field(default=0.0, ge=RELATIONSHIP_MIN_VALUE, le=RELATIONSHIP_MAX_VALUE)
    trust: float = Field(default=0.0, ge=RELATIONSHIP_MIN_VALUE, le=RELATIONSHIP_MAX_VALUE)

    @property
    def overall_sentiment(self) -> float:
        """Return a weighted summary sentiment across all three scales."""
        return (
            self.personal_affinity * PERSONAL_AFFINITY_WEIGHT
            + self.strategic_assessment * STRATEGIC_ASSESSMENT_WEIGHT
            + self.trust * TRUST_WEIGHT
        )

    @property
    def is_allied(self) -> bool:
        """Return True when strategic assessment indicates alliance."""
        return self.strategic_assessment > 50.0

    @property
    def is_rival(self) -> bool:
        """Return True when strategic assessment indicates rivalry."""
        return self.strategic_assessment < -50.0

    @property
    def is_trusted(self) -> bool:
        """Return True when trust indicates a reliable relationship."""
        return self.trust > 40.0


class RelationshipNetwork(BaseModel):
    """Container and query helpers for season-wide relationships."""

    season_id: int | None = Field(default=None, gt=0)
    relationships: list[Relationship] = Field(default_factory=list)

    _index: dict[tuple[int, int], "Relationship"] | None = PrivateAttr(default=None)

    def _build_index(self) -> dict[tuple[int, int], "Relationship"]:
        """Build the (a_id, b_id) -> Relationship lookup index."""
        return {
            (relationship.houseguest_a_id, relationship.houseguest_b_id): relationship
            for relationship in self.relationships
        }

    def get_relationship(self, houseguest_a_id: int, houseguest_b_id: int) -> Relationship | None:
        """Return a single directed relationship if it exists (O(1) cached lookup)."""
        if self._index is None or len(self._index) != len(self.relationships):
            self._index = self._build_index()
        return self._index.get((houseguest_a_id, houseguest_b_id))

    def get_all_for_houseguest(self, houseguest_id: int) -> list[Relationship]:
        """Return all directed relationships originating from one houseguest."""
        return [
            relationship
            for relationship in self.relationships
            if relationship.houseguest_a_id == houseguest_id
        ]

    def get_mutual_trust(self, houseguest_a_id: int, houseguest_b_id: int) -> float | None:
        """Return average trust between two houseguests when both directions exist."""
        forward_relationship = self.get_relationship(houseguest_a_id, houseguest_b_id)
        reverse_relationship = self.get_relationship(houseguest_b_id, houseguest_a_id)
        if forward_relationship is None or reverse_relationship is None:
            return None
        return (forward_relationship.trust + reverse_relationship.trust) / 2.0
