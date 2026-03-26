"""Pandora's Box twist implementation."""

from __future__ import annotations

import json
from random import Random
import sqlite3
from typing import Any

from backend.app.engine.modifiers import apply_modifier
from backend.app.models.attributes import AttributeName
from backend.app.models.event import EventType
from backend.app.models.houseguest import HouseguestStatus
from backend.app.models.relationship import RelationshipNetwork
from backend.app.models.season import Season
from backend.app.models.week import Week
from backend.db.queries import insert_event

from .base_twist import BaseTwist


class PandorasBoxTwist(BaseTwist):
    """Offers HoH a risky choice with house-wide consequences."""

    twist_type = "pandoras_box"

    def get_description(self) -> str:
        return "HoH can open Pandora's Box for a high-risk, high-variance outcome."

    def activate(
        self,
        season: Season,
        week: Week,
        *,
        connection: sqlite3.Connection,
        rng: Random,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        del season, connection, rng, params
        return {"activated": True, "week_id": week.id}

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
        if week.hoh_id is None:
            return {"resolved": False, "reason": "hoh_not_set"}
        hoh = next((houseguest for houseguest in season.houseguests if houseguest.id == week.hoh_id), None)
        if hoh is None or hoh.status != HouseguestStatus.ACTIVE:
            return {"resolved": False, "reason": "hoh_missing_or_inactive"}

        risk_tolerance = hoh.attributes.get(AttributeName.RISK_TOLERANCE).effective_value
        open_probability = max(0.05, min(0.95, risk_tolerance / 100.0))
        open_roll = rng.random()
        opened = open_roll <= open_probability

        outcome = "declined"
        if opened:
            positive_outcome = rng.random() <= 0.5
            if positive_outcome:
                outcome = "hoh_buff_house_debuff"
                apply_modifier(
                    houseguest_id=hoh.id,
                    stat_name=AttributeName.COMPOSURE,
                    magnitude=6.0,
                    duration_days=3,
                    source_event_id=None,
                    connection=connection,
                )
                for houseguest in season.houseguests:
                    if houseguest.id == hoh.id or houseguest.status != HouseguestStatus.ACTIVE:
                        continue
                    apply_modifier(
                        houseguest_id=houseguest.id,
                        stat_name=AttributeName.COMPOSURE,
                        magnitude=-2.0,
                        duration_days=2,
                        source_event_id=None,
                        connection=connection,
                    )
            else:
                outcome = "hoh_debuff_house_buff"
                apply_modifier(
                    houseguest_id=hoh.id,
                    stat_name=AttributeName.COMPOSURE,
                    magnitude=-6.0,
                    duration_days=3,
                    source_event_id=None,
                    connection=connection,
                )
                for houseguest in season.houseguests:
                    if houseguest.id == hoh.id or houseguest.status != HouseguestStatus.ACTIVE:
                        continue
                    apply_modifier(
                        houseguest_id=houseguest.id,
                        stat_name=AttributeName.COMPOSURE,
                        magnitude=2.0,
                        duration_days=2,
                        source_event_id=None,
                        connection=connection,
                    )

        event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=3,
            event_type=EventType.TWIST.value,
            description=(
                f"Pandora's Box offered to HoH HG {hoh.id}: "
                f"{'opened' if opened else 'declined'} ({outcome})."
            ),
            involved_houseguests_json=json.dumps([hoh.id]),
            data_json=json.dumps(
                {
                    "twist_type": self.twist_type,
                    "hoh_id": hoh.id,
                    "risk_tolerance": risk_tolerance,
                    "open_probability": open_probability,
                    "open_roll": open_roll,
                    "opened": opened,
                    "outcome": outcome,
                }
            ),
        )
        return {
            "event_id": event_id,
            "hoh_id": hoh.id,
            "risk_tolerance": risk_tolerance,
            "open_probability": open_probability,
            "open_roll": open_roll,
            "opened": opened,
            "outcome": outcome,
        }
