"""Secret Power twist implementation."""

from __future__ import annotations

import json
from random import Random
import sqlite3
from typing import Any

from backend.app.models.attributes import AttributeName
from backend.app.models.event import EventType
from backend.app.models.houseguest import HouseguestStatus
from backend.app.models.relationship import RelationshipNetwork
from backend.app.models.season import Season
from backend.app.models.week import Week
from backend.db.queries import insert_event

from .base_twist import BaseTwist


class SecretPowerTwist(BaseTwist):
    """Assigns a hidden power and resolves discovery checks each week."""

    twist_type = "secret_power"

    def get_description(self) -> str:
        return "A houseguest receives a hidden power that may be discovered over time."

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
        holder_id = int(params["holder_id"]) if params and "holder_id" in params else rng.choice(active_houseguests).id
        season.config["active_secret_power"] = {
            "holder_id": holder_id,
            "weeks_hidden": 0,
            "discovered": False,
            "activated_week": week.week_number,
        }
        self._persist_season_config(season, connection)
        event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=1,
            event_type=EventType.TWIST.value,
            description=f"Secret Power twist activated for HG {holder_id}.",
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
        state = dict(season.config.get("active_secret_power", {}))
        if not state:
            return {"resolved": False, "reason": "secret_power_not_active"}
        if state.get("discovered", False):
            return {"resolved": False, "reason": "already_discovered", "holder_id": state.get("holder_id")}

        holder_id = int(state["holder_id"])
        holder = next((houseguest for houseguest in season.houseguests if houseguest.id == holder_id), None)
        if holder is None:
            return {"resolved": False, "reason": "holder_not_found", "holder_id": holder_id}

        weeks_hidden = int(state.get("weeks_hidden", 0)) + 1
        state["weeks_hidden"] = weeks_hidden
        holder_deceptiveness = holder.attributes.get(AttributeName.DECEPTIVENESS).effective_value
        active_house = [houseguest for houseguest in season.houseguests if houseguest.status == HouseguestStatus.ACTIVE]
        avg_house_perceptiveness = (
            sum(houseguest.attributes.get(AttributeName.PERCEPTIVENESS).effective_value for houseguest in active_house)
            / len(active_house)
            if active_house
            else 50.0
        )
        discovery_probability = max(
            0.02,
            min(
                0.95,
                0.08
                + (weeks_hidden * 0.08)
                + ((avg_house_perceptiveness - holder_deceptiveness) / 250.0),
            ),
        )
        roll_value = rng.random()
        discovered = roll_value <= discovery_probability
        state["discovered"] = discovered
        season.config["active_secret_power"] = state
        self._persist_season_config(season, connection)

        event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=7,
            event_type=EventType.TWIST.value,
            description=(
                f"Secret Power discovery check for HG {holder_id}: "
                f"{'DISCOVERED' if discovered else 'still hidden'}."
            ),
            involved_houseguests_json=json.dumps([holder_id]),
            data_json=json.dumps(
                {
                    "twist_type": self.twist_type,
                    "holder_id": holder_id,
                    "weeks_hidden": weeks_hidden,
                    "discovery_probability": discovery_probability,
                    "roll_value": roll_value,
                    "discovered": discovered,
                }
            ),
        )
        return {
            "event_id": event_id,
            "holder_id": holder_id,
            "weeks_hidden": weeks_hidden,
            "discovery_probability": discovery_probability,
            "roll_value": roll_value,
            "discovered": discovered,
        }
