"""The reveal cursor: pacing, resuming, and never showing what has not been watched."""

from __future__ import annotations

from contextlib import closing
import json
import os
from pathlib import Path
import random
from typing import Any

from fastapi.testclient import TestClient
import pytest

from backend.app.database import get_connection
from backend.app.engine.event_engine import reset_season_template_state
from backend.app.engine.snapshots import load_snapshot_tables
from backend.app.viewing import pacing
from backend.app.viewing.projection import SeasonView
from backend.app.viewing.timeline import Timeline
from backend.tests.season_helpers import create_legacy_season
from backend.tests.viewing_helpers import (
    CONTROLS,
    HEADERS,
    app_client,
    copy_database,
    new_season,
    press,
    rows,
    simulate,
)

CLOCK_KEYS = {"created_at", "updated_at"}


def timeline_of(db_path: Path, season_id: int) -> Timeline:
    with closing(get_connection(db_path)) as connection:
        return Timeline.load(connection, season_id)


def every_get(client: TestClient, db_path: Path, season_id: int) -> dict[str, Any]:
    """Call every season-related GET this package serves, including ids the viewer should not know yet.

    `/api/archive` belongs to the story package and has its own test below.
    """
    base = f"/api/seasons/{season_id}"
    paths = ["/api/seasons", "/api/roster?page_size=500", "/api/roster?best_finish_max=1", base]
    paths += [f"{base}/{name}" for name in ("viewing", "story", "voting-history", "weeks", "narrative", "competitions")]
    paths += [f"{base}/{name}" for name in ("relationships", "alliances", "houseguests?mode=production")]
    weeks = len(rows(db_path, "SELECT id FROM weeks WHERE season_id = ?;", season_id))
    for week in {1, max(1, weeks // 2), max(1, weeks)}:
        paths += [f"{base}/weeks/{week}", f"{base}/story?week={week}"]
    newest = rows(db_path, "SELECT MAX(id) AS id FROM competitions;")[0]["id"]
    if newest is not None:
        paths.append(f"{base}/competitions/{newest}")
    for person in rows(
        db_path, "SELECT id, global_houseguest_id AS gid FROM houseguests ORDER BY finish_position LIMIT 2;"
    ):
        paths += [
            f"{base}/houseguests/{person['id']}",
            f"{base}/houseguests/{person['id']}/attributes",
            f"{base}/relationships/{person['id']}",
            f"/api/roster/{person['gid']}",
        ]
    responses: dict[str, Any] = {}
    for path in paths:
        response = client.get(path)
        assert response.status_code in {200, 404}, (path, response.text)
        responses[path] = response.json()
    return responses


def walk(value: Any) -> list[dict[str, Any]]:
    """Return every object nested anywhere in a payload."""
    if isinstance(value, dict):
        return [value] + [found for item in value.values() for found in walk(item)]
    if isinstance(value, list):
        return [found for item in value for found in walk(item)]
    return []


def without_clock(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: without_clock(item) for key, item in value.items() if key not in CLOCK_KEYS}
    return [without_clock(item) for item in value] if isinstance(value, list) else value


class Oracle:
    """What may be known at a position, worked out from raw rows instead of the projection code."""

    def __init__(self, db_path: Path, season_id: int) -> None:
        self.events = rows(db_path, "SELECT * FROM events WHERE season_id = ? ORDER BY id;", season_id)
        for event in self.events:
            event["data"] = json.loads(event["data_json"])
        self.by_type: dict[str, list[dict[str, Any]]] = {}
        for event in self.events:
            self.by_type.setdefault(event["event_type"], []).append(event)
        self.votes = rows(
            db_path, "SELECT v.* FROM votes v JOIN weeks w ON w.id = v.week_id WHERE w.season_id = ?;", season_id
        )
        self.weeks = rows(db_path, "SELECT id, week_number FROM weeks WHERE season_id = ?;", season_id)
        self.lines = rows(db_path, "SELECT * FROM narrative_log WHERE event_id IS NOT NULL;")
        self.final_relationships = {
            (row["houseguest_a_id"], row["houseguest_b_id"]): row
            for row in rows(db_path, "SELECT * FROM relationships WHERE season_id = ?;", season_id)
        }

    def later(self, kind: str, position: int) -> list[dict[str, Any]]:
        return [event for event in self.by_type.get(kind, []) if event["id"] > position]

    def relationship_values(self, position: int) -> dict[tuple[int, int, str], float]:
        values: dict[tuple[int, int, str], float] = {}
        for event in self.by_type["relationship_change"]:
            data = event["data"]
            key = (data["source_houseguest_id"], data["target_houseguest_id"], data["scale"])
            if event["id"] <= position:
                values[key] = data["new_value"]
            else:
                values.setdefault(key, data["old_value"])
        return values

    def check_voting_history(self, payload: dict[str, Any], position: int) -> None:
        """The grid has its own shape, so compare every cell with the raw events."""
        week_ids = {week["week_number"]: week["id"] for week in self.weeks}
        for week in payload["weeks"]:
            where = (position, week)
            week_id = week_ids[week["week_number"]]
            seen: dict[str, list[dict[str, Any]]] = {}
            for event in self.events:
                if event["week_id"] == week_id and event["id"] <= position:
                    seen.setdefault(event["event_type"], []).append(event["data"])
            assert seen, where
            if not any(data["comp_type"] == "hoh" for data in seen.get("competition", [])):
                assert week["hoh_id"] is None, where
            if "nomination" not in seen:
                assert week["nominee_ids"] == [], where
            elif "veto_ceremony" not in seen:
                assert week["nominee_ids"] == seen["nomination"][0]["nominee_ids"], where
            if "eviction" not in seen:
                assert week["evicted_id"] is None and week["tiebreak_vote_id"] is None and week["votes"] == [], where
        read_out = {event["data"]["juror_id"] for event in self.by_type.get("jury_vote", []) if event["id"] <= position}
        jury = payload["jury"]
        assert {vote["juror_id"] for vote in (jury or {"votes": []})["votes"]} == read_out
        if self.later("finale", position):
            assert jury is None or jury["winner_id"] is None

    def check(self, responses: dict[str, Any], position: int) -> None:
        late_evictions = self.later("eviction", position)
        still_in = {event["data"]["evicted_id"] for event in late_evictions}
        late_vote_weeks = {event["week_id"] for event in late_evictions}
        late_competitions = {event["data"]["competition_id"] for event in self.later("competition", position)}
        late_alliances = {event["data"]["alliance_id"] for event in self.later("alliance_formed", position)}
        late_dissolved = {event["data"]["alliance_id"] for event in self.later("alliance_dissolved", position)}
        late_event_ids = {event["id"] for event in self.events if event["id"] > position}
        shown_text = {line["content"] for line in self.lines if line["event_id"] <= position}
        late_text = {line["content"] for line in self.lines if line["event_id"] > position} - shown_text
        finale_pending = bool(self.later("finale", position))
        relationships = self.relationship_values(position)

        for path, payload in responses.items():
            if path.endswith("/voting-history"):
                self.check_voting_history(payload, position)
            text = json.dumps(payload)
            for line in late_text:
                assert json.dumps(line)[1:-1] not in text, (path, position, line)
            for item in walk(payload):
                where = (path, position, item)
                assert item.get("event_id") not in late_event_ids, where
                if "event_type" in item and "id" in item:
                    assert item["id"] not in late_event_ids, where
                if "probability_distribution" in item and "comp_type" in item:
                    assert item["id"] not in late_competitions, where
                if "voted_to_evict_id" in item and not path.endswith("/voting-history"):
                    assert item["week_id"] not in late_vote_weeks, where
                if "archetype" in item and "season_id" in item:
                    if item["id"] in still_in:
                        assert item["status"] == "active", where
                        assert item.get("finish_position") is None and item.get("eviction_week") is None, where
                    if finale_pending:
                        assert item.get("finish_position") not in {1, 2}, where
                if "formation_week" in item:
                    assert item["id"] not in late_alliances, where
                    if item["id"] in late_dissolved:
                        assert item["status"] == "active", where
                if "personal_affinity" in item:
                    pair = (item["houseguest_a_id"], item["houseguest_b_id"])
                    for scale in ("personal_affinity", "strategic_assessment", "trust"):
                        known = relationships.get((*pair, scale), self.final_relationships[pair][scale])
                        assert item[scale] == pytest.approx(known), where
                if "nominee_1_id" in item and "week_number" in item:
                    late = {event["event_type"] for event in self.events
                            if event["id"] > position and event["week_id"] == item["id"]}
                    assert "eviction" not in late or item["evicted_id"] is None, where
                    assert "nomination" not in late or item["nominee_1_id"] is None, where
                    assert "veto_ceremony" not in late or not item["veto_used"], where
                if finale_pending:
                    assert "winner_votes" not in item and "voted_for_id" not in item or item.get("juror_id") in {
                        event["data"]["juror_id"]
                        for event in self.by_type.get("jury_vote", [])
                        if event["id"] <= position
                    }, where
                    assert item.get("status") != "complete" or "hoh_id" in item, where
                    assert not item.get("was_winner") and not item.get("total_wins"), where


@pytest.mark.parametrize("cast", [12, 14, 18])
def test_no_get_reveals_anything_past_the_cursor(tmp_path: Path, cast: int) -> None:
    """Watch an already finished Classic season and check every endpoint after every beat.

    By default the middle weeks go by with End Week, to keep the suite quick.
    BB_SIM_FULL_SWEEP=1 stops at every single beat.
    """
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, cast, 5)
    simulate(db_path, season_id)
    oracle = Oracle(db_path, season_id)
    last_week = cast - 2
    skimmed = range(0) if os.environ.get("BB_SIM_FULL_SWEEP") else range(2, last_week - 1)
    ending: list[tuple[str, str]] = []
    ballots = 0
    with app_client(db_path) as client:
        oracle.check(every_get(client, db_path, season_id), 0)
        viewing = client.get(f"/api/seasons/{season_id}/viewing").json()
        while True:
            skim = viewing["week_complete"] and viewing["week_number"] + 1 in skimmed
            pressed = press(client, season_id, "end-week" if skim else "next-event").json()
            viewing = pressed["viewing"]
            if viewing["week_number"] == last_week:
                ending.append((viewing["phase"], viewing["phase_label"]))
            if viewing["season_revealed"]:
                break
            ballots += viewing["phase"] == "finale"
            oracle.check(every_get(client, db_path, season_id), timeline_of(db_path, season_id).position)
        assert client.get(f"/api/seasons/{season_id}").json()["season"]["status"] == "complete"
        assert press(client, season_id, "next-event").status_code == 409
    assert ballots == 7  # Each juror is a beat of their own, before the winner.
    assert list(dict.fromkeys(ending)) == [
        ("hoh", "Final Head of Household"),
        ("nominations", "Final Nominations"),
        ("eviction", "Final Eviction"),
        ("finale", "Finale"),
        ("complete", "Season Complete"),
    ]


def test_responses_do_not_depend_on_what_is_already_simulated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same position reads the same in a finished season and in one played as it is watched."""
    lazy = tmp_path / "lazy.db"
    season_id = new_season(lazy, 9, 21)
    ahead = copy_database(lazy, tmp_path / "ahead.db")
    simulate(ahead, season_id)
    reset_season_template_state(season_id)

    compared = 0
    viewing: dict[str, Any] = {}
    with app_client(lazy) as client:
        while not viewing.get("season_revealed"):
            seen: list[Any] = []
            for db_path in (lazy, ahead):
                monkeypatch.setenv("DATABASE_PATH", str(db_path))
                pressed = press(client, season_id, "next-event")
                paths = every_get(client, lazy, season_id)
                seen.append((pressed.status_code, without_clock(pressed.json()), without_clock(paths)))
            assert seen[0][:2] == seen[1][:2]
            viewing = seen[0][1]["viewing"]
            for path, payload in seen[0][2].items():
                assert payload == seen[1][2][path], (path, viewing)
            compared += 1
    assert compared > 40


@pytest.mark.parametrize("seed", [3, 77])
def test_replaying_a_week_reproduces_its_saved_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seed: int) -> None:
    """Starting a week earlier and replaying facts must land on the state the engine saved."""
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 14, seed)
    simulate(db_path, season_id)
    real = Timeline.last_complete_week.fget
    assert real is not None
    with closing(get_connection(db_path)) as connection:
        weeks = [row["week_number"] for row in rows(db_path, "SELECT week_number FROM weeks;")]
        for week in weeks:
            saved = load_snapshot_tables(connection, season_id, week)
            assert saved is not None
            connection.execute(
                "INSERT OR REPLACE INTO viewer_cursors (season_id, event_id) VALUES (?, ?);",
                (season_id, saved["last_event_id"]),
            )
            monkeypatch.setattr(Timeline, "last_complete_week", property(lambda self: real(self) - 1))
            tables = SeasonView(connection, season_id).tables
            monkeypatch.undo()
            for name, columns in {
                "relationships": ("id", "personal_affinity", "strategic_assessment", "trust"),
                "houseguests": ("id", "status", "eviction_week", "finish_position"),
                "alliances": ("id", "name", "formation_week", "status", "dissolved_week"),
            }.items():
                assert [[row[key] for key in columns] for row in tables[name]] == [
                    [row[key] for key in columns] for row in saved["tables"][name]
                ], (week, name)
            standing = {row["id"] for row in saved["tables"]["alliances"] if row["status"] == "active"}
            members, saved_members = (
                {
                    (row["alliance_id"], row["houseguest_id"], row["role"], row["joined_week"], row["left_week"])
                    for row in source["alliance_members"]
                    if row["alliance_id"] in standing
                }
                for source in (tables, saved["tables"])
            )
            assert members == saved_members, week


@pytest.mark.parametrize("cast", [12, 14, 18])
@pytest.mark.parametrize("control", CONTROLS)
def test_each_control_alone_reaches_one_winner(tmp_path: Path, cast: int, control: str) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, cast, 100 + cast)
    with app_client(db_path) as client:
        positions = [0]
        for _ in range(1000):
            response = press(client, season_id, control)
            if response.status_code == 409:
                break
            assert response.status_code == 200, response.text
            positions.append(timeline_of(db_path, season_id).position)
        assert "complete" in response.json()["detail"].lower()
        assert positions == sorted(set(positions))
        state = client.get(f"/api/seasons/{season_id}").json()
    assert state["season"]["status"] == "complete"
    assert [hg["finish_position"] for hg in state["houseguests"]].count(1) == 1
    assert len(rows(db_path, "SELECT id FROM events WHERE event_type = 'finale';")) == 1
    assert state["viewing"]["next_step"] == "none"


def test_mixed_controls_never_repeat_or_skip_a_beat(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 14, 9)
    chooser = random.Random(4)
    with app_client(db_path) as client:
        shown: list[int] = []
        revision = 0
        while True:
            control = chooser.choice(CONTROLS[:5])
            response = press(client, season_id, control, expected_revision=revision)
            assert response.status_code == 200, response.text
            revision = response.json()["viewing"]["revision"]
            timeline = timeline_of(db_path, season_id)
            story = [beat["event_id"] for beat in client.get(f"/api/seasons/{season_id}/story").json()["beats"]]
            assert story[: len(shown)] == shown  # Nothing already read changes or comes round again.
            assert story == [event.id for event in timeline.revealed if event.is_beat]
            if control == "next-event" and not response.json()["viewing"]["season_revealed"]:
                new_beats = [event for event in timeline.revealed if event.is_beat and event.id not in shown]
                assert len(new_beats) == 1
            shown = story
            if response.json()["viewing"]["season_revealed"]:
                break
        assert shown == [event.id for event in timeline.events if event.is_beat]


def test_next_event_then_next_competition_moves_on(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    with app_client(db_path) as client:
        first = press(client, season_id, "next-event").json()
        second = press(client, season_id, "next-competition").json()
        assert json.loads(first["event"]["data_json"])["comp_type"] == "hoh"
        assert second["competition"]["comp_type"] == "veto"
        assert second["viewing"]["phase"] == "veto_competition"
        assert second["week_detail"]["week"]["evicted_id"] is None
        assert second["week_detail"]["votes"] == []


def test_end_week_finishes_the_current_week_before_playing_another(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    with app_client(db_path) as client:
        press(client, season_id, "next-event")
        finished = press(client, season_id, "end-week").json()
        assert (finished["week"]["week_number"], finished["viewing"]["week_complete"]) == (1, True)
        assert len(rows(db_path, "SELECT id FROM weeks;")) == 1
        skipped = press(client, season_id, "skip-weeks", count=20).json()
        assert [week["week"]["week_number"] for week in skipped["weeks"]] == list(range(2, 11))
        assert skipped["viewing"]["season_revealed"] and skipped["finale"]["winner_id"]


def test_a_restart_resumes_at_the_same_place(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 8)
    with app_client(db_path) as client:
        for _ in range(17):
            press(client, season_id, "next-event")
        before = every_get(client, db_path, season_id)
    with app_client(db_path) as client:
        assert every_get(client, db_path, season_id) == before
        story_length = len(before[f"/api/seasons/{season_id}/story"]["beats"])
        press(client, season_id, "next-event")
        assert len(client.get(f"/api/seasons/{season_id}/story").json()["beats"]) == story_length + 1


@pytest.mark.parametrize("control", CONTROLS)
def test_a_stale_revision_moves_and_simulates_nothing(tmp_path: Path, control: str) -> None:
    """Two tabs, or a double click: the second press carries the revision the first one used."""
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    with app_client(db_path) as client:
        assert press(client, season_id, "end-week", expected_revision=0).status_code == 200
        before = client.get(f"/api/seasons/{season_id}").json()
        events = rows(db_path, "SELECT MAX(id) AS id FROM events;")
        repeat = press(client, season_id, control, expected_revision=0)
        assert repeat.status_code == 409
        assert "moved on" in repeat.json()["detail"]
        assert client.get(f"/api/seasons/{season_id}").json() == before
        assert rows(db_path, "SELECT MAX(id) AS id FROM events;") == events


def test_a_crash_after_simulating_leaves_the_viewer_where_they_were(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    with app_client(db_path) as client:
        press(client, season_id, "skip-weeks", count=9)
        before = client.get(f"/api/seasons/{season_id}/viewing").json()
        press(client, season_id, "end-week")
        assert before["next_step"] == "simulate_week"

        at_finale = client.get(f"/api/seasons/{season_id}").json()
        roster = client.get("/api/roster?page_size=500").json()
        assert at_finale["viewing"]["next_step"] == "finale"

        def crash(*args: object) -> None:
            raise ValueError("power cut")

        monkeypatch.setattr(pacing, "_commit", crash)
        assert press(client, season_id, "next-event").status_code == 409
        monkeypatch.undo()

        # The finale is stored, but nothing says so.
        assert rows(db_path, "SELECT status FROM seasons;") == [{"status": "complete"}]
        assert client.get(f"/api/seasons/{season_id}").json() == at_finale
        assert client.get("/api/roster?page_size=500").json() == roster
        assert client.get("/api/seasons").json()["seasons"][0]["status"] == "active"
        refused = client.post(f"/api/seasons/{season_id}/rewind/3", headers=HEADERS)
        assert refused.status_code == 409 and "complete" not in refused.json()["detail"]

        revealed = press(client, season_id, "next-event").json()["viewing"]
        assert revealed["phase"] in {"finale", "complete"}
    assert len(rows(db_path, "SELECT id FROM events WHERE event_type = 'finale';")) == 1


def test_careers_deaths_and_ages_wait_for_the_finale(tmp_path: Path) -> None:
    """A finished but unwatched season must leave every career exactly as it was."""
    db_path = tmp_path / "season.db"
    first = new_season(db_path, 12, 5)
    with app_client(db_path) as client:
        press(client, first, "end-season")
    second = new_season(db_path, 12, 6)
    simulate(db_path, second, stages=10)
    people = rows(db_path, "SELECT id FROM global_houseguests ORDER BY id;")

    def careers(client: TestClient) -> tuple[Any, list[Any]]:
        listing = client.get("/api/roster?page_size=500").json()
        profiles = [client.get(f"/api/roster/{person['id']}").json() for person in people]
        for item in [*listing["items"], *(profile["global_houseguest"] for profile in profiles)]:
            # Unrecoverable once the season ends, so withheld rather than guessed.
            item.pop("showmance_partner_id"), item.pop("showmance_status")
        for profile in profiles:
            profile["effective_attributes"].pop("empathy", None)
            profile.pop("attributes")
        return listing, profiles

    with app_client(db_path) as client:
        before = careers(client)
        simulate(db_path, second)
        # Add an off-season death, which is rare enough not to rely on.
        with closing(get_connection(db_path)) as connection, connection:
            for person in (people[0]["id"], people[-1]["id"]):
                connection.execute(
                    """
                    UPDATE global_houseguests
                    SET status = 'deceased', deceased_at_season = ?, deceased_at_age = 40 WHERE id = ?;
                    """,
                    (second + 1, person),
                )
        after = careers(client)
        assert after[0] == before[0]
        for old, new in zip(before[1], after[1], strict=True):
            assert new == old
        assert client.get("/api/roster?status=deceased").json()["total"] == 0

        playing = client.post(
            "/api/seasons",
            headers=HEADERS,
            json={"houseguest_count": 12, "config": {"draft": [{"global_houseguest_id": people[-2]["id"]}]}},
        )
        assert playing.status_code == 422 and "Still playing" in playing.json()["detail"]

        press(client, second, "end-season")
        assert client.get("/api/roster?status=deceased").json()["total"] == 2
        assert sum(item["total_wins"] for item in client.get("/api/roster?page_size=500").json()["items"]) == 2


def test_the_archive_waits_for_the_finale(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    simulate(db_path, season_id)
    with app_client(db_path) as client:
        assert client.get("/api/archive").json()["seasons"] == []
        assert client.get(f"/api/archive/{season_id}").status_code == 404


def test_socket_messages_carry_no_outcomes(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    with app_client(db_path) as client, client.websocket_connect(f"/ws/seasons/{season_id}") as socket:
        assert socket.receive_json()["type"] == "simulation_started"
        viewing: dict[str, Any] = {}
        while not viewing.get("season_revealed"):
            viewing = press(client, season_id, "next-ceremony").json()["viewing"]
            started, finished, changed = (socket.receive_json() for _ in range(3))
            assert (started["type"], started["data"]) == (
                "simulation_started", {"season_id": season_id, "mode": "next_ceremony"}
            )
            assert (finished["type"], finished["data"]) == ("simulation_finished", {"season_id": season_id})
            assert (changed["type"], changed["data"]) == ("cursor_changed", {"viewing": viewing})
        # A refused press still tells other tabs that nothing is running any more.
        assert press(client, season_id, "next-event").status_code == 409
        assert [socket.receive_json()["type"] for _ in range(2)] == ["simulation_started", "simulation_finished"]


def test_producer_edits_need_a_caught_up_viewer(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    base = f"/api/seasons/{season_id}/producer"
    guests = [row["id"] for row in rows(db_path, "SELECT id FROM houseguests ORDER BY id;")]
    edit = {"houseguest_id": guests[0], "stat_name": "strength", "new_value": 91, "update_base": True}
    edits = {
        "modify-attribute": edit,
        "trigger-event": {"event_type": "argument", "involved_houseguest_ids": guests[:2]},
        "adjust-probability": {"houseguest_id": guests[1], "magnitude": 5},
        "force-nomination": {"hoh_id": guests[2], "nominee_1_id": guests[3], "nominee_2_id": guests[4]},
    }
    with app_client(db_path) as client:
        press(client, season_id, "next-event")
        before = rows(db_path, "SELECT * FROM events;"), rows(db_path, "SELECT config_json FROM seasons;")
        for name, body in {**edits, "inject-twist": {"twist_type": "hacker", "target_week": 5}}.items():
            assert client.post(f"{base}/{name}", json=body, headers=HEADERS).status_code == 409, name
        assert before == (rows(db_path, "SELECT * FROM events;"), rows(db_path, "SELECT config_json FROM seasons;"))

        press(client, season_id, "end-week")
        for name in ("modify-attribute", "trigger-event", "adjust-probability"):
            with client.websocket_connect(f"/ws/seasons/{season_id}") as socket:
                socket.receive_json()  # Connection confirmation.
                assert client.post(f"{base}/{name}", json=edits[name], headers=HEADERS).status_code == 200, name
                # Other views learn the new revision, or their next press would be refused as stale.
                changed = socket.receive_json()
            assert changed["type"] == "cursor_changed"
            assert changed["data"]["viewing"] == client.get(f"/api/seasons/{season_id}/viewing").json()
            assert timeline_of(db_path, season_id).at_end
        made_up = {"event_type": "eviction", "involved_houseguest_ids": guests[:1]}
        assert client.post(f"{base}/trigger-event", json=made_up, headers=HEADERS).status_code == 422

        # The edit came after the week's snapshot, yet stays visible while the next week is watched.
        assert press(client, season_id, "next-event").json()["viewing"]["week_number"] == 2
        attributes = client.get(f"/api/seasons/{season_id}/houseguests/{guests[0]}/attributes").json()["attributes"]
        assert attributes["strength"]["base_value"] == 91


def test_rewind_only_reaches_weeks_watched_to_the_end(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    with app_client(db_path) as client, client.websocket_connect(f"/ws/seasons/{season_id}") as socket:
        press(client, season_id, "skip-weeks", count=2)
        week_two = client.get(f"/api/seasons/{season_id}/relationships").json()
        press(client, season_id, "next-event")
        answers = [client.post(f"/api/seasons/{season_id}/rewind/{week}", headers=HEADERS) for week in (3, 4, 99)]
        assert {answer.status_code for answer in answers} == {409}
        assert len({answer.json()["detail"] for answer in answers}) == 1

        rewound = client.post(f"/api/seasons/{season_id}/rewind/2", headers=HEADERS)
        assert rewound.status_code == 200
        viewing = rewound.json()["viewing"]
        assert (viewing["week_number"], viewing["week_complete"], viewing["next_step"]) == (2, True, "simulate_week")
        restored = client.get(f"/api/seasons/{season_id}/relationships").json()
        assert without_clock(restored) == without_clock(week_two)
        messages = [socket.receive_json()]
        while messages[-1]["type"] != "season_rewound":
            messages.append(socket.receive_json())
        assert messages[-1]["data"] == {"season_id": season_id, "week_number": 2, "viewing": viewing}
        assert press(client, season_id, "next-event").json()["viewing"]["week_number"] == 3


def test_rewind_refusals_explain_themselves(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    with app_client(db_path) as client:
        press(client, season_id, "skip-weeks", count=2)
        with closing(get_connection(db_path)) as connection, connection:
            connection.execute("UPDATE snapshots SET format_version = 1 WHERE week_number = 1;")
        old = client.post(f"/api/seasons/{season_id}/rewind/1", headers=HEADERS)
        assert old.status_code == 409 and "older version" in old.json()["detail"]
        press(client, season_id, "end-season")
        finished = client.post(f"/api/seasons/{season_id}/rewind/2", headers=HEADERS)
        assert finished.status_code == 409 and "can't be rewound" in finished.json()["detail"]
        assert client.get(f"/api/seasons/{season_id}/viewing").json()["season_revealed"]


@pytest.mark.parametrize("weeks", [4, 10])
def test_an_old_save_stays_visible_and_can_carry_on(tmp_path: Path, weeks: int) -> None:
    """Old saves have no usable snapshot, so one is taken first, even when only the finale is left."""
    db_path = tmp_path / "season.db"
    season_id = create_legacy_season(db_path, cast=12, seed=5).id
    simulate(db_path, season_id, stages=weeks)
    with closing(get_connection(db_path)) as connection, connection:
        connection.execute("DELETE FROM snapshots;")
        connection.execute("INSERT INTO viewer_cursors (season_id, event_id) SELECT ?, MAX(id) FROM events;", (season_id,))
    with app_client(db_path) as client:
        viewing = client.get(f"/api/seasons/{season_id}/viewing").json()
        assert (viewing["week_number"], viewing["week_complete"]) == (weeks, True)
        assert len(client.get(f"/api/seasons/{season_id}/weeks").json()["weeks"]) == weeks
        moved = press(client, season_id, "next-event").json()["viewing"]
        assert moved["phase"] == ("hoh" if weeks == 4 else "finale")
        assert client.get(f"/api/seasons/{season_id}").status_code == 200


def test_state_is_withheld_when_it_cannot_be_rebuilt(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    base = f"/api/seasons/{season_id}"
    with app_client(db_path) as client:
        press(client, season_id, "next-event")
        with closing(get_connection(db_path)) as connection, connection:
            connection.execute("DELETE FROM snapshots WHERE week_number = 0;")
        for path in ("", "/relationships", "/alliances", "/houseguests"):
            response = client.get(base + path)
            assert response.status_code == 409 and "Finish the week" in response.json()["detail"]
        # Facts that need no snapshot still work, and so does moving on.
        assert client.get(f"{base}/story").status_code == 200
        assert press(client, season_id, "end-week").status_code == 200
        assert client.get(base).status_code == 200


def test_twist_seasons_reveal_whole_weeks(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    with app_client(db_path) as client:
        created = client.post(
            "/api/seasons",
            headers=HEADERS,
            json={
                "houseguest_count": 12,
                "config": {"seed": 5, "twist_schedule": [{"type": "battle_back", "week": 3, "params": {}}]},
            },
        ).json()
        season_id = created["season"]["id"]
        for control in ("next-event", "next-competition", "end-day", "next-ceremony"):
            assert press(client, season_id, control).json()["viewing"]["week_complete"]
        assert press(client, season_id, "end-season").json()["viewing"]["season_revealed"]


def test_lines_written_in_a_later_week_wait_for_it(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, 5)
    simulate(db_path, season_id, stages=2)
    with closing(get_connection(db_path)) as connection, connection:
        change = connection.execute(
            """
            SELECT e.id FROM events e JOIN weeks w ON w.id = e.week_id
            WHERE w.week_number = 1 AND e.event_type = 'relationship_change' ORDER BY e.id LIMIT 1;
            """
        ).fetchone()["id"]
        hoh = connection.execute("SELECT MIN(id) AS id FROM events WHERE event_type = 'competition';").fetchone()["id"]
        week_two = connection.execute("SELECT id FROM weeks WHERE week_number = 2;").fetchone()["id"]
        for event_id in (change, hoh):
            connection.execute(
                """
                INSERT INTO narrative_log (event_id, week_id, narrative_type, content, source)
                VALUES (?, ?, 'commentary', 'Looking back from week two.', 'template');
                """,
                (event_id, week_two),
            )
    with app_client(db_path) as client:
        def mentions() -> int:
            assert "Looking back" not in client.get(f"/api/seasons/{season_id}/story").text
            return client.get(f"/api/seasons/{season_id}/narrative").text.count("Looking back")

        press(client, season_id, "end-week")
        assert mentions() == 0
        press(client, season_id, "end-week")
        assert mentions() == 2
