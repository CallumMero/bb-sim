"""Shared builders for narration tests: a tiny stored season, one event at a time."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from typing import Any

from backend.app.database import get_connection
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.db.migrations import init_database
from backend.db.queries import insert_event, insert_season

CAST_NAMES = (
    "Ana Reyes", "Ben Cole", "Cam Drew", "Dee Park", "Eli Stone", "Fay Moss",
    "Gus Hart", "Hal Finch", "Ivy Lane", "Jo Marsh", "Kit Vale", "Lou Penn",
)  # fmt: skip
ARCHETYPE_ORDER = (
    "COMP_BEAST", "STRATEGIST", "MANIPULATOR", "SOCIAL_BUTTERFLY", "FLOATER",
    "WILDCARD", "SHOWMANCE", "UNDERDOG", "VILLAIN",
)  # fmt: skip


class StoredSeason:
    """A season in a real database that tests can write facts into."""

    def __init__(self, tmp_path: Path, *, cast_size: int = 12, config: dict[str, Any] | None = None) -> None:
        self.db_path = tmp_path / "story.db"
        init_database(str(self.db_path))
        self.connection: sqlite3.Connection = get_connection(self.db_path)
        self.season_id = insert_season(
            self.connection, "Story", "active", cast_size, json.dumps(config or {"rules_version": 2}), 1
        )
        self.weeks: dict[int, int] = {}
        self.cast: dict[int, Houseguest] = {}
        for index, name in enumerate(CAST_NAMES[:cast_size], start=1):
            archetype = ARCHETYPE_ORDER[(index - 1) % len(ARCHETYPE_ORDER)]
            self.connection.execute(
                """
                INSERT INTO houseguests (id, season_id, name, age, hometown, occupation, archetype, status)
                VALUES (?, ?, ?, 30, 'Kelowna, BC', 'Baker', ?, 'active');
                """,
                (index, self.season_id, name, archetype),
            )
            self.cast[index] = Houseguest(
                id=index,
                season_id=self.season_id,
                name=name,
                age=30,
                hometown="Kelowna, BC",
                occupation="Baker",
                archetype=archetype,
                attributes=AttributeSet(
                    attributes={
                        stat: Attribute(houseguest_id=index, stat_name=stat, base_value=50, current_value=50.0)
                        for stat in AttributeName
                    }
                ),
            )

    def week(self, number: int) -> int:
        """Return the id of a week row, creating it on first use."""
        if number not in self.weeks:
            self.weeks[number] = int(
                self.connection.execute(
                    "INSERT INTO weeks (season_id, week_number, status) VALUES (?, ?, 'active');",
                    (self.season_id, number),
                ).lastrowid
            )
        return self.weeks[number]

    def add(
        self,
        kind: EventType,
        week: int | None,
        data: dict[str, Any],
        involved: tuple[int, ...] = (),
        *,
        day: int = 1,
        description: str = "stored event",
    ) -> Event:
        """Store one event and return its model."""
        week_id = self.week(week) if week is not None else None
        event_id = insert_event(
            self.connection,
            season_id=self.season_id,
            week_id=week_id,
            day_number=day,
            event_type=kind.value,
            description=description,
            involved_houseguests_json=json.dumps(list(involved)),
            data_json=json.dumps(data),
        )
        return Event(
            id=event_id,
            season_id=self.season_id,
            week_id=week_id,
            day_number=day,
            event_type=kind,
            description=description,
            involved_houseguests=list(involved),
            data=json.loads(json.dumps(data)),
        )

    def competition(
        self,
        week: int,
        winner: int,
        *,
        kind: str = "hoh",
        odds: dict[int, float] | None = None,
        category: str = "mental",
        **extra: Any,
    ) -> Event:
        """Store a competition whose entries are the given odds."""
        shares = odds or {winner: 0.3, **{hg: 0.7 / 3 for hg in self.cast if hg != winner and hg < 5}}
        rivals = sorted(((share, hg) for hg, share in shares.items() if hg != winner), reverse=True)
        return self.add(
            EventType.COMPETITION,
            week,
            {
                "comp_type": kind,
                "category": category,
                "winner_id": winner,
                "winner_probability": shares[winner],
                "runner_up_id": rivals[0][1] if rivals else None,
                "runner_up_probability": rivals[0][0] if rivals else None,
                "entries": [{"houseguest_id": hg, "probability": share} for hg, share in shares.items()],
                **extra,
            },
            tuple(shares),
        )

    def nomination(self, week: int, hoh: int, nominees: tuple[int, int], **extra: Any) -> Event:
        """Store a nomination ceremony."""
        return self.add(
            EventType.NOMINATION, week, {"hoh_id": hoh, "nominee_ids": list(nominees), **extra}, (hoh, *nominees)
        )

    def veto(
        self, week: int, winner: int, *, saved: int | None = None, replacement: int | None = None, **extra: Any
    ) -> Event:
        """Store a veto ceremony the way the weekly loop does (a self-save has no saved_id)."""
        used = saved is not None
        return self.add(
            EventType.VETO_CEREMONY,
            week,
            {
                "veto_winner_id": winner,
                "veto_used": used,
                "saved_id": saved if saved != winner else None,
                "replacement_id": replacement,
                "veto_available": True,
                "self_save": used and saved == winner,
                **extra,
            },
            (winner,),
        )

    def eviction(
        self, week: int, evicted: int, survivor: int, *, votes: tuple[int, int] = (5, 2), jury: bool = False, **extra: Any
    ) -> Event:
        """Store an eviction and mark the evictee as gone."""
        status = HouseguestStatus.JURY if jury else HouseguestStatus.EVICTED
        self.connection.execute("UPDATE houseguests SET status = ? WHERE id = ?;", (status.value, evicted))
        self.cast[evicted].status = status
        tally = {str(evicted): votes[0], str(survivor): votes[1]}
        return self.add(
            EventType.EVICTION,
            week,
            {"evicted_id": evicted, "ordinary_tally": tally, "vote_tally": tally, "vote_kind": "house_vote", **extra},
            (evicted, survivor),
        )

    def alliance(self, name: str, members: tuple[int, ...], *, week: int = 1) -> int:
        """Store an active alliance."""
        alliance_id = int(
            self.connection.execute(
                "INSERT INTO alliances (season_id, name, formation_week, strength, secrecy, status) VALUES (?, ?, ?, 50, 50, 'active');",
                (self.season_id, name, week),
            ).lastrowid
        )
        for member in members:
            self.connection.execute(
                "INSERT INTO alliance_members (alliance_id, houseguest_id, joined_week, role) VALUES (?, ?, ?, 'member');",
                (alliance_id, member, week),
            )
        return alliance_id

    def ballot(self, week: int, voter: int, target: int) -> None:
        """Store one eviction vote."""
        self.connection.execute(
            """
            INSERT INTO votes (week_id, voter_id, voted_to_evict_id, probability_evict_a, probability_evict_b, roll_value)
            VALUES (?, ?, ?, 0.5, 0.5, 0.5);
            """,
            (self.week(week), voter, target),
        )

    def set_active(self, count: int) -> None:
        """Leave only the first `count` houseguests in the house."""
        for houseguest in self.cast.values():
            status = HouseguestStatus.ACTIVE if houseguest.id <= count else HouseguestStatus.EVICTED
            houseguest.status = status
            self.connection.execute(
                "UPDATE houseguests SET status = ? WHERE id = ?;", (status.value, houseguest.id)
            )

    def lines(self, *, narrative_type: str | None = None) -> list[sqlite3.Row]:
        """Return stored narration, oldest first."""
        return self.connection.execute(
            "SELECT * FROM narrative_log WHERE ? IS NULL OR narrative_type = ? ORDER BY id;",
            (narrative_type, narrative_type),
        ).fetchall()
