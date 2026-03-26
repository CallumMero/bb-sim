"""Battle Back twist implementation."""

from __future__ import annotations

import json
from random import Random
import sqlite3
from typing import Any

from backend.app.engine.probability import calculate_probability_distribution, weighted_random_select
from backend.app.engine.relationships import update_relationship
from backend.app.models.attributes import AttributeName
from backend.app.models.event import EventType
from backend.app.models.houseguest import HouseguestStatus
from backend.app.models.relationship import RelationshipNetwork
from backend.app.models.season import Season
from backend.app.models.week import Week
from backend.db.queries import insert_event

from .base_twist import BaseTwist


class BattleBackTwist(BaseTwist):
    """Allows a recently-evicted houseguest to fight back into the game."""

    twist_type = "battle_back"

    def get_description(self) -> str:
        return "Recently evicted houseguests compete for a chance to re-enter."

    def activate(
        self,
        season: Season,
        week: Week,
        *,
        connection: sqlite3.Connection,
        rng: Random,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=7,
            event_type=EventType.TWIST.value,
            description="Battle Back twist activated.",
            involved_houseguests_json="[]",
            data_json=json.dumps({"twist_type": self.twist_type}),
        )
        return {"event_id": event_id, "twist_type": self.twist_type}

    def resolve(
        self,
        season: Season,
        week: Week,
        *,
        relationships: RelationshipNetwork,
        connection: sqlite3.Connection,
        rng: Random,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        del params
        candidates = [
            houseguest
            for houseguest in season.houseguests
            if houseguest.status in {HouseguestStatus.EVICTED, HouseguestStatus.JURY}
        ]
        if not candidates:
            return {"reentered_houseguest_id": None, "reason": "no_eligible_evicted_houseguests"}

        recent_count = min(5, len(candidates))
        sorted_candidates = sorted(candidates, key=lambda candidate: candidate.eviction_week or 0, reverse=True)
        battle_back_pool = sorted_candidates[:recent_count]

        scores: list[tuple[int, float]] = []
        for candidate in battle_back_pool:
            score = (
                candidate.attributes.get(AttributeName.STRENGTH).effective_value * 0.35
                + candidate.attributes.get(AttributeName.ENDURANCE).effective_value * 0.25
                + candidate.attributes.get(AttributeName.FOCUS).effective_value * 0.20
                + candidate.attributes.get(AttributeName.GAME_AWARENESS).effective_value * 0.20
            )
            scores.append((candidate.id, max(0.1, score)))
        distribution, _ = calculate_probability_distribution(scores, minimum_floor=0.02)
        winner_id, roll_value = weighted_random_select(distribution, rng=rng)
        winner = next(houseguest for houseguest in season.houseguests if houseguest.id == winner_id)

        winner.status = HouseguestStatus.ACTIVE
        winner.eviction_week = None
        winner.finish_position = None
        connection.execute(
            """
            UPDATE houseguests
            SET status = ?, eviction_week = NULL, finish_position = NULL
            WHERE id = ?;
            """,
            (HouseguestStatus.ACTIVE.value, winner.id),
        )

        active_houseguests = [
            houseguest for houseguest in season.houseguests if houseguest.status == HouseguestStatus.ACTIVE and houseguest.id != winner.id
        ]
        trust_drop_by_id: dict[int, float] = {}
        for houseguest in active_houseguests:
            trust_drop = rng.uniform(20.0, 30.0)
            trust_drop_by_id[houseguest.id] = trust_drop
            update_relationship(
                houseguest.id,
                winner.id,
                "trust",
                -trust_drop,
                relationships=relationships,
                connection=connection,
                season_id=season.id,
                week_id=week.id,
                day_number=7,
                reason="battle_back_reentry",
                source_event_type=EventType.TWIST.value,
            )

        event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=7,
            event_type=EventType.TWIST.value,
            description=f"Battle Back winner HG {winner.id} re-entered the game.",
            involved_houseguests_json=json.dumps([winner.id] + [candidate.id for candidate in battle_back_pool]),
            data_json=json.dumps(
                {
                    "twist_type": self.twist_type,
                    "winner_id": winner.id,
                    "roll_value": roll_value,
                    "distribution": distribution,
                    "trust_drop_by_id": trust_drop_by_id,
                }
            ),
        )
        return {
            "event_id": event_id,
            "reentered_houseguest_id": winner.id,
            "distribution": distribution,
            "trust_drop_by_id": trust_drop_by_id,
        }
