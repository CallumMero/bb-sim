"""Double Eviction twist implementation."""

from __future__ import annotations

import json
from random import Random
import sqlite3
from typing import Any

from backend.app.engine.alliances import remove_evictee_from_alliances
from backend.app.engine.modifiers import apply_modifier
from backend.app.engine.nomination_emotions import nomination_emotions
from backend.app.engine.nominations import select_nominees
from backend.app.engine.probability import weighted_random_select
from backend.app.engine.rules import rules_for_config
from backend.app.engine.voting import calculate_vote_probability
from backend.app.models.alliance import Alliance, AllianceStatus
from backend.app.models.attributes import AttributeName
from backend.app.models.event import EventType
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import RelationshipNetwork
from backend.app.models.season import Season
from backend.app.models.week import Week
from backend.db.queries import insert_event

from .base_twist import BaseTwist


def _load_active_alliances(connection: sqlite3.Connection, season_id: int) -> list[Alliance]:
    """Load active alliances and their members."""
    rows = connection.execute(
        """
        SELECT *
        FROM alliances
        WHERE season_id = ? AND status = ?;
        """,
        (season_id, AllianceStatus.ACTIVE.value),
    ).fetchall()
    alliances: list[Alliance] = []
    for row in rows:
        member_rows = connection.execute(
            """
            SELECT houseguest_id
            FROM alliance_members
            WHERE alliance_id = ?
              AND left_week IS NULL
            ORDER BY houseguest_id ASC;
            """,
            (row["id"],),
        ).fetchall()
        alliances.append(
            Alliance(
                id=int(row["id"]),
                season_id=int(row["season_id"]),
                name=str(row["name"]),
                formation_week=int(row["formation_week"]),
                member_ids=[int(member_row["houseguest_id"]) for member_row in member_rows],
                strength=float(row["strength"]),
                secrecy=float(row["secrecy"]),
                status=AllianceStatus(str(row["status"])),
                dissolved_week=int(row["dissolved_week"]) if row["dissolved_week"] is not None else None,
            )
        )
    return alliances


class DoubleEvictionTwist(BaseTwist):
    """Compresses the cycle and produces a second eviction in one week."""

    twist_type = "double_eviction"

    def get_description(self) -> str:
        return "Two houseguests are evicted during the same week."

    def activate(
        self,
        season: Season,
        week: Week,
        *,
        connection: sqlite3.Connection,
        rng: Random,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        week.is_double_eviction = True
        for houseguest in season.houseguests:
            if houseguest.status != HouseguestStatus.ACTIVE:
                continue
            adaptability = houseguest.attributes.get(AttributeName.ADAPTABILITY).effective_value
            if adaptability >= 60.0:
                apply_modifier(
                    houseguest_id=houseguest.id,
                    stat_name=AttributeName.ADAPTABILITY,
                    magnitude=2.0,
                    duration_days=2,
                    source_event_id=None,
                    connection=connection,
                )
        event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=7,
            event_type=EventType.TWIST.value,
            description="Double Eviction twist activated.",
            involved_houseguests_json="[]",
            data_json=json.dumps({"twist_type": self.twist_type}),
        )
        return {"event_id": event_id, "twist_type": self.twist_type}

    def _mark_evicted(
        self,
        season: Season,
        houseguest: Houseguest,
        week_number: int,
        *,
        connection: sqlite3.Connection,
    ) -> None:
        houseguest.eviction_week = week_number
        houseguest.finish_position = len([hg for hg in season.houseguests if hg.status == HouseguestStatus.ACTIVE])
        remaining_active = len(
            [hg for hg in season.houseguests if hg.status == HouseguestStatus.ACTIVE and hg.id != houseguest.id]
        )
        if rules_for_config(season.config).joins_jury(remaining_active):
            houseguest.status = HouseguestStatus.JURY
        else:
            houseguest.status = HouseguestStatus.EVICTED
        connection.execute(
            """
            UPDATE houseguests
            SET status = ?, eviction_week = ?, finish_position = ?
            WHERE id = ?;
            """,
            (houseguest.status.value, houseguest.eviction_week, houseguest.finish_position, houseguest.id),
        )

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
        active_houseguests = [houseguest for houseguest in season.houseguests if houseguest.status == HouseguestStatus.ACTIVE]
        if len(active_houseguests) < 4:
            return {"second_evicted_id": None, "reason": "not_enough_active_houseguests"}

        # Fast mini-cycle: quick HoH + nominations + immediate vote, no veto.
        second_hoh = rng.choice(active_houseguests)
        alliances = _load_active_alliances(connection, season.id)
        nominee_1_id, nominee_2_id = select_nominees(
            hoh=second_hoh,
            houseguests=season.houseguests,
            relationships=relationships,
            alliances=alliances,
            emotions=nomination_emotions(connection, second_hoh, week.week_number),
            rng=rng,
        )
        nominee_a = next(houseguest for houseguest in season.houseguests if houseguest.id == nominee_1_id)
        nominee_b = next(houseguest for houseguest in season.houseguests if houseguest.id == nominee_2_id)
        eligible_voters = [
            houseguest
            for houseguest in season.houseguests
            if houseguest.status == HouseguestStatus.ACTIVE
            and houseguest.id not in {second_hoh.id, nominee_a.id, nominee_b.id}
        ]
        tally = {nominee_a.id: 0, nominee_b.id: 0}
        for voter in eligible_voters:
            prob_a, prob_b = calculate_vote_probability(
                voter=voter,
                nominee_a=nominee_a,
                nominee_b=nominee_b,
                relationships=relationships,
                alliances=alliances,
            )
            voted_to_evict_id, _ = weighted_random_select(
                [(nominee_a.id, prob_a), (nominee_b.id, prob_b)],
                rng=rng,
            )
            tally[voted_to_evict_id] += 1
        if tally[nominee_a.id] == tally[nominee_b.id]:
            hoh_prob_a, hoh_prob_b = calculate_vote_probability(
                voter=second_hoh,
                nominee_a=nominee_a,
                nominee_b=nominee_b,
                relationships=relationships,
                alliances=alliances,
            )
            tie_vote = nominee_a.id if hoh_prob_a >= hoh_prob_b else nominee_b.id
            tally[tie_vote] += 1
        evicted_id = nominee_a.id if tally[nominee_a.id] > tally[nominee_b.id] else nominee_b.id

        second_evicted = next(houseguest for houseguest in season.houseguests if houseguest.id == evicted_id)
        self._mark_evicted(season, second_evicted, week.week_number, connection=connection)

        event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=7,
            event_type=EventType.EVICTION.value,
            description=f"Double Eviction: HG {second_evicted.id} was the second evictee.",
            involved_houseguests_json=json.dumps([second_hoh.id, nominee_1_id, nominee_2_id, second_evicted.id]),
            data_json=json.dumps(
                {
                    "twist_type": self.twist_type,
                    "second_hoh_id": second_hoh.id,
                    "nominee_ids": [nominee_1_id, nominee_2_id],
                    "second_evicted_id": second_evicted.id,
                    "vote_tally": tally,
                }
            ),
        )
        if rules_for_config(season.config).prune_evicted_members:
            remove_evictee_from_alliances(
                second_evicted.id,
                season_id=season.id,
                week_number=week.week_number,
                connection=connection,
                day_number=7,
                week_id=week.id,
            )
        return {
            "event_id": event_id,
            "second_hoh_id": second_hoh.id,
            "second_evicted_id": second_evicted.id,
            "vote_tally": tally,
        }
