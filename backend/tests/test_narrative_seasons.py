"""Whole seasons: narration is true, varied, repeatable and never touches the game."""

from __future__ import annotations

from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
from typing import Any

from fastapi.testclient import TestClient
import pytest

from backend.app.database import get_connection
from backend.app.engine import event_engine, story
from backend.app.engine.event_engine import clear_template_cooldowns, load_event_template_library
from backend.app.engine.season_manager import create_season, restore_snapshot
from backend.app.engine.story import build_story
from backend.app.models.event import EventType
from backend.app.viewing.cursor import set_cursor
from backend.tests.narrative_helpers import StoredSeason
from backend.tests.season_helpers import copy_save, dump_state, play, play_out, rows

SEASON_COUNT = 10


@pytest.fixture(scope="module")
def seasons(tmp_path_factory: pytest.TempPathFactory) -> list[Path]:
    """Ten finished Classic seasons, casts 12 to 18."""
    directory = tmp_path_factory.mktemp("seasons")
    paths = []
    for index in range(SEASON_COUNT):
        path = directory / f"{index}.db"
        create_season({"houseguest_count": 12 + index % 7, "seed": 700 + index}, db_path=path)
        play_out(path)
        paths.append(path)
    return paths


def _story(path: Path, **limits: Any) -> list[dict[str, Any]]:
    with closing(get_connection(path)) as connection:
        return build_story(connection, 1, **{"through_event_id": None, **limits})


def _narration(path: Path) -> list[tuple[Any, ...]]:
    return [
        tuple(row)
        for row in rows(
            path,
            """
            SELECT id, event_id, week_id, houseguest_id, narrative_type, content, template_id, template_category
            FROM narrative_log ORDER BY id;
            """,
        )
    ]


def test_most_lines_are_specific_and_none_leak(seasons: list[Path]) -> None:
    tiers = {t["id"]: t["tier"] for templates in load_event_template_library().values() for t in templates}
    lines = [row for path in seasons for row in rows(path, "SELECT template_id, content FROM narrative_log;")]
    fallback = sum(tiers[row["template_id"]] == "fallback" for row in lines)
    assert fallback / len(lines) < 0.25  # It was 87% before the selection fixes.
    assert len({row["template_id"] for row in lines}) >= 120
    leaks = [row["content"] for row in lines if re.search(r"Unknown|\bHG \d|\bNone\b|[{}]", row["content"])]
    assert leaks == []


def test_unreachable_lines_are_labelled_honestly(seasons: list[Path]) -> None:
    unreachable = {t["id"] for ts in load_event_template_library().values() for t in ts if t["unreachable"]}
    used = {row[0] for path in seasons for row in rows(path, "SELECT DISTINCT template_id FROM narrative_log;")}
    assert unreachable and not unreachable & used


def test_no_line_is_repeated_back_to_back(seasons: list[Path]) -> None:
    for path in seasons:
        spoken = [line[5] for line in _narration(path)]
        assert all(left != right for left, right in zip(spoken, spoken[1:]))


def test_nothing_is_announced_after_its_week(seasons: list[Path]) -> None:
    for path in seasons:
        weeks = [
            row[0]
            for row in rows(
                path,
                """
                SELECT w.week_number FROM narrative_log nl
                JOIN events e ON e.id = nl.event_id JOIN weeks w ON w.id = e.week_id ORDER BY nl.id;
                """,
            )
        ]
        assert weeks == sorted(weeks)


def test_one_social_moment_of_each_kind_per_day(seasons: list[Path]) -> None:
    for path in seasons:
        told = Counter(
            (beat["week_number"], beat["day_number"], beat["kind"])
            for beat in _story(path)
            if beat["kind"] in {"argument", "bonding", "diary_room"}
        )
        assert max(told.values()) == 1


