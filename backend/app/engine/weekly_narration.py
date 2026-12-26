"""Weekly narration: chooses which events get a line, and when.

Narration explains what already happened. Nothing here may change gameplay state
or draw from the gameplay RNG. `weekly_loop` only calls `WeekNarrator`; what is
narrated, and by whom, is decided in this module.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
from random import Random
import sqlite3
from typing import Any

from backend.app.engine.event_engine import (
    NoFreshTemplateError,
    generate_diary_confessional,
    generate_event_narrative,
)
from backend.app.engine.narrative import generate_confessional, generate_narrative
from backend.app.engine.narrative_facts import SeasonHistory, nominee_ids_of, optional_id
from backend.app.engine.rules import SeasonRules
from backend.app.models.competition import CompetitionType
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest


# At most this many small talk lines are narrated per week, and at most one a day
# so that they are spread out. They need a line that fits: silence beats filler.
_GENERIC_SOCIAL_NARRATE_CAP_PER_WEEK: int = 2
_GENERIC_SOCIAL_NARRATE_CAP_PER_DAY: int = 1
# Arguments and bonding are the big social moments. One of each per day keeps the
# strongest without printing three similar lines in a row.
_BIG_SOCIAL_NARRATE_CAP_PER_DAY: int = 1


def _generic_social_significance(event: Event) -> float:
    """Rank small talk by how decisive the odds were (higher = more significant)."""
    data = event.data or {}
    positive = float(data.get("positive_probability", 0.0) or 0.0)
    negative = float(data.get("negative_probability", 0.0) or 0.0)
    return abs(positive - negative)


def _big_social_significance(event: Event) -> float:
    """Rank an argument or a bonding moment by how much it moved the pair."""
    data = event.data or {}
    return abs(float(data.get("affinity_delta", 0.0) or 0.0)) + abs(float(data.get("trust_delta", 0.0) or 0.0))


def _emit_social_narrative(
    social_events: Sequence[Event],
    *,
    season_id: int,
    week_number: int,
    houseguest_lookup: Mapping[int, Houseguest],
    connection: sqlite3.Connection,
    generic_budget: list[int] | None = None,
) -> None:
    """Narrate one day's social events, in the order they happened.

    `generic_budget` is a one-element list with the small talk lines left this
    week; the caller passes the same list for every day.
    """
    chosen: list[Event] = []
    for event_type in (EventType.ARGUMENT, EventType.BONDING):
        # A pair that fought and then made up on one day is told as the fight.
        told = {frozenset(event.involved_houseguests) for event in chosen}
        big = [
            event
            for event in social_events
            if event.event_type == event_type and frozenset(event.involved_houseguests) not in told
        ]
        big.sort(key=_big_social_significance, reverse=True)
        chosen.extend(big[:_BIG_SOCIAL_NARRATE_CAP_PER_DAY])
    # The chat that led to a narrated fight or bond is already told.
    told_pairs = {frozenset(event.involved_houseguests) for event in chosen}
    remaining = generic_budget[0] if generic_budget is not None else _GENERIC_SOCIAL_NARRATE_CAP_PER_WEEK
    generic = [
        event
        for event in social_events
        if event.event_type == EventType.DIARY_ROOM and frozenset(event.involved_houseguests) not in told_pairs
    ]
    generic.sort(key=_generic_social_significance, reverse=True)
    chosen.extend(generic[: max(0, min(remaining, _GENERIC_SOCIAL_NARRATE_CAP_PER_DAY))])

    for event in sorted(chosen, key=lambda candidate: candidate.id or 0):
        is_generic = event.event_type == EventType.DIARY_ROOM
        try:
            generate_event_narrative(
                event,
                houseguest_lookup=houseguest_lookup,
                connection=connection,
                rng=_narrative_rng(season_id=season_id, week_number=week_number, event_id=event.id, channel=5),
                allow_fallback=not is_generic,
            )
        except (NoFreshTemplateError, ValueError):
            continue
        if is_generic and generic_budget is not None:
            generic_budget[0] -= 1


# Event types narrated by the dramatic sweep.
# "alliance_exposed" is intentionally excluded: it is internal churn and floods
# the recap feed (~96 events in an 8-houseguest season).  Betrayal and twist are
# always narrated.  Alliance_formed / alliance_dissolved are narrated selectively
# (see _emit_dramatic_narrative for the member-count + per-week cap logic).
_NARRATE_EVENT_TYPES: frozenset[str] = frozenset(
    {
        EventType.BETRAYAL.value,
        EventType.ALLIANCE_FORMED.value,
        EventType.ALLIANCE_DISSOLVED.value,
        EventType.TWIST.value,
    }
)

# Alliance events with fewer than this many members are skipped (not dramatic
# enough to surface in the per-week recap).
_ALLIANCE_NARRATE_MIN_MEMBERS: int = 3

# At most this many alliance-type narrative lines are emitted per week.
# Betrayal and twist do NOT count against this cap.
_ALLIANCE_NARRATE_CAP_PER_WEEK: int = 2

# Alliance event types — used to gate the per-week cap logic.
_ALLIANCE_EVENT_TYPES: frozenset[str] = frozenset(
    {
        EventType.ALLIANCE_FORMED.value,
        EventType.ALLIANCE_DISSOLVED.value,
    }
)


def _is_duplicate_group(row: sqlite3.Row, connection: sqlite3.Connection) -> bool:
    """Return True when the same people are already together in another alliance.

    The simulation can give one group several alliances. Forming or losing a
    spare one changes nothing between them, so it is not news.
    """
    try:
        data = json.loads(row["data_json"] or "{}")
        members = [int(member) for member in data.get("member_ids") or json.loads(row["involved_houseguests_json"])]
    except (TypeError, ValueError):
        return False
    event = Event(
        id=int(row["id"]),
        season_id=int(row["season_id"]),
        week_id=row["week_id"],
        day_number=int(row["day_number"]),
        event_type=EventType(str(row["event_type"])),
        description=str(row["description"]),
    )
    return SeasonHistory(event, connection).group_has_other_alliance(members, alliance_id=data.get("alliance_id"))


def _emit_dramatic_narrative(
    *,
    season_id: int,
    week_id: int,
    week_number: int,
    houseguest_lookup: Mapping[int, Houseguest],
    connection: sqlite3.Connection,
    after_event_id: int = 0,
    alliance_budget: list[int] | None = None,
) -> None:
    """Narrate betrayal/alliance/twist events created since `after_event_id`.

    These events are inserted as side-effects deep inside alliances.py and
    the twist modules, not returned to the weekly loop's event list.  Rows of
    this week are swept, plus rows with week_id=NULL for this season, which
    older rules versions write for alliance and betrayal events.

    The caller advances `after_event_id`, so an event skipped by the cap stays
    skipped and is never announced weeks later as if it were new.

    Selectivity rules (senior's decision):
    - BETRAYAL: always narrate (rare, high drama).
    - TWIST: always narrate.
    - alliance_exposed: never narrate — excluded from _NARRATE_EVENT_TYPES.
    - ALLIANCE_FORMED / ALLIANCE_DISSOLVED: narrate only if member count >= 3,
      and cap total alliance narrations at _ALLIANCE_NARRATE_CAP_PER_WEEK per
      week (`alliance_budget` carries what is left).  Within one call the
      events with the most members are preferred.

    It mirrors the _emit_social_narrative isolation pattern: no gameplay RNG
    is touched, no callback payloads are changed, state_changes in those
    templates are [] by contract.
    """
    try:
        type_placeholders = ", ".join("?" for _ in _NARRATE_EVENT_TYPES)
        rows = connection.execute(
            """
            SELECT e.id, e.season_id, e.week_id, e.day_number, e.event_type,
                   e.description, e.involved_houseguests_json, e.data_json
            FROM events e
            WHERE (e.week_id = ? OR (e.week_id IS NULL AND e.season_id = ?))
              AND e.id > ?
              AND e.event_type IN ({placeholders})
              AND NOT EXISTS (
                  SELECT 1 FROM narrative_log nl WHERE nl.event_id = e.id
              )
            ORDER BY e.id ASC;
            """.format(placeholders=type_placeholders),
            (week_id, season_id, after_event_id, *sorted(_NARRATE_EVENT_TYPES)),
        ).fetchall()
    except Exception:  # noqa: BLE001
        return

    # --- selectivity: separate alliance rows from always-narrate rows ----------
    # Alliance rows are sorted by member count descending so the largest /
    # most significant alliances are narrated first when the cap is reached.
    always_rows = []
    alliance_rows = []
    for row in rows:
        if str(row["event_type"]) in _ALLIANCE_EVENT_TYPES:
            alliance_rows.append(row)
        else:
            always_rows.append(row)

    def _member_count(row: Any) -> int:
        """Return member count from data_json or involved_houseguests_json."""
        try:
            data = json.loads(row["data_json"] or "{}")
            member_ids = data.get("member_ids")
            if member_ids:
                return len(member_ids)
        except Exception:  # noqa: BLE001
            pass
        try:
            involved = json.loads(row["involved_houseguests_json"] or "[]")
            return len(involved)
        except Exception:  # noqa: BLE001
            return 0

    # Filter to "major" alliances (>= min members), then take the top-N by size.
    major_alliance_rows = [
        r
        for r in alliance_rows
        if _member_count(r) >= _ALLIANCE_NARRATE_MIN_MEMBERS and not _is_duplicate_group(r, connection)
    ]
    major_alliance_rows.sort(key=_member_count, reverse=True)
    budget = alliance_budget if alliance_budget is not None else [_ALLIANCE_NARRATE_CAP_PER_WEEK]
    capped_alliance_rows = major_alliance_rows[: max(0, budget[0])]
    budget[0] -= len(capped_alliance_rows)

    rows_to_narrate = sorted(always_rows + capped_alliance_rows, key=lambda row: int(row["id"]))

    for row in rows_to_narrate:
        try:
            involved_raw = row["involved_houseguests_json"] or "[]"
            data_raw = row["data_json"] or "{}"
            involved_ids = json.loads(involved_raw) if isinstance(involved_raw, str) else []
            data_dict = json.loads(data_raw) if isinstance(data_raw, str) else {}
            event_type_str = str(row["event_type"])
            mapped_event_type = EventType(event_type_str)

            event_obj = Event(
                id=int(row["id"]),
                season_id=int(row["season_id"]),
                week_id=int(row["week_id"]) if row["week_id"] is not None else None,
                day_number=int(row["day_number"]),
                event_type=mapped_event_type,
                description=str(row["description"]),
                involved_houseguests=[int(i) for i in involved_ids],
                data=data_dict,
            )
            generate_narrative(
                event=event_obj,
                houseguest_lookup=houseguest_lookup,
                connection=connection,
                rng=_narrative_rng(
                    season_id=season_id,
                    week_number=week_number,
                    event_id=event_obj.id,
                    channel=9,
                ),
            )
        except Exception:  # noqa: BLE001
            # Individual narrative failures must never abort the weekly loop.
            continue


def _narrative_rng(*, season_id: int, week_number: int, event_id: int | None, channel: int) -> Random:
    """Return deterministic narrative RNG isolated from gameplay RNG."""
    event_component = event_id if event_id is not None else 0
    seed = (
        (season_id * 1_000_003)
        + (week_number * 10_007)
        + (event_component * 97)
        + (channel * 13)
    )
    return Random(seed)


def _finale_narrative_rng(season_id: int, event_id: int | None) -> Random:
    """Return deterministic narrative RNG for the finale, isolated from gameplay RNG."""
    event_component = event_id if event_id is not None else 0
    seed = (season_id * 1_000_003) + (event_component * 97) + 77
    return Random(seed)


@dataclass(frozen=True)
class Confessional:
    """One diary-room line that was just written."""

    houseguest_id: int
    text: str


class WeekNarrator:
    """Narrates one week. Call it in event order."""

    def __init__(
        self,
        *,
        season_id: int,
        week_id: int,
        week_number: int,
        rules: SeasonRules,
        houseguests: Sequence[Houseguest],
        connection: sqlite3.Connection,
    ) -> None:
        self.season_id = season_id
        self.week_id = week_id
        self.week_number = week_number
        self.rules = rules
        self.connection = connection
        # Every houseguest, active or not, so names always resolve. The models
        # are shared with the simulation and must be treated as read-only.
        self.houseguest_lookup: dict[int, Houseguest] = {hg.id: hg for hg in houseguests}
        self._generic_social_budget = [_GENERIC_SOCIAL_NARRATE_CAP_PER_WEEK]
        self._alliance_budget = [_ALLIANCE_NARRATE_CAP_PER_WEEK]
        # Everything up to here was seen, and told or skipped, in earlier weeks.
        self._seen_event_id = self._latest_event_id()

    def _latest_event_id(self) -> int:
        row = self.connection.execute(
            "SELECT COALESCE(MAX(id), 0) AS latest FROM events WHERE season_id = ?;", (self.season_id,)
        ).fetchone()
        return int(row["latest"])

    def _rng(self, event: Event, channel: int) -> Random:
        return _narrative_rng(
            season_id=self.season_id,
            week_number=self.week_number,
            event_id=event.id,
            channel=channel,
        )

    def main_event(self, event: Event) -> list[Confessional]:
        """Narrate a competition or ceremony; return any confessionals written."""
        generate_narrative(
            event=event,
            houseguest_lookup=self.houseguest_lookup,
            connection=self.connection,
            rng=self._rng(event, channel=1),
        )
        confessionals: list[Confessional] = []
        for index, houseguest_id in enumerate(self._confessional_speakers(event)):
            speaker = self.houseguest_lookup.get(houseguest_id)
            if speaker is None:
                continue
            text = self._confessional(speaker, event, channel=2 + index * 100, required=self._must_speak(event))
            if text is not None:
                confessionals.append(Confessional(houseguest_id=houseguest_id, text=text))
        return confessionals

    def _confessional(self, speaker: Houseguest, event: Event, *, channel: int, required: bool) -> str | None:
        """Write one confessional, or None when only filler is left for an optional one."""
        rng = self._rng(event, channel=channel)
        if required:
            return generate_confessional(
                houseguest=speaker,
                event=event,
                houseguest_lookup=self.houseguest_lookup,
                connection=self.connection,
                rng=rng,
            )
        try:
            return generate_diary_confessional(
                speaker,
                event,
                houseguest_lookup=self.houseguest_lookup,
                connection=self.connection,
                rng=rng,
                allow_fallback=False,
                rules=self.rules,
            ).text
        except (NoFreshTemplateError, ValueError):
            return None

    @staticmethod
    def _must_speak(event: Event) -> bool:
        """A new HoH always gets the chair."""
        return event.event_type == EventType.COMPETITION and event.data.get("comp_type") == CompetitionType.HOH.value

    def _confessional_speakers(self, event: Event) -> list[int]:
        """Return who reacts to an event: the winner, the target or the survivor."""
        if event.event_type == EventType.COMPETITION:
            winner_id = optional_id(event.data.get("winner_id"))
            return [winner_id] if winner_id is not None else []
        if event.event_type == EventType.NOMINATION:
            nominees = nominee_ids_of(event.data)
            # The other nominee may speak after the vote.
            return [self._rng(event, channel=3).choice(nominees)] if nominees else []
        if event.event_type == EventType.VETO_CEREMONY:
            replacement_id = optional_id(event.data.get("replacement_id"))
            return [replacement_id] if event.data.get("veto_used") and replacement_id is not None else []
        if event.event_type == EventType.EVICTION:
            nominees = SeasonHistory(event, self.connection).block().nominee_ids
            evicted_id = event.data.get("evicted_id")
            return [nominee for nominee in nominees if nominee != evicted_id][:1] if evicted_id in nominees else []
        return []

    def social(self, events: Sequence[Event]) -> None:
        """Narrate one day's social events within the weekly filler budget."""
        _emit_social_narrative(
            events,
            season_id=self.season_id,
            week_number=self.week_number,
            houseguest_lookup=self.houseguest_lookup,
            connection=self.connection,
            generic_budget=self._generic_social_budget,
        )

    def dramatic(self, *, week_end: bool = False) -> None:
        """Narrate alliance, betrayal and twist events since the last call.

        Called after each social day, after the eviction and at week end.
        """
        del week_end  # Every call now narrates what is new.
        _emit_dramatic_narrative(
            season_id=self.season_id,
            week_id=self.week_id,
            week_number=self.week_number,
            houseguest_lookup=self.houseguest_lookup,
            connection=self.connection,
            after_event_id=self._seen_event_id,
            alliance_budget=self._alliance_budget,
        )
        self._seen_event_id = self._latest_event_id()


def narrate_finale(
    event: Event,
    *,
    houseguests: Sequence[Houseguest],
    rules: SeasonRules,
    connection: sqlite3.Connection,
) -> None:
    """Narrate the season result."""
    # With no jury there is no vote to describe, so say nothing.
    if int(event.data.get("jury_size", 0)) <= 0:
        return
    try:
        generate_event_narrative(
            event,
            houseguest_lookup={hg.id: hg for hg in houseguests},
            connection=connection,
            rng=_finale_narrative_rng(event.season_id, event.id),
            persist=True,
            rules=rules,
        )
    except ValueError:
        # Templates may be missing in some test setups; the result still stands.
        pass


__all__ = ["Confessional", "WeekNarrator", "narrate_finale"]
