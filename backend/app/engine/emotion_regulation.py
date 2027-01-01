"""Decision weights shared by social interactions, nominations and jury votes."""

import sqlite3

from backend.app.models.attributes import AttributeName
from backend.app.models.houseguest import Houseguest


def current_composure(guest: Houseguest, connection: sqlite3.Connection | None) -> float:
    """The week-start guest can lag behind modifier changes within a day."""
    if connection is not None:
        row = connection.execute(
            "SELECT current_value FROM attributes WHERE houseguest_id = ? AND stat_name = 'composure'",
            (guest.id,),
        ).fetchone()
        if row is not None:
            return float(row[0])
    return guest.attributes.get(AttributeName.COMPOSURE).effective_value


def emotional_response(control: float) -> float:
    """Average control gives unit weight. Full control retains one fifth."""
    return 1.0 + 0.8 * (50.0 - min(100.0, max(0.0, control))) / 50.0