def test_swapping_every_template_leaves_the_game_identical(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def play_season(name: str) -> dict[str, list[dict[str, Any]]]:
        path = tmp_path / name
        create_season({"houseguest_count": 12, "seed": 31}, db_path=path)
        play_out(path)
        return dump_state(path)

    expected = play_season("normal.db")
    bland = {
        category: [
            {
                "id": f"{category}_only", "category": category, "tier": "standard", "priority": 1,
                "cooldown_weeks": 0, "tag_cooldown_weeks": 0, "tags": [], "conditions": {}, "text": "Something happened.",
            }
        ]
        for category in load_event_template_library()
    }  # fmt: skip
    monkeypatch.setattr(event_engine, "_TEMPLATE_CACHE", bland)
    clear_template_cooldowns()
    assert play_season("bland.db") == expected


@pytest.mark.parametrize(("seed", "cast", "week"), [(5, 12, 2), (6, 14, 6), (7, 16, 12)])
def test_narration_after_a_rewind_matches_never_rewinding(tmp_path: Path, seed: int, cast: int, week: int) -> None:
    """Early, jury and final four: the same story is told, line for line, as the same game."""
    control, original = tmp_path / "control.db", tmp_path / "original.db"
    create_season({"houseguest_count": cast, "seed": seed}, db_path=control)
    play(control, cast - 2)
    copy_save(control, original)
    play_out(control)

    # The narrator still remembers the whole season; the save must overrule it.
    restore_snapshot(1, week, db_path=original)
    remembered = _narration(original)
    assert remembered == _narration(control)[: len(remembered)]
    play_out(original)

    assert dump_state(original) == dump_state(control)
    assert _narration(original) == _narration(control)
    assert _story(original) == _story(control)


# -- Story beats ------------------------------------------------------------------------


def test_beats_read_as_sentences_without_raw_keys(seasons: list[Path]) -> None:
    for path in seasons:
        for beat in _story(path):
            words = [beat["title"], beat["summary"]]
            words += [part for detail in beat["details"] for part in (detail["label"], detail["value"])]
            words += [line["text"] for line in beat["narration"]]
            words += [person["role"] for person in beat["participants"]]
            for text in words:
                assert text.strip() and not re.search(r"\w_\w|[{}\[\]]|\bHG \d|\(DR\)|Unknown|None", text), text
            assert beat["summary"].endswith(".") and beat["summary"][0].isupper()
            assert all(line["speaker"] for line in beat["narration"] if line["type"] == "confessional")


def test_a_clipped_story_is_the_start_of_the_full_story(seasons: list[Path]) -> None:
    full = _story(seasons[0])
    for index in range(0, len(full), 7):
        assert _story(seasons[0], through_event_id=full[index]["event_id"]) == full[: index + 1]


def test_final_three_and_finale_beats(seasons: list[Path]) -> None:
    for path in seasons:
        beats = _story(path)
        final_week = [beat for beat in beats if beat["week_number"] == beats[-1]["week_number"]]
        titles = [beat["title"] for beat in final_week if beat["kind"] not in {"argument", "bonding", "diary_room"}]
        ceremony = [title for title in titles if "lliance" not in title]
        assert ceremony == ["Final HoH competition", "Final three block", "Eviction", *["Jury vote"] * 7, "Finale"]
        block = next(beat for beat in final_week if beat["kind"] == "nomination")
        eviction = next(beat for beat in final_week if beat["kind"] == "eviction")
        assert "automatically" in block["summary"] and "nominated" not in block["summary"]
        assert "cast the only vote" in eviction["summary"] and "is in the final two" in eviction["summary"]
        assert [detail["label"] for detail in eviction["details"]] == ["Only vote"]


def test_vote_beats_say_who_voted_and_keep_the_tiebreak_apart(tmp_path: Path) -> None:
    season = StoredSeason(tmp_path)
    season.nomination(1, 1, (2, 3))
    for voter, target in ((4, 2), (5, 3), (1, 2)):
        season.ballot(1, voter, target)
    season.eviction(1, 2, 3, votes=(1, 1), vote_kind="hoh_tiebreak")
    beat = build_story(season.connection, season.season_id, through_event_id=None)[-1]
    assert beat["summary"] == "The house tied 1 to 1. Ana Reyes broke the tie and evicted Ben Cole."
    assert beat["details"] == [
        {"label": "Voted to evict Ben Cole", "value": "Dee Park"},
        {"label": "Voted to evict Cam Drew", "value": "Eli Stone"},
        {"label": "Deciding vote", "value": "Ana Reyes, to evict Ben Cole"},
    ]
    season.connection.close()


def test_beats_survive_old_or_incomplete_events(tmp_path: Path) -> None:
    """Every kind must describe an event that carries no data at all."""
    season = StoredSeason(tmp_path)
    for kind in EventType:
        season.add(kind, 1, {})
    old_tie = {"winner_id": 1, "runner_up_id": 2, "winner_votes": 4, "runner_up_votes": 3, "jury_size": 6}
    season.add(EventType.FINALE, 1, {**old_tie, "jury_tiebreak": {"juror_id": 3, "voted_for_id": 1}}, (1, 2))
    ignored = "The final three are nominated automatically."
    season.nomination(2, 1, (2, 3), automatic=True, round="final_three", ignored_producer_nomination=ignored)
    beats = build_story(season.connection, season.season_id, through_event_id=None)
    assert {beat["kind"] for beat in beats} == set(story._ALWAYS_BEATS)
    assert all(beat["title"] and beat["summary"] for beat in beats)
    assert beats[-2]["summary"].endswith("The jury tied 3 to 3, and a deciding vote went against Ben Cole.")
    assert beats[-1]["details"] == [{"label": "Producer nomination not used", "value": ignored}]
    season.connection.close()


# -- Archive ----------------------------------------------------------------------------


@pytest.fixture
def archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, TestClient]:
    """Two finished seasons in one universe; only the second has been watched."""
    path = tmp_path / "universe.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    for seed in (1, 2):
        create_season({"houseguest_count": 5, "seed": seed}, db_path=path)
        play_out(path, seed)
    with closing(get_connection(path)) as connection:
        set_cursor(connection, 2, connection.execute("SELECT MAX(id) FROM events;").fetchone()[0])
        connection.commit()
    from backend.app.main import app

    return path, TestClient(app)


