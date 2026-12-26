"""Readable story beats built from stored events.

A beat describes one event using only that event, its votes and its narration, so
clipping the story at an event id never reveals anything that came later.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import json
import re
import sqlite3
from typing import Any

from backend.app.engine.narrative_facts import count_votes, is_final_three, nominee_ids_of, optional_id
from backend.app.models.event import EventType

_ALWAYS_BEATS: frozenset[str] = frozenset(
    {
        EventType.COMPETITION.value,
        EventType.NOMINATION.value,
        EventType.VETO_CEREMONY.value,
        EventType.EVICTION.value,
        EventType.TWIST.value,
        EventType.JURY_VOTE.value,
        EventType.FINALE.value,
    }
)
_NEVER_BEATS: frozenset[str] = frozenset({"relationship_change", "alliance_exposed"})
# Older saves wrote these without a week; they belong to the week in progress.
_ALLIANCE_KINDS: frozenset[str] = frozenset(
    {EventType.ALLIANCE_FORMED.value, EventType.ALLIANCE_DISSOLVED.value, EventType.BETRAYAL.value}
)
_SOCIAL_KINDS: frozenset[str] = frozenset(
    {EventType.ARGUMENT.value, EventType.BONDING.value, EventType.DIARY_ROOM.value}
)
_CATEGORY_LABELS: dict[str, str] = {
    "pure_strength": "Strength",
    "endurance_mental": "Endurance and mental",
    "physical_mental": "Physical and mental",
    "full_blend": "Mixed skills",
    "crapshoot": "Luck",
}
_TWIST_TITLES: dict[str, str] = {
    "battle_back": "Battle Back",
    "double_eviction": "Double Eviction",
    "hacker": "Hacker Power",
    "pandoras_box": "Pandora's Box",
    "secret_power": "Secret Power",
}
_CONFESSIONAL = re.compile(r'^.+? \(DR\): "(?P<text>.*)"$', re.DOTALL)


def is_story_beat(event_type: str, has_narration: bool) -> bool:
    """Return True when an event is a step the viewer sees."""
    if event_type in _NEVER_BEATS:
        return False
    return event_type in _ALWAYS_BEATS or has_narration


def _sentence(text: str) -> str:
    """Capitalise the first letter and leave names alone."""
    return text[:1].upper() + text[1:]


def _percent(value: Any) -> str:
    """Return a probability as a readable percentage."""
    return f"{float(value or 0.0) * 100:.0f}%"


class _Beat:
    """Collects the readable parts of one event."""

    def __init__(self, names: Mapping[int, str], data: Mapping[str, Any], involved: Sequence[int]) -> None:
        self.names = names
        self.data = data
        self.involved = involved
        self.title = ""
        self.summary = ""
        self.participants: list[dict[str, Any]] = []
        self.details: list[dict[str, str]] = []

    def name(self, houseguest_id: int | None) -> str:
        """Return a name, or plain words when the event does not say who."""
        return self.names.get(houseguest_id, "a houseguest") if houseguest_id is not None else "a houseguest"

    def list_names(self, houseguest_ids: Iterable[int]) -> str:
        """Join the known names for a sentence."""
        known = [self.names[houseguest_id] for houseguest_id in houseguest_ids if houseguest_id in self.names]
        return f"{', '.join(known[:-1])} and {known[-1]}" if len(known) > 1 else "".join(known)

    def add_person(self, houseguest_id: int | None, role: str) -> None:
        """Add a participant once, keeping their first and most specific role."""
        if houseguest_id is None or houseguest_id not in self.names:
            return
        if all(person["id"] != houseguest_id for person in self.participants):
            self.participants.append({"id": houseguest_id, "name": self.names[houseguest_id], "role": role})

    def add_detail(self, label: str, value: str) -> None:
        """Add one labelled fact, if there is anything to say."""
        if value:
            self.details.append({"label": label, "value": value})


def _competition(beat: _Beat) -> None:
    data = beat.data
    winner_id = optional_id(data.get("winner_id"))
    kind = str(data.get("comp_type", "")).lower()
    label = {"hoh": "HoH", "veto": "veto"}.get(kind, "special")
    role = {"hoh": "HoH", "veto": "Veto winner"}.get(kind, "Winner")
    if is_final_three(data):
        label = f"final {label}"
    beat.title = _sentence(f"{label} competition")
    beat.add_person(winner_id, role)
    entries = [entry for entry in data.get("entries") or [] if entry.get("houseguest_id") is not None]
    for entry in entries:
        beat.add_person(int(entry["houseguest_id"]), "Competitor")
    if winner_id is None:
        beat.summary = "The competition ended without a recorded winner."
        return
    beat.summary = _sentence(f"{beat.name(winner_id)} won the {label} competition.")
    category = str(data.get("category") or "")
    beat.add_detail("Type", _CATEGORY_LABELS.get(category, _sentence(category.replace("_", " "))))
    if entries:
        favorite = max(entries, key=lambda entry: float(entry.get("probability") or 0.0))
        beat.add_detail("Players", str(len(entries)))
        beat.add_detail("Winner's chance beforehand", _percent(data.get("winner_probability")))
        beat.add_detail(
            "Favorite beforehand",
            f"{beat.name(int(favorite['houseguest_id']))}, {_percent(favorite.get('probability'))}",
        )


def _nomination(beat: _Beat) -> None:
    data = beat.data
    hoh_id = optional_id(data.get("hoh_id"))
    nominees = nominee_ids_of(data)
    beat.add_person(hoh_id, "HoH")
    for nominee in nominees:
        beat.add_person(nominee, "On the block" if data.get("automatic") else "Nominee")
    if data.get("automatic"):
        beat.title = "Final three block"
        beat.summary = _sentence(
            f"{beat.name(hoh_id)} won the final HoH, so {beat.list_names(nominees)} are automatically on the block."
        )
    else:
        beat.title = "Nominations"
        beat.summary = _sentence(f"{beat.name(hoh_id)} nominated {beat.list_names(nominees)}.")
    if data.get("ignored_producer_nomination"):
        beat.add_detail("Producer nomination not used", str(data["ignored_producer_nomination"]))


def _veto_ceremony(beat: _Beat) -> None:
    data = beat.data
    winner_id = optional_id(data.get("veto_winner_id"))
    winner = beat.name(winner_id)
    beat.add_person(winner_id, "Veto winner")
    if not data.get("veto_used"):
        beat.title = "Veto not used"
        beat.summary = _sentence(
            f"{winner} could not use the veto, because nobody could legally replace a nominee."
            if data.get("veto_available") is False
            else f"{winner} did not use the veto. The nominations stay the same."
        )
        return
    saved_id = optional_id(data.get("saved_id"))
    replacement_id = optional_id(data.get("replacement_id"))
    self_save = bool(data.get("self_save", saved_id is None))
    beat.title = "Veto used"
    beat.add_person(None if self_save else saved_id, "Saved")
    beat.add_person(replacement_id, "Replacement nominee")
    beat.summary = _sentence(f"{winner} used the veto to save {'themselves' if self_save else beat.name(saved_id)}.")
    if replacement_id is not None:
        beat.summary += _sentence(f" {beat.name(replacement_id)} is the replacement nominee.")


def _eviction(beat: _Beat, ballots: Sequence[tuple[int, int]], hoh_id: int | None) -> None:
    data = beat.data
    evicted_id = optional_id(data.get("evicted_id"))
    survivor_id = next((person for person in beat.involved if person != evicted_id), None)
    votes = count_votes(data)
    evicted, hoh = beat.name(evicted_id), beat.name(hoh_id)
    beat.title = "Eviction"
    beat.add_person(evicted_id, "Evicted")
    beat.add_person(survivor_id, "Stayed")
    if votes.kind == "sole_hoh_vote":
        beat.summary = _sentence(f"{hoh} cast the only vote and evicted {evicted}.")
        if is_final_three(data) and survivor_id is not None:
            beat.summary += f" {beat.name(survivor_id)} is in the final two."
    elif votes.kind == "hoh_tiebreak":
        beat.summary = (
            f"The house tied {votes.to_evict} to {votes.to_keep}. "
            + _sentence(f"{hoh} broke the tie and evicted {evicted}.")
        )
    elif votes.total == 1:
        beat.summary = _sentence(f"{evicted} was evicted by the only vote.")
    elif votes.total > 1:
        beat.summary = _sentence(f"{evicted} was evicted by a vote of {votes.to_evict} to {votes.to_keep}.")
    else:
        beat.summary = _sentence(f"{evicted} was evicted.")
    for target_id in (evicted_id, survivor_id):
        voters = [voter for voter, target in ballots if target == target_id and voter != hoh_id]
        beat.add_detail(f"Voted to evict {beat.name(target_id)}", beat.list_names(voters))
    if votes.kind != "house_vote":
        beat.add_person(hoh_id, "HoH")
        beat.add_detail("Only vote" if votes.kind == "sole_hoh_vote" else "Deciding vote", f"{hoh}, to evict {evicted}")


def _jury_vote(beat: _Beat) -> None:
    juror_id = optional_id(beat.data.get("juror_id"))
    finalist_id = optional_id(beat.data.get("voted_for_id"))
    beat.title = "Jury vote"
    beat.add_person(juror_id, "Juror")
    beat.add_person(finalist_id, "Finalist")
    beat.summary = _sentence(f"{beat.name(juror_id)} voted for {beat.name(finalist_id)} to win.")


def _finale(beat: _Beat) -> None:
    data = beat.data
    winner_id = optional_id(data.get("winner_id"))
    runner_up_id = optional_id(data.get("runner_up_id"))
    beat.title = "Finale"
    beat.add_person(winner_id, "Winner")
    beat.add_person(runner_up_id, "Second place")
    beat.summary = _sentence(f"{beat.name(winner_id)} won the season.")
    winner_votes, other_votes = int(data.get("winner_votes") or 0), int(data.get("runner_up_votes") or 0)
    if winner_votes + other_votes == 0 or runner_up_id is None:
        return
    tiebreak = data.get("jury_tiebreak")
    if isinstance(tiebreak, Mapping):
        # The stored total includes the deciding ballot, so report the tie itself.
        juror_id = optional_id(tiebreak.get("juror_id"))
        beat.summary += (
            f" The jury tied {winner_votes - 1} to {other_votes}, "
            f"and a deciding vote went against {beat.name(runner_up_id)}."
        )
        beat.add_person(juror_id, "Deciding juror")
        beat.add_detail("Deciding vote", f"{beat.name(juror_id)}, for {beat.name(winner_id)}")
    else:
        beat.summary += f" The jury voted {winner_votes} to {other_votes} over {beat.name(runner_up_id)}."


def _social(beat: _Beat, kind: str) -> None:
    pair = beat.list_names(list(beat.involved)[:2]) or "Two houseguests"
    for person in beat.involved:
        beat.add_person(person, "Houseguest")
    if kind == EventType.ARGUMENT.value:
        beat.title, beat.summary = "Argument", f"{pair} had an argument."
    elif kind == EventType.BONDING.value:
        beat.title, beat.summary = "Getting closer", f"{pair} grew closer."
    else:
        mood = {"positive": "a good", "negative": "an uncomfortable"}.get(str(beat.data.get("outcome", "")), "a quiet")
        beat.title, beat.summary = "House talk", f"{pair} had {mood} conversation."


def _alliance(beat: _Beat, kind: str) -> None:
    data = beat.data
    # Stored names end in a member count: "Crimson Circle 3".
    bare = re.sub(r"\s+\d+$", "", str(data.get("alliance_name") or ""))
    name = "their alliance" if not bare else bare if bare.lower().startswith("the ") else f"the {bare}"
    if kind == EventType.BETRAYAL.value:
        departed = [int(member) for member in data.get("departed_member_ids") or []]
        if not departed and data.get("outcome") in {"departure", "subgroup_split"} and beat.involved:
            departed = [beat.involved[0]]
        beat.title = "Alliance trouble"
        for member in departed:
            beat.add_person(member, "Left the alliance")
        for member in beat.involved:
            beat.add_person(member, "Member")
        beat.summary = (
            f"{beat.list_names(departed)} left {name}."
            if departed
            else _sentence(f"{name} had a falling out but stayed together.")
        )
        return
    members = [int(member) for member in data.get("member_ids") or beat.involved]
    for member in members:
        beat.add_person(member, "Member")
    if kind == EventType.ALLIANCE_FORMED.value:
        beat.title, beat.summary = "New alliance", f"{beat.list_names(members)} formed {name}."
    else:
        beat.title, beat.summary = "Alliance over", _sentence(f"{name} broke up.")


def _other(beat: _Beat, kind: str, description: str) -> None:
    """Describe a twist or any other narrated event from its stored sentence."""
    twist = _TWIST_TITLES.get(str(beat.data.get("twist_type", "")))
    beat.title = twist or _sentence(kind.replace("_", " "))
    readable = re.sub(r"\bHG (\d+)\b", lambda match: beat.name(int(match.group(1))), description)
    beat.summary = _sentence(readable.replace("_", " "))
    for person in beat.involved:
        beat.add_person(person, "Houseguest")


def _describe(
    kind: str, description: str, beat: _Beat, *, ballots: Sequence[tuple[int, int]], hoh_id: int | None
) -> None:
    """Fill in one beat according to its kind."""
    if kind == EventType.COMPETITION.value:
        _competition(beat)
    elif kind == EventType.NOMINATION.value:
        _nomination(beat)
    elif kind == EventType.VETO_CEREMONY.value:
        _veto_ceremony(beat)
    elif kind == EventType.EVICTION.value:
        _eviction(beat, ballots, hoh_id)
    elif kind == EventType.JURY_VOTE.value:
        _jury_vote(beat)
    elif kind == EventType.FINALE.value:
        _finale(beat)
    elif kind in _SOCIAL_KINDS:
        _social(beat, kind)
    elif kind in _ALLIANCE_KINDS:
        _alliance(beat, kind)
    else:
        _other(beat, kind, description)


def _narration_by_event(
    connection: sqlite3.Connection, season_id: int, names: Mapping[int, str]
) -> dict[int, list[dict[str, Any]]]:
    """Return stored lines by event, with the speaker split from the words."""
    lines: dict[int, list[dict[str, Any]]] = {}
    for row in connection.execute(
        """
        SELECT nl.event_id, nl.houseguest_id, nl.narrative_type, nl.content
        FROM narrative_log nl
        INNER JOIN events e ON e.id = nl.event_id
        WHERE e.season_id = ?
        ORDER BY nl.id ASC;
        """,
        (season_id,),
    ):
        speaker_id = optional_id(row["houseguest_id"])
        text = str(row["content"])
        spoken = _CONFESSIONAL.match(text) if speaker_id is not None else None
        lines.setdefault(int(row["event_id"]), []).append(
            {
                "type": str(row["narrative_type"]),
                "speaker_id": speaker_id,
                "speaker": names.get(speaker_id) if speaker_id is not None else None,
                "text": spoken.group("text") if spoken is not None else text,
            }
        )
    return lines


def _ballots_by_week(connection: sqlite3.Connection, season_id: int) -> dict[int, list[tuple[int, int]]]:
    """Return (voter, voted to evict) pairs by week id."""
    ballots: dict[int, list[tuple[int, int]]] = {}
    for row in connection.execute(
        """
        SELECT v.week_id, v.voter_id, v.voted_to_evict_id
        FROM votes v INNER JOIN weeks w ON w.id = v.week_id
        WHERE w.season_id = ? ORDER BY v.id ASC;
        """,
        (season_id,),
    ):
        ballots.setdefault(int(row["week_id"]), []).append((int(row["voter_id"]), int(row["voted_to_evict_id"])))
    return ballots


def build_story(
    connection: sqlite3.Connection,
    season_id: int,
    *,
    through_event_id: int | None,
    week_number: int | None = None,
) -> list[dict[str, Any]]:
    """Return chronological beats up to `through_event_id` (None = whole season)."""
    names = {
        int(row["id"]): str(row["name"])
        for row in connection.execute("SELECT id, name FROM houseguests WHERE season_id = ?;", (season_id,))
    }
    narration = _narration_by_event(connection, season_id, names)
    ballots = _ballots_by_week(connection, season_id)
    beats: list[dict[str, Any]] = []
    current_week: int | None = None
    hoh_id: int | None = None
    for row in connection.execute(
        """
        SELECT e.id, e.week_id, e.day_number, e.event_type, e.description, e.involved_houseguests_json, e.data_json,
               w.week_number
        FROM events e
        LEFT JOIN weeks w ON w.id = e.week_id
        WHERE e.season_id = ? AND (? IS NULL OR e.id <= ?) AND e.event_type != 'relationship_change'
        ORDER BY e.id ASC;
        """,
        (season_id, through_event_id, through_event_id),
    ):
        kind = str(row["event_type"])
        week = optional_id(row["week_number"])
        if week is not None:
            current_week = week
        elif kind in _ALLIANCE_KINDS:
            week = current_week
        data = json.loads(row["data_json"] or "{}")
        if kind == EventType.NOMINATION.value:
            hoh_id = optional_id(data.get("hoh_id"))
        event_id = int(row["id"])
        lines = narration.get(event_id, [])
        if not is_story_beat(kind, bool(lines)) or (week_number is not None and week != week_number):
            continue
        involved = [int(person) for person in json.loads(row["involved_houseguests_json"] or "[]")]
        beat = _Beat(names, data, involved)
        week_ballots = ballots.get(int(row["week_id"]), []) if row["week_id"] is not None else []
        _describe(kind, str(row["description"]), beat, ballots=week_ballots, hoh_id=hoh_id)
        beats.append(
            {
                "event_id": event_id,
                "week_number": week,
                "day_number": int(row["day_number"]),
                "kind": kind,
                "title": beat.title,
                "summary": beat.summary,
                "participants": beat.participants,
                "details": beat.details,
                "narration": lines,
            }
        )
    return beats


__all__ = ["build_story", "is_story_beat"]
