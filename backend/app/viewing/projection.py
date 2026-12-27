"""Everything a season shows, limited to what the viewer has revealed.

`SeasonView` is the only way API routes read season data. When nothing is hidden
it reads the live tables; otherwise it starts from the snapshot of the last week
watched to its end and replays the revealed facts on top. If that cannot be done
it raises `ProjectionUnavailableError` instead of falling back to live values.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
from typing import Any

from backend.app.database import get_connection
from backend.app.engine.rules import rules_for_config
from backend.app.engine.snapshots import capture_season_tables, load_snapshot_tables
from backend.app.engine.story import build_story, is_story_beat
from backend.app.models.alliance import Alliance
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.event import EventType
from backend.app.models.houseguest import Houseguest
from backend.app.models.relationship import Relationship
from backend.app.models.season import Season, SeasonStatus
from backend.app.models.week import Week
from backend.app.viewing.timeline import SeasonNotFoundError, Timeline, decode_object

Row = dict[str, Any]
Tables = dict[str, list[Row]]

_RELATIONSHIP_SCALES: frozenset[str] = frozenset({"personal_affinity", "strategic_assessment", "trust"})
# Written by the simulation, so they can hold a result nobody has seen yet.
_ENGINE_CONFIG_KEYS: frozenset[str] = frozenset({"active_secret_power"})


class ProjectionUnavailableError(RuntimeError):
    """The viewed moment cannot be rebuilt, so it is withheld."""


def public_config(config: Row, *, at_end: bool) -> Row:
    """Return a season config without anything the simulation wrote ahead of the viewer."""
    return config if at_end else {key: value for key, value in config.items() if key not in _ENGINE_CONFIG_KEYS}


@contextmanager
def open_season_view(season_id: int, *, db_path: str | Path | None = None) -> Iterator[SeasonView]:
    """Open one consistent, read-only view of a season."""
    with closing(get_connection(db_path=db_path)) as connection:
        # One read transaction: a week that commits meanwhile must not be half visible.
        connection.execute("BEGIN;")
        yield SeasonView(connection, season_id)


class SeasonView:
    """One season as far as the viewer has watched it."""

    def __init__(self, connection: sqlite3.Connection, season_id: int) -> None:
        self.connection = connection
        self.season_id = season_id
        self.timeline = Timeline.load(connection, season_id)
        self.position = self.timeline.position
        self._season = dict(connection.execute("SELECT * FROM seasons WHERE id = ?;", (season_id,)).fetchone())
        self._tables: Tables | None = None

    # -- Position ---------------------------------------------------------------

    def viewing(self) -> Row:
        return self.timeline.viewing()

    def _is_revealed(self, event_id: int) -> bool:
        return event_id <= self.position

    def _week_is_complete(self, week_number: int) -> bool:
        return week_number <= self.timeline.last_complete_week

    # -- State tables -----------------------------------------------------------

    @property
    def tables(self) -> Tables:
        if self._tables is None:
            if self.timeline.at_end:
                self._tables = capture_season_tables(self.connection, self.season_id)
            else:
                try:
                    self._tables = self._projected_tables()
                except (KeyError, TypeError, ValueError) as error:
                    raise ProjectionUnavailableError(
                        "This moment of the season cannot be shown. Finish the week to carry on."
                    ) from error
        return self._tables

    def _projected_tables(self) -> Tables:
        snapshot = load_snapshot_tables(self.connection, self.season_id, self.timeline.last_complete_week)
        if snapshot is None:
            raise ValueError("No snapshot to start from.")
        tables: Tables = snapshot["tables"]
        rows = self.connection.execute(
            """
            SELECT id, event_type, data_json FROM events
            WHERE season_id = ? AND id > ? AND id <= ?
            ORDER BY id ASC;
            """,
            (self.season_id, int(snapshot["last_event_id"]), self.position),
        ).fetchall()
        week_by_event = {event.id: event.week for event in self.timeline.revealed}
        replay = _Replay(tables, prune_evicted=rules_for_config(self.timeline.config).prune_evicted_members)
        for row in rows:
            data = decode_object(row["data_json"])
            kind = str(row["event_type"])
            if kind == EventType.EVICTION.value:
                evicted_id = int(data.get("evicted_id") or data["second_evicted_id"])
                # These three columns are written by this very eviction, so they are now public.
                facts = self.connection.execute(
                    "SELECT id, status, eviction_week, finish_position FROM houseguests WHERE id = ?;", (evicted_id,)
                ).fetchone()
                replay.evict(dict(facts), week_by_event[int(row["id"])])
            else:
                replay.apply(kind, data, week_by_event[int(row["id"])])
        return tables

    # -- Season, houseguests, relationships, alliances ----------------------------

    def season_summary(self) -> Row:
        """Return the season row as the viewer knows it."""
        at_end = self.timeline.at_end
        return {
            **{key: self._season[key] for key in ("id", "name", "houseguest_count", "rng_seed", "created_at")},
            "status": self._season["status"] if at_end else SeasonStatus.ACTIVE.value,
            "current_week": int(self._season["current_week"]) if at_end else self.timeline.viewed_week,
            "config": public_config(self.timeline.config, at_end=at_end),
        }

    def houseguests(self) -> list[Houseguest]:
        attributes: dict[int, dict[AttributeName, Attribute]] = {}
        for row in self.tables["attributes"]:
            name = AttributeName(str(row["stat_name"]))
            attributes.setdefault(int(row["houseguest_id"]), {})[name] = Attribute(
                houseguest_id=int(row["houseguest_id"]),
                stat_name=name,
                base_value=int(row["base_value"]),
                current_value=float(row["current_value"]),
            )
        drift = self._drift_by_houseguest()
        fields = Houseguest.model_fields.keys() - {"attributes"}
        return [
            Houseguest(
                **{key: value for key, value in row.items() if key in fields},
                **drift.get(int(row["id"]), {}),
                attributes=AttributeSet(attributes=attributes.get(int(row["id"]), {})),
            )
            for row in self.tables["houseguests"]
        ]

    def _drift_by_houseguest(self) -> dict[int, Row]:
        """Summarise personality drift. It is applied after the eviction, so only finished weeks count."""
        weekly: dict[int, dict[int, list[float]]] = {}
        for row in self.connection.execute(
            "SELECT houseguest_id, week_number, delta_value FROM personality_drift_log WHERE season_id = ?;",
            (self.season_id,),
        ):
            if self._week_is_complete(int(row["week_number"])):
                weeks = weekly.setdefault(int(row["houseguest_id"]), {})
                weeks.setdefault(int(row["week_number"]), []).append(float(row["delta_value"]))
        summary: dict[int, Row] = {}
        for houseguest_id, weeks in weekly.items():
            deltas = [delta for values in weeks.values() for delta in values]
            summary[houseguest_id] = {
                "drift_total_delta": sum(deltas),
                "drift_total_magnitude": sum(abs(delta) for delta in deltas),
                "drift_last_week_magnitude": sum(abs(delta) for delta in weeks[max(weeks)]),
                "drift_last_week": max(weeks),
            }
        return summary

    def _names(self) -> dict[int, str]:
        return {
            int(row["id"]): str(row["name"])
            for row in self.connection.execute(
                "SELECT id, name FROM houseguests WHERE season_id = ?;", (self.season_id,)
            )
        }

    def relationships(self) -> list[Row]:
        names = self._names()
        rows = [
            {**row, "source_name": names[row["houseguest_a_id"]], "target_name": names[row["houseguest_b_id"]]}
            for row in self.tables["relationships"]
        ]
        return sorted(rows, key=lambda row: (row["houseguest_a_id"], row["houseguest_b_id"]))

    def alliances(self) -> list[Row]:
        names = self._names()
        members: dict[int, list[Row]] = {}
        for row in sorted(self.tables["alliance_members"], key=lambda item: (item["joined_week"], item["id"])):
            members.setdefault(row["alliance_id"], []).append({**row, "name": names[row["houseguest_id"]]})
        ordered = sorted(self.tables["alliances"], key=lambda row: (row["formation_week"], row["id"]))
        return [{**row, "members": members.get(row["id"], [])} for row in ordered]

    # -- Weeks, competitions, votes -------------------------------------------------

    def weeks(self) -> list[Row]:
        """Return week rows, filled in only as their ceremonies are revealed."""
        rows = self.connection.execute(
            "SELECT * FROM weeks WHERE season_id = ? AND week_number <= ? ORDER BY week_number ASC;",
            (self.season_id, self.timeline.viewed_week),
        ).fetchall()
        return [
            dict(row) if self._week_is_complete(int(row["week_number"])) else self._partial_week(dict(row))
            for row in rows
        ]

    def _partial_week(self, live: Row) -> Row:
        week = {key: live[key] for key in ("id", "season_id", "week_number")} | {
            "hoh_id": None,
            "nominee_1_id": None,
            "nominee_2_id": None,
            "veto_winner_id": None,
            "veto_used": 0,
            "replacement_nominee_id": None,
            "evicted_id": None,
            "is_double_eviction": 0,
            "status": "active",
        }
        for event in self.timeline.revealed:
            if event.week != live["week_number"]:
                continue
            if event.type == EventType.COMPETITION.value:
                column = {"hoh": "hoh_id", "veto": "veto_winner_id"}.get(str(event.data.get("comp_type")))
                if column is not None:
                    week[column] = event.data.get("winner_id")
            elif event.type == EventType.NOMINATION.value:
                nominees = event.data["nominee_ids"]
                week |= {"hoh_id": event.data["hoh_id"], "nominee_1_id": nominees[0], "nominee_2_id": nominees[1]}
            elif event.type == EventType.VETO_CEREMONY.value:
                changed = ("nominee_1_id", "nominee_2_id", "veto_used", "replacement_nominee_id")
                week |= {key: live[key] for key in changed}
            elif event.type == EventType.EVICTION.value:
                week["evicted_id"] = event.data.get("evicted_id")
        return week

    def competitions(self) -> list[Row]:
        shown = {
            int(event.data["competition_id"])
            for event in self.timeline.revealed
            if event.type == EventType.COMPETITION.value and event.data.get("competition_id") is not None
        }
        names = self._names()
        entries: dict[int, list[Row]] = {}
        for row in self.connection.execute(
            """
            SELECT ce.* FROM competition_entries ce
            INNER JOIN competitions c ON c.id = ce.competition_id
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ?
            ORDER BY ce.final_rank ASC;
            """,
            (self.season_id,),
        ):
            entries.setdefault(int(row["competition_id"]), []).append(
                {**dict(row), "name": names[int(row["houseguest_id"])]}
            )
        payload: list[Row] = []
        for row in self.connection.execute(
            """
            SELECT c.*, w.week_number FROM competitions c
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ?
            ORDER BY w.week_number ASC, c.id ASC;
            """,
            (self.season_id,),
        ):
            if int(row["id"]) not in shown and not self._week_is_complete(int(row["week_number"])):
                continue
            item = dict(row)
            item["probability_distribution"] = _decode_list(item.pop("probability_distribution_json"))
            item["entries"] = entries.get(int(row["id"]), [])
            payload.append(item)
        return payload

    def votes(self) -> list[Row]:
        """Return eviction ballots, each week's together once its eviction is revealed."""
        counted = {event.week for event in self.timeline.revealed if event.type == EventType.EVICTION.value}
        rows = self.connection.execute(
            """
            SELECT v.*, w.week_number FROM votes v
            INNER JOIN weeks w ON w.id = v.week_id
            WHERE w.season_id = ?
            ORDER BY w.week_number ASC, v.voter_id ASC;
            """,
            (self.season_id,),
        )
        return [
            dict(row)
            for row in rows
            if int(row["week_number"]) in counted or self._week_is_complete(int(row["week_number"]))
        ]

    def voting_history(self) -> Row:
        """Return who voted for whom each week, and the jury's ballots, as far as revealed.

        Odds and dice rolls stay out: they are producer information.
        """
        ballots: dict[int, list[Row]] = {}
        for row in self.votes():
            ballots.setdefault(int(row["week_id"]), []).append(
                {"voter_id": int(row["voter_id"]), "voted_to_evict_id": int(row["voted_to_evict_id"])}
            )
        evictions: dict[int, Row] = {}
        for event in self.timeline.revealed:
            # Special evictions carry no house vote, so keep the week's first ordinary one.
            if event.type == EventType.EVICTION.value and "vote_tally" in event.data:
                evictions.setdefault(event.week, event.data)
        weeks: list[Row] = []
        for week in self.weeks():
            facts = evictions.get(int(week["week_number"]), {})
            nominees = [week[key] for key in ("nominee_1_id", "nominee_2_id") if week[key] is not None]
            weeks.append(
                {
                    "week_number": week["week_number"],
                    "hoh_id": week["hoh_id"],
                    "nominee_ids": nominees,
                    "evicted_id": week["evicted_id"],
                    "votes": ballots.get(int(week["id"]), []),
                    "tiebreak_vote_id": facts.get("hoh_tiebreak_vote"),
                }
            )
        return {"weeks": weeks, "jury": self._jury_ballots()}

    def _jury_ballots(self) -> Row | None:
        """Return jury ballots read out so far, or None before the first one."""
        result = self.finale()
        votes = [
            {"juror_id": int(event.data["juror_id"]), "voted_for_id": int(event.data["voted_for_id"])}
            for event in self.timeline.revealed
            if event.type == EventType.JURY_VOTE.value
        ]
        if not votes and result is not None:
            # Seasons finished before ballots had their own events.
            votes = [
                {"juror_id": int(row["juror_id"]), "voted_for_id": int(row["voted_for_id"])}
                for row in result["jury_votes"]
            ]
        if not votes and result is None:
            return None
        return {"votes": votes, "winner_id": None if result is None else result.get("winner_id")}

    # -- Events, narration, story ---------------------------------------------------

    def events(self) -> list[Row]:
        return [
            dict(row)
            for row in self.connection.execute(
                "SELECT * FROM events WHERE season_id = ? AND id <= ? ORDER BY id ASC;",
                (self.season_id, self.position),
            )
        ]

    def _all_narrative(self) -> Iterator[tuple[Row, bool, bool]]:
        """Yield every line, whether it may be shown, and whether it was written in its event's week."""
        weeks_by_event = {event.id: event.week for event in self.timeline.events}
        for line, written_week in self.timeline.lines:
            event_id = line["event_id"]
            timely = event_id is not None and written_week == weeks_by_event[event_id]
            # Anything else may draw on a whole other week: wait until that week is over.
            visible = (event_id is None or self._is_revealed(event_id)) and (
                timely or self._week_is_complete(written_week)
            )
            yield line, visible, timely

    def narrative(self) -> list[Row]:
        return [row for row, visible, _ in self._all_narrative() if visible]

    def story(self, week_number: int | None = None) -> list[Row]:
        """Return revealed story beats.

        Lines written in a later week stay out, so beats already read never change.
        They still appear among the diary entries once that week is over.
        """
        beats = build_story(
            self.connection, self.season_id, through_event_id=self.position, week_number=week_number
        )
        withheld = {
            (row["event_id"], row["content"])
            for row, visible, timely in self._all_narrative()
            if not (visible and timely)
        }
        shown: list[Row] = []
        for beat in beats:
            lines = [line for line in beat["narration"] if (beat["event_id"], line["text"]) not in withheld]
            if is_story_beat(beat["kind"], bool(lines)):
                shown.append({**beat, "narration": lines})
        return shown

    def finale(self) -> Row | None:
        """Return the result, or None until the finale has been revealed."""
        if not self.timeline.season_revealed:
            return None
        row = self.connection.execute(
            "SELECT data_json FROM events WHERE season_id = ? AND event_type = 'finale' ORDER BY id DESC LIMIT 1;",
            (self.season_id,),
        ).fetchone()
        if row is None:
            return None
        ballots = [
            {**dict(vote), "distribution": _decode_list(vote["probability_distribution_json"])}
            for vote in self.connection.execute(
                "SELECT * FROM jury_votes WHERE season_id = ? ORDER BY id ASC;", (self.season_id,)
            )
        ]
        for ballot in ballots:
            del ballot["probability_distribution_json"]
        return {**decode_object(row["data_json"]), "jury_votes": ballots}

    # -- Combined payloads ------------------------------------------------------------

    def week_detail(self, week_number: int) -> Row | None:
        """Return one week as revealed so far, or None when the viewer has not reached it."""
        week = next((row for row in self.weeks() if row["week_number"] == week_number), None)
        if week is None:
            return None
        week_id = week["id"]
        return {
            "week": week,
            "competitions": [row for row in self.competitions() if row["week_id"] == week_id],
            "votes": [row for row in self.votes() if row["week_id"] == week_id],
            "events": [row for row in self.events() if row["week_id"] == week_id],
            "narrative": [row for row in self.narrative() if row["week_id"] == week_id],
        }

    def state(self) -> Row:
        """Return the full season payload."""
        summary = self.season_summary()
        houseguests = self.houseguests()
        season = Season(
            **{key: summary[key] for key in ("id", "name", "status", "houseguest_count", "current_week", "config")},
            houseguests=houseguests,
        )
        member_ids: dict[int, list[int]] = {}
        for row in self.tables["alliance_members"]:
            if row["left_week"] is None:
                member_ids.setdefault(row["alliance_id"], []).append(row["houseguest_id"])
        return {
            "season": season.model_dump(mode="json"),
            "houseguests": [houseguest.model_dump(mode="json") for houseguest in houseguests],
            "relationships": [
                Relationship(**{key: row[key] for key in Relationship.model_fields}).model_dump(mode="json")
                for row in self.tables["relationships"]
            ],
            "alliances": [
                Alliance(**row, member_ids=sorted(member_ids.get(row["id"], []))).model_dump(mode="json")
                for row in self.tables["alliances"]
            ],
            "weeks": [Week(**row).model_dump(mode="json") for row in self.weeks()],
            "events": self.events(),
            "viewing": self.viewing(),
        }


