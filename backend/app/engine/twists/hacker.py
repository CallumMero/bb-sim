"""Hacker twist implementation."""

from __future__ import annotations

import json
from random import Random
import sqlite3
from typing import Any

from backend.app.engine.probability import calculate_probability_distribution, weighted_random_select
from backend.app.models.attributes import AttributeName
from backend.app.models.event import EventType
from backend.app.models.houseguest import HouseguestStatus
from backend.app.models.relationship import RelationshipNetwork
from backend.app.models.season import Season
from backend.app.models.week import Week
from backend.db.queries import insert_event

from .base_twist import BaseTwist


class HackerTwist(BaseTwist):
    """Awards anonymous power to alter nominations or cancel a vote."""

    twist_type = "hacker"

    def get_description(self) -> str:
        return "A hacker can alter nominations or nullify one vote."

    def activate(
        self,
        season: Season,
        week: Week,
        *,
        connection: sqlite3.Connection,
        rng: Random,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        active_houseguests = [houseguest for houseguest in season.houseguests if houseguest.status == HouseguestStatus.ACTIVE]
        if not active_houseguests:
            return {"holder_id": None, "reason": "no_active_houseguests"}

        if params and "holder_id" in params:
            holder_id = int(params["holder_id"])
        else:
            scores = [
                (
                    houseguest.id,
                    max(
                        0.1,
                        houseguest.attributes.get(AttributeName.INTELLIGENCE).effective_value * 0.5
                        + houseguest.attributes.get(AttributeName.DECEPTIVENESS).effective_value * 0.5,
                    ),
                )
                for houseguest in active_houseguests
            ]
            distribution, _ = calculate_probability_distribution(scores, minimum_floor=0.02)
            holder_id, _ = weighted_random_select(distribution, rng=rng)

        season.config["active_hacker"] = {
            "holder_id": holder_id,
            "week": week.week_number,
            "used": False,
        }
        self._persist_season_config(season, connection)
        event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=2,
            event_type=EventType.TWIST.value,
            description=f"Hacker power awarded to HG {holder_id}.",
            involved_houseguests_json=json.dumps([holder_id]),
            data_json=json.dumps({"twist_type": self.twist_type, "holder_id": holder_id}),
        )
        return {"event_id": event_id, "holder_id": holder_id}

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
        del relationships, params
        state = dict(season.config.get("active_hacker", {}))
        if not state or state.get("used", False):
            return {"resolved": False, "reason": "hacker_not_active"}

        holder_id = int(state.get("holder_id", 0))
        if week.nominee_1_id is None or week.nominee_2_id is None:
            return {"resolved": False, "reason": "nominees_not_set", "holder_id": holder_id}

        decision_roll = rng.random()
        # 60%: alter second nominee. 40%: mark vote cancellation flag.
        if decision_roll <= 0.60:
            excluded_ids = {week.hoh_id, week.nominee_1_id, week.nominee_2_id}
            candidates = [
                houseguest
                for houseguest in season.houseguests
                if houseguest.status == HouseguestStatus.ACTIVE and houseguest.id not in excluded_ids
            ]
            if candidates:
                replacement = rng.choice(candidates)
                old_nominee_2 = week.nominee_2_id
                week.nominee_2_id = replacement.id
                connection.execute(
                    """
                    UPDATE weeks
                    SET nominee_2_id = ?
                    WHERE id = ?;
                    """,
                    (week.nominee_2_id, week.id),
                )
                action = "alter_nominations"
                details = {"old_nominee_2_id": old_nominee_2, "new_nominee_2_id": replacement.id}
            else:
                action = "no_eligible_replacement"
                details = {}
        else:
            action = "cancel_vote_flag"
            details = {"cancel_vote": True}

        state["used"] = True
        season.config["active_hacker"] = state
        self._persist_season_config(season, connection)
        event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=5,
            event_type=EventType.TWIST.value,
            description=f"Hacker action executed: {action}.",
            involved_houseguests_json=json.dumps([holder_id]),
            data_json=json.dumps(
                {
                    "twist_type": self.twist_type,
                    "holder_id": holder_id,
                    "action": action,
                    **details,
                }
            ),
        )
        return {
            "event_id": event_id,
            "holder_id": holder_id,
            "action": action,
            **details,
        }
