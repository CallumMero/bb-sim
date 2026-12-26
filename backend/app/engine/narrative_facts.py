"""Recorded facts that narration conditions may rely on.

Everything here is read from stored events, votes and memberships that existed
when the narrated event happened. A fact that cannot be proved is reported as
None or False, so a template that needs it does not match.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
import sqlite3
from typing import Any

from backend.app.models.event import Event, EventType

_HISTORY_TYPES: tuple[str, ...] = (
    EventType.COMPETITION.value,
    EventType.NOMINATION.value,
    EventType.VETO_CEREMONY.value,
    EventType.EVICTION.value,
    EventType.ARGUMENT.value,
    EventType.BONDING.value,
    EventType.BETRAYAL.value,
    EventType.ALLIANCE_FORMED.value,
)
_FINAL_THREE = "final_three"


@dataclass(frozen=True)
class PastEvent:
    """One stored event, parsed."""

    event_id: int
    week_number: int
    kind: str
    involved: tuple[int, ...]
    data: Mapping[str, Any]


@dataclass(frozen=True)
class Block:
    """Who is in danger at one moment of a week."""

    hoh_id: int | None = None
    nominee_ids: tuple[int, ...] = ()
    replacement_id: int | None = None


@dataclass(frozen=True)
class VoteCount:
    """The ordinary eviction ballots, kept apart from an HoH decision."""

    kind: str  # house_vote | hoh_tiebreak | sole_hoh_vote
    to_evict: int
    to_keep: int

    @property
    def total(self) -> int:
        """Return how many houseguests voted."""
        return self.to_evict + self.to_keep


def optional_id(value: Any) -> int | None:
    """Return a houseguest id, or None when the payload has none."""
    return int(value) if value is not None else None


def nominee_ids_of(data: Mapping[str, Any]) -> tuple[int, ...]:
    """Return the nominees in a nomination payload, old or new format."""
    raw = data.get("nominee_ids") or [data.get("nominee_1_id"), data.get("nominee_2_id")]
    return tuple(int(value) for value in raw if value is not None)


def is_final_three(data: Mapping[str, Any]) -> bool:
    """Return True for an event in the single final-three round."""
    return data.get("round") == _FINAL_THREE


def count_votes(data: Mapping[str, Any]) -> VoteCount:
    """Separate house ballots from the HoH's deciding vote.

    Rules version 2 stores both. Older events only have one combined tally, in
    which the HoH's ballot was added to the houseguest who left.
    """
    evicted_id = data.get("evicted_id")
    stored = data.get("ordinary_tally")
    tally_raw = stored if isinstance(stored, Mapping) else data.get("vote_tally")
    tally = {str(key): int(value) for key, value in tally_raw.items()} if isinstance(tally_raw, Mapping) else {}
    tied = bool(data.get("tie_breaker_used"))
    if tied and not isinstance(stored, Mapping):
        decider = str(data.get("hoh_tiebreak_vote") or evicted_id)
        tally[decider] = max(0, tally.get(decider, 0) - 1)
    to_evict = tally.get(str(evicted_id), 0)
    to_keep = sum(tally.values()) - to_evict
    kind = data.get("vote_kind")
    if kind not in {"house_vote", "hoh_tiebreak", "sole_hoh_vote"}:
        kind = "house_vote" if not tied else ("hoh_tiebreak" if to_evict + to_keep > 0 else "sole_hoh_vote")
    return VoteCount(kind=str(kind), to_evict=to_evict, to_keep=to_keep)


def resolve_week(event: Event, connection: sqlite3.Connection | None) -> tuple[int | None, int]:
    """Return (week id, week number) of an event.

    Older alliance and betrayal events have no week. They belong to the week of
    the nearest earlier event in their season.
    """
    if connection is None:
        return event.week_id, 0
    week_id = event.week_id
    if week_id is None:
        row = connection.execute(
            """
            SELECT week_id FROM events
            WHERE season_id = ? AND week_id IS NOT NULL AND (? IS NULL OR id < ?)
            ORDER BY id DESC LIMIT 1;
            """,
            (event.season_id, event.id, event.id),
        ).fetchone()
        week_id = int(row["week_id"]) if row is not None else None
    if week_id is None:
        return None, 0
    row = connection.execute("SELECT week_number FROM weeks WHERE id = ?;", (week_id,)).fetchone()
    return week_id, int(row["week_number"]) if row is not None and row["week_number"] is not None else 0


class SeasonHistory:
    """The season as it stood just before one event."""

    def __init__(self, event: Event, connection: sqlite3.Connection | None) -> None:
        self.connection = connection
        self.season_id = event.season_id
        self.week_id, self.week_number = resolve_week(event, connection)
        self.events: list[PastEvent] = []
        if connection is None:
            return
        placeholders = ", ".join("?" for _ in _HISTORY_TYPES)
        rows = connection.execute(
            f"""
            SELECT e.id, e.event_type, e.involved_houseguests_json, e.data_json, w.week_number
            FROM events e
            LEFT JOIN weeks w ON w.id = e.week_id
            WHERE e.season_id = ? AND (? IS NULL OR e.id < ?) AND e.event_type IN ({placeholders})
            ORDER BY e.id ASC;
            """,
            (event.season_id, event.id, event.id, *_HISTORY_TYPES),
        ).fetchall()
        week_number = 0
        for row in rows:
            if row["week_number"] is not None:
                week_number = int(row["week_number"])
            self.events.append(
                PastEvent(
                    event_id=int(row["id"]),
                    week_number=week_number,
                    kind=str(row["event_type"]),
                    involved=tuple(int(value) for value in json.loads(row["involved_houseguests_json"] or "[]")),
                    data=json.loads(row["data_json"] or "{}"),
                )
            )

    def of_kind(self, kind: EventType, *, week_number: int | None = None) -> list[PastEvent]:
        """Return earlier events of one kind, oldest first."""
        return [
            past
            for past in self.events
            if past.kind == kind.value and (week_number is None or past.week_number == week_number)
        ]

    def competition_wins(self, houseguest_id: int | None, comp_type: str | None = None) -> int:
        """Return how many earlier competitions a houseguest won."""
        return sum(
            1
            for past in self.of_kind(EventType.COMPETITION)
            if past.data.get("winner_id") == houseguest_id
            and (comp_type is None or str(past.data.get("comp_type", "")).lower() == comp_type)
        )

    def last_hoh_id(self, *, before_week: int | None = None) -> int | None:
        """Return the latest HoH winner, optionally from an earlier week."""
        for past in reversed(self.of_kind(EventType.COMPETITION)):
            if str(past.data.get("comp_type", "")).lower() != "hoh":
                continue
            if before_week is None or past.week_number < before_week:
                return optional_id(past.data.get("winner_id"))
        return None

    def last_eviction(self) -> PastEvent | None:
        """Return the latest earlier eviction."""
        evictions = self.of_kind(EventType.EVICTION)
        return evictions[-1] if evictions else None

    def block(self) -> Block:
        """Return this week's nominees after any veto so far."""
        nominations = self.of_kind(EventType.NOMINATION, week_number=self.week_number)
        if not nominations:
            return Block()
        hoh_id = optional_id(nominations[-1].data.get("hoh_id"))
        nominees = list(nominee_ids_of(nominations[-1].data))
        replacement_id: int | None = None
        for veto in self.of_kind(EventType.VETO_CEREMONY, week_number=self.week_number):
            if not veto.data.get("veto_used"):
                continue
            saved_id = optional_id(veto.data.get("saved_id") or veto.data.get("veto_winner_id"))
            replacement_id = optional_id(veto.data.get("replacement_id"))
            nominees = [nominee for nominee in nominees if nominee != saved_id]
            if replacement_id is not None:
                nominees.append(replacement_id)
        return Block(hoh_id=hoh_id, nominee_ids=tuple(nominees), replacement_id=replacement_id)

    def times_on_block(self, houseguest_id: int | None) -> int:
        """Return earlier trips to the block, as a nominee or a replacement."""
        if houseguest_id is None:
            return 0
        named = sum(1 for past in self.of_kind(EventType.NOMINATION) if houseguest_id in nominee_ids_of(past.data))
        replaced = sum(
            1
            for past in self.of_kind(EventType.VETO_CEREMONY)
            if past.data.get("veto_used") and past.data.get("replacement_id") == houseguest_id
        )
        return named + replaced

    def nominated_by_week(self, *, target_id: int | None, hoh_id: int | None) -> int | None:
        """Return the last week in which `hoh_id` chose `target_id` for the block."""
        if target_id is None or hoh_id is None:
            return None
        for past in reversed(self.of_kind(EventType.NOMINATION)):
            if (
                past.data.get("hoh_id") == hoh_id
                and not past.data.get("automatic")
                and target_id in nominee_ids_of(past.data)
            ):
                return past.week_number
        return None

    def saved_by_week(self, *, saved_id: int | None, saver_id: int | None) -> int | None:
        """Return the last week in which `saver_id` used the veto on `saved_id`."""
        if saved_id is None or saver_id is None:
            return None
        for past in reversed(self.of_kind(EventType.VETO_CEREMONY)):
            if (
                past.data.get("veto_used")
                and past.data.get("saved_id") == saved_id
                and past.data.get("veto_winner_id") == saver_id
            ):
                return past.week_number
        return None

    def pair_count(self, kind: EventType, first_id: int | None, second_id: int | None) -> int:
        """Return how often two people already argued or bonded."""
        pair = {first_id, second_id}
        return sum(1 for past in self.of_kind(kind) if set(past.involved) == pair)

    def shared_alliance_name(self, first_id: int | None, second_id: int | None) -> str | None:
        """Return an active alliance both people belong to right now."""
        if self.connection is None or first_id is None or second_id is None:
            return None
        row = self.connection.execute(
            """
            SELECT a.name
            FROM alliances a
            INNER JOIN alliance_members m1 ON m1.alliance_id = a.id AND m1.houseguest_id = ? AND m1.left_week IS NULL
            INNER JOIN alliance_members m2 ON m2.alliance_id = a.id AND m2.houseguest_id = ? AND m2.left_week IS NULL
            WHERE a.season_id = ? AND a.status = 'active'
            ORDER BY a.id ASC LIMIT 1;
            """,
            (first_id, second_id, self.season_id),
        ).fetchone()
        return str(row["name"]) if row is not None else None

    def group_met_before(self, member_ids: Sequence[int], *, alliance_id: int | None) -> bool:
        """Return True when exactly these people already formed an alliance."""
        return any(
            set(past.involved) == set(member_ids) and past.data.get("alliance_id") != alliance_id
            for past in self.of_kind(EventType.ALLIANCE_FORMED)
        )

    def group_has_other_alliance(self, member_ids: Sequence[int], *, alliance_id: int | None) -> bool:
        """Return True when these people are all in one other active alliance already."""
        if self.connection is None or not member_ids:
            return False
        placeholders = ", ".join("?" for _ in member_ids)
        row = self.connection.execute(
            f"""
            SELECT a.id
            FROM alliances a
            INNER JOIN alliance_members m ON m.alliance_id = a.id
            WHERE a.season_id = ? AND a.status = 'active' AND a.id != ?
              AND m.left_week IS NULL AND m.houseguest_id IN ({placeholders})
            GROUP BY a.id HAVING COUNT(*) = ? LIMIT 1;
            """,
            (self.season_id, alliance_id or 0, *member_ids, len(set(member_ids))),
        ).fetchone()
        return row is not None

    def ballots(self) -> list[tuple[int, int]]:
        """Return this week's (voter, voted to evict) pairs."""
        if self.connection is None or self.week_id is None:
            return []
        rows = self.connection.execute(
            "SELECT voter_id, voted_to_evict_id FROM votes WHERE week_id = ? ORDER BY id ASC;", (self.week_id,)
        ).fetchall()
        return [(int(row["voter_id"]), int(row["voted_to_evict_id"])) for row in rows]

    def allies_who_voted_out(self, evicted_id: int | None) -> list[tuple[int, str]]:
        """Return (voter, alliance name) for allies who voted against the evictee.

        The evictee may already have been taken out of their alliances for being
        evicted, which still counts. Walking out earlier this week does not.
        """
        if self.connection is None or evicted_id is None:
            return []
        walked_out: set[int] = set()
        for past in self.of_kind(EventType.BETRAYAL, week_number=self.week_number):
            departed = past.data.get("departed_member_ids")
            if departed is None and past.data.get("outcome") in {"departure", "subgroup_split"}:
                departed = [past.data.get("betrayer_id")]
            if evicted_id in (departed or []):
                walked_out.add(int(past.data.get("alliance_id") or 0))
        found: list[tuple[int, str]] = []
        for voter_id, target_id in self.ballots():
            if target_id != evicted_id:
                continue
            rows = self.connection.execute(
                """
                SELECT a.id, a.name
                FROM alliances a
                INNER JOIN alliance_members ally ON ally.alliance_id = a.id AND ally.houseguest_id = ?
                INNER JOIN alliance_members gone ON gone.alliance_id = a.id AND gone.houseguest_id = ?
                WHERE a.season_id = ? AND a.status = 'active' AND ally.left_week IS NULL
                  AND (gone.left_week IS NULL OR gone.left_week = ?)
                ORDER BY a.id ASC;
                """,
                (voter_id, evicted_id, self.season_id, self.week_number),
            ).fetchall()
            for row in rows:
                if int(row["id"]) not in walked_out:
                    found.append((voter_id, str(row["name"])))
                    break
        return found


__all__ = [
    "Block",
    "PastEvent",
    "SeasonHistory",
    "VoteCount",
    "count_votes",
    "is_final_three",
    "nominee_ids_of",
    "optional_id",
    "resolve_week",
]