class _Replay:
    """Applies revealed facts to a snapshot's tables in place."""

    def __init__(self, tables: Tables, *, prune_evicted: bool) -> None:
        self.tables = tables
        self.prune_evicted = prune_evicted
        self.houseguests = {row["id"]: row for row in tables["houseguests"]}
        self.relationships = {(row["houseguest_a_id"], row["houseguest_b_id"]): row for row in tables["relationships"]}
        self.alliances = {row["id"]: row for row in tables["alliances"]}

    def evict(self, facts: Row, week: int) -> None:
        self.houseguests[facts["id"]].update(facts)
        if self.prune_evicted:
            self._leave([row["id"] for row in self.tables["alliances"] if row["status"] == "active"], [facts["id"]], week)

    def apply(self, kind: str, data: Row, week: int) -> None:
        if kind == "relationship_change":
            if data["scale"] not in _RELATIONSHIP_SCALES:
                raise ValueError(f"Unknown relationship scale {data['scale']!r}.")
            pair = self.relationships[(data["source_houseguest_id"], data["target_houseguest_id"])]
            pair[data["scale"]] = data["new_value"]
        elif kind == "producer_attribute_edit":
            for row in self.tables["attributes"]:
                if row["houseguest_id"] == data["houseguest_id"] and row["stat_name"] == data["stat_name"]:
                    row["current_value"] = data["new_value"]
                    if data["update_base"]:
                        row["base_value"] = int(data["new_value"])
        elif kind == EventType.ALLIANCE_FORMED.value:
            self._form(data, week)
        elif kind == "alliance_exposed":
            self.alliances[data["alliance_id"]]["secrecy"] = 0.0
        elif kind == EventType.ALLIANCE_DISSOLVED.value:
            self.alliances[data["alliance_id"]].update(status="dissolved", dissolved_week=week)
        elif kind == EventType.BETRAYAL.value and data.get("alliance_id") is not None:
            self._fracture(data, week)

    def _form(self, data: Row, week: int) -> None:
        measures = ("strength", "secrecy", "integrity", "fracture_risk", "stability")
        alliance = {
            "id": data["alliance_id"],
            "season_id": self.tables["seasons"][0]["id"],
            "name": data["alliance_name"],
            "formation_week": week,
            **{key: data[key] for key in measures},
            "last_fracture_week": None,
            "last_fracture_outcome": None,
            "status": "active",
            "dissolved_week": None,
        }
        self.alliances[alliance["id"]] = alliance
        self.tables["alliances"].append(alliance)
        next_id = max((row["id"] for row in self.tables["alliance_members"]), default=0) + 1
        for index, houseguest_id in enumerate(data["member_ids"]):
            self.tables["alliance_members"].append(
                {
                    "id": next_id + index,
                    "alliance_id": alliance["id"],
                    "houseguest_id": houseguest_id,
                    "joined_week": week,
                    "left_week": None,
                    "role": "leader" if index == 0 else "member",
                }
            )

    def _fracture(self, data: Row, week: int) -> None:
        outcome = data.get("outcome")
        self.alliances[data["alliance_id"]].update(
            last_fracture_week=week,
            last_fracture_outcome=outcome,
            integrity=data["integrity"],
            fracture_risk=data["fracture_probability"],
        )
        departed = data.get("departed_member_ids")
        if departed is None:
            # Older events name only the betrayer; anyone else who left shows once the week is over.
            departed = [data["betrayer_id"]] if outcome in {"departure", "subgroup_split"} else []
        self._leave([data["alliance_id"]], departed, week)

    def _leave(self, alliance_ids: Iterable[int], houseguest_ids: Iterable[int], week: int) -> None:
        alliances, leavers = set(alliance_ids), set(houseguest_ids)
        for row in self.tables["alliance_members"]:
            if row["alliance_id"] in alliances and row["houseguest_id"] in leavers and row["left_week"] is None:
                row["left_week"] = week


def _decode_list(payload: str | None) -> list[Row]:
    try:
        decoded = json.loads(payload or "[]")
    except json.JSONDecodeError:
        return []
    return decoded if isinstance(decoded, list) else []


__all__ = [
    "ProjectionUnavailableError",
    "SeasonNotFoundError",
    "SeasonView",
    "open_season_view",
    "public_config",
]
