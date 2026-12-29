"""How much personal dislike affects a nomination, without changing the relationship."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import sqlite3

from backend.app.models.attributes import AttributeName
from backend.app.models.houseguest import Houseguest

# At full composure a fifth of the ordinary emotional response remains.
RESIDUAL_RESPONSE = 0.20
DISLIKE_BONUS_AT_AVERAGE = 2.5
BETRAYAL_PRESSURE = 0.50
REPEATED_NOMINATION_PRESSURE = 0.35


@dataclass(frozen=True)
class NominationEmotions:
    """Decision-local state. Pressure is keyed by the person who caused it."""

    composure: float
    pressure: dict[int, float] = field(default_factory=dict)

    def grudge_multiplier(self, target_id: int, affinity: float) -> float:
        dislike = max(0.0, min(1.0, -affinity / 100.0))
        pressure = min(BETRAYAL_PRESSURE, max(0.0, self.pressure.get(target_id, 0.0)))
        control = min(100.0, max(1.0, self.composure)) * (1.0 - pressure)
        response = 1.0 + (1.0 - RESIDUAL_RESPONSE) * (50.0 - control) / 50.0
        return 1.0 + DISLIKE_BONUS_AT_AVERAGE * dislike * response


def nomination_emotions(
    connection: sqlite3.Connection, hoh: Houseguest, week_number: int
) -> NominationEmotions:
    """Read the current decision boundary, including this week's social events.

    Same-week pressure halves in each of the next two weeks, then expires.
    Use the strongest trigger per person. Duplicate records never stack.
    """
    # Social modifiers are applied and ticked in SQLite during the week. The
    # in-memory guest may still have the previous week's value.
    row = connection.execute(
        "SELECT current_value FROM attributes WHERE houseguest_id = ? AND stat_name = 'composure'",
        (hoh.id,),
    ).fetchone()
    composure = float(row[0]) if row else hoh.attributes.get(AttributeName.COMPOSURE).effective_value
    pressure: dict[int, float] = {}
    nominated_by: dict[int, set[int]] = {}

    def record(target: int, strength: float, week: int) -> None:
        age = week_number - week
        if target != hoh.id and 0 <= age <= 2:
            pressure[target] = max(pressure.get(target, 0.0), strength / 2**age)

    events = connection.execute(
        """
        SELECT w.week_number, w.hoh_id, e.event_type, e.data_json
        FROM events e JOIN weeks w ON w.id = e.week_id AND w.season_id = e.season_id
        WHERE e.season_id = ? AND w.week_number <= ?
          AND e.event_type IN ('betrayal', 'nomination', 'veto_ceremony', 'eviction')
        """,
        (hoh.season_id, week_number),
    )
    for week, week_hoh, kind, payload in events:
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict) or data.get("automatic"):
            continue
        if kind == "betrayal":
            betrayer = data.get("betrayer_id")
            if data.get("betrayed_id") == hoh.id and isinstance(betrayer, int):
                record(betrayer, BETRAYAL_PRESSURE, week)
            continue

        # Only the second eviction of a double carries a nomination decision.
        actor = data.get("second_hoh_id") if kind == "eviction" else data.get("hoh_id") or week_hoh
        if not isinstance(actor, int):
            continue
        if kind == "veto_ceremony":
            nominated = data.get("replacement_id") == hoh.id
        else:
            nominees = data.get("nominee_ids") or [data.get("nominee_1_id"), data.get("nominee_2_id")]
            nominated = isinstance(nominees, list) and hoh.id in nominees
        if nominated:
            nominated_by.setdefault(actor, set()).add(week)

    for actor_id, weeks in nominated_by.items():
        if len(weeks) >= 2:
            record(actor_id, REPEATED_NOMINATION_PRESSURE, max(weeks))
    return NominationEmotions(composure, pressure)