def test_archive_hides_a_finale_nobody_has_watched(archive: tuple[Path, TestClient]) -> None:
    _, client = archive
    with client:
        assert [season["season_id"] for season in client.get("/api/archive").json()["seasons"]] == [2]
        assert client.get("/api/archive/1").status_code == 404


def test_archive_moments_carry_the_real_week_once_each(archive: tuple[Path, TestClient]) -> None:
    path, client = archive
    with closing(get_connection(path)) as connection:
        first_id = connection.execute("SELECT MIN(id) FROM events WHERE season_id = 2;").fetchone()[0]
        assert connection.execute("SELECT MIN(id) FROM weeks WHERE season_id = 2;").fetchone()[0] > 1
        # Stand-ins for old rows that never had a week.
        connection.execute(
            "UPDATE events SET event_type = 'twist', week_id = NULL WHERE id = ?;", (first_id,)
        )
        last = connection.execute("SELECT id FROM events WHERE season_id = 2 AND event_type = 'eviction';").fetchall()
        connection.execute("UPDATE events SET week_id = NULL WHERE id = ?;", (last[-1][0],))
        connection.commit()
    with client:
        summary = client.get("/api/archive").json()["seasons"][0]
        detail = client.get("/api/archive/2").json()
    moments = detail["key_moments"]
    assert summary["key_moment_count"] == len(moments)
    assert len({moment["event_id"] for moment in moments}) == len(moments)
    labels = {moment["event_id"]: moment["week_label"] for moment in moments}
    assert labels[first_id] == "Pre-season" and labels[last[-1][0]] == "Week unknown"
    assert {"Week 1", "Week 2", "Week 3"} <= set(labels.values()) <= {
        "Pre-season", "Week unknown", "Week 1", "Week 2", "Week 3",
    }  # fmt: skip
    assert "relationship_change" not in json.dumps(moments)
