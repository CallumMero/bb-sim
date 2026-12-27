"""The Classic season contract (SCOPE-02), and legacy saves keeping their own rules."""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import random
import sqlite3

import pytest

from backend.app.database import get_connection
from backend.app.engine import weekly_loop
from backend.app.engine.season_manager import InvalidJuryError, advance_season, create_season
from backend.app.engine.voting import calculate_vote_probability, run_eviction_vote, run_sole_hoh_vote
from backend.app.generation.generator import generate_cast
from backend.app.models.houseguest import HouseguestStatus
from backend.tests.season_helpers import create_legacy_season, load_season, play, play_out, rows, value


@pytest.mark.parametrize("cast", range(12, 19))
def test_every_cast_size_follows_the_classic_format(tmp_path: Path, cast: int) -> None:
    db_path = tmp_path / "season.db"
    create_season({"houseguest_count": cast, "seed": 1000 + cast}, db_path=db_path)
    finale = play_out(db_path)
    last = cast - 2

    assert value(db_path, "SELECT COUNT(*) FROM weeks;") == last
    jurors = rows(db_path, "SELECT id, finish_position FROM houseguests WHERE status = 'jury' ORDER BY 2;")
    assert [juror["finish_position"] for juror in jurors] == list(range(3, 10))
    ballots = rows(db_path, "SELECT juror_id, voted_for_id FROM jury_votes;")
    assert {ballot["juror_id"] for ballot in ballots} == {juror["id"] for juror in jurors}
    assert finale["jury_tie_break"] is None
    assert max(finale["jury_tally"].values()) >= 4

    # One HoH open to all three, no veto, one ballot by the HoH.
    week = rows(db_path, "SELECT * FROM weeks WHERE week_number = ?;", last)[0]
    comps = rows(db_path, "SELECT * FROM competitions WHERE week_id = ?;", week["id"])
    assert [(comp["comp_type"], comp["category"]) for comp in comps] == [("hoh", "endurance_mental")]
    entrants = {
        row["houseguest_id"]
        for row in rows(db_path, "SELECT houseguest_id FROM competition_entries WHERE competition_id = ?;", comps[0]["id"])
    }
    assert entrants == {week["hoh_id"], week["nominee_1_id"], week["nominee_2_id"]} and len(entrants) == 3
    assert value(db_path, "SELECT hoh_id FROM weeks WHERE week_number = ?;", last - 1) in entrants
    assert week["veto_winner_id"] is None and not week["veto_used"]
    votes = rows(db_path, "SELECT * FROM votes WHERE week_id = ?;", week["id"])
    assert [(vote["voter_id"], vote["voted_to_evict_id"]) for vote in votes] == [(week["hoh_id"], week["evicted_id"])]

    facts = {
        row["event_type"]: json.loads(row["data_json"])
        for row in rows(
            db_path,
            "SELECT * FROM events WHERE week_id = ? AND event_type IN ('competition', 'nomination', 'eviction');",
            week["id"],
        )
    }
    assert {data["round"] for data in facts.values()} == {"final_three"} and len(facts) == 3
    assert facts["nomination"]["automatic"] is True
    assert facts["eviction"]["vote_kind"] == "sole_hoh_vote" and not facts["eviction"]["tie_breaker_used"]
    blamed = value(
        db_path,
        "SELECT COUNT(*) FROM events WHERE week_id = ? AND json_extract(data_json, '$.reason') = 'nominated_by_hoh';",
        week["id"],
    )
    assert blamed == 0
    # The outgoing HoH sits out every ordinary round but not this one.
    for row in rows(db_path, "SELECT * FROM weeks WHERE week_number BETWEEN 2 AND ?;", last - 1):
        previous = value(db_path, "SELECT hoh_id FROM weeks WHERE week_number = ?;", row["week_number"] - 1)
        assert row["hoh_id"] != previous

    # Seven days a week, and career credit to match.
    days = rows(
        db_path,
        "SELECT MAX(day_number) AS d FROM events WHERE event_type != 'finale' AND week_id IS NOT NULL GROUP BY week_id;",
    )
    assert {day["d"] for day in days} == {7}
    assert value(db_path, "SELECT MAX(days_inside) FROM season_appearances;") == last * 7
    assert value(db_path, "SELECT SUM(hoh_wins) FROM season_appearances;") == last
    assert value(db_path, "SELECT SUM(veto_wins) FROM season_appearances;") == last - 1


def test_outgoing_hoh_can_win_the_final_hoh(tmp_path: Path) -> None:
    """Whoever is HoH at final four and survives must be among the three competitors."""
    for seed in range(6):
        db_path = tmp_path / f"{seed}.db"
        create_season({"houseguest_count": 6, "seed": seed}, db_path=db_path)
        play(db_path, 4)
        outgoing = value(db_path, "SELECT hoh_id FROM weeks WHERE week_number = 3;")
        final_comp = value(db_path, "SELECT MAX(id) FROM competitions;")
        entrants = {
            row[0]
            for row in rows(db_path, "SELECT houseguest_id FROM competition_entries WHERE competition_id = ?;", final_comp)
        }
        assert outgoing in entrants  # An HoH cannot be evicted, so is always still here.


def test_final_events_reveal_each_ballot_before_the_winner(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    create_season({"houseguest_count": 12, "seed": 4}, db_path=db_path)
    finale = play_out(db_path)
    ending = rows(db_path, "SELECT * FROM events ORDER BY id DESC LIMIT 8;")[::-1]
    assert [event["event_type"] for event in ending] == ["jury_vote"] * 7 + ["finale"]
    ballots = [json.loads(event["data_json"]) for event in ending[:-1]]
    places = [value(db_path, "SELECT finish_position FROM houseguests WHERE id = ?;", b["juror_id"]) for b in ballots]
    assert places == [9, 8, 7, 6, 5, 4, 3]
    assert sum(b["voted_for_id"] == finale["winner_id"] for b in ballots) == finale["jury_tally"][finale["winner_id"]]


def test_final_four_never_leaves_an_illegal_block(tmp_path: Path) -> None:
    """All four play veto. If the only free player wins it, no save is possible."""
    unavailable = 0
    for seed in range(30):
        db_path = tmp_path / f"{seed}.db"
        create_season({"houseguest_count": 4, "seed": seed}, db_path=db_path)
        play(db_path, 1)
        week = rows(db_path, "SELECT * FROM weeks;")[0]
        data = json.loads(value(db_path, "SELECT data_json FROM events WHERE event_type = 'veto_ceremony';"))
        original = set(
            json.loads(value(db_path, "SELECT data_json FROM events WHERE event_type = 'nomination';"))["nominee_ids"]
        )
        outsider_won = week["veto_winner_id"] not in original | {week["hoh_id"]}
        assert data["veto_available"] is not outsider_won
        if outsider_won:
            unavailable += 1
            assert not data["veto_used"] and data["replacement_id"] is None
        block = {week["nominee_1_id"], week["nominee_2_id"]}
        assert len(block) == 2 and week["hoh_id"] not in block
        # A nominee who wins may save the other one, but is never the replacement.
        assert data["replacement_id"] is None or data["replacement_id"] != week["veto_winner_id"]
        if data["self_save"]:
            assert data["veto_used"] and week["veto_winner_id"] in original
        assert value(db_path, "SELECT COUNT(*) FROM votes;") == 1
        assert week["evicted_id"] in block
    assert unavailable  # The interesting case really happened.


def test_unavailable_veto_does_not_consume_a_roll(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def must_not_run(**_: object) -> tuple[float, float, float]:
        raise AssertionError("a save was considered with no legal replacement")

    for seed in range(30):
        db_path = tmp_path / f"{seed}.db"
        season = create_season({"houseguest_count": 4, "seed": seed}, db_path=db_path)
        advance_season(season, db_path=db_path)
        data = json.loads(value(db_path, "SELECT data_json FROM events WHERE event_type = 'veto_ceremony';"))
        if not data["veto_available"]:
            replay = tmp_path / "replay.db"
            season = create_season({"houseguest_count": 4, "seed": seed}, db_path=replay)
            monkeypatch.setattr(weekly_loop, "calculate_veto_decision_probability", must_not_run)
            advance_season(season, db_path=replay)
            return
    raise AssertionError("no seed produced the case")


@pytest.fixture
def ballot_setup(tmp_path: Path):
    """Three houseguests and a connection where ballots can be stored repeatedly."""
    db_path = tmp_path / "votes.db"
    season = create_season({"houseguest_count": 4, "seed": 9}, db_path=db_path)
    cast = generate_cast(season_id=season.id, count=3, rng=random.Random(3), db_path=db_path)
    with closing(get_connection(db_path)) as connection:
        connection.execute("PRAGMA foreign_keys = OFF;")
        yield connection, cast


def test_hoh_tiebreak_is_a_weighted_draw_only_under_the_new_rules(ballot_setup) -> None:
    connection, (hoh, first, second) = ballot_setup
    probability_first, _ = calculate_vote_probability(hoh, first, second)
    assert 0.1 < probability_first < 0.9 and probability_first != 0.5

    def share(weighted: bool) -> float:
        picks = [
            run_eviction_vote(
                [], first, second, hoh, week_id=1, connection=connection,
                rng=random.Random(seed), weighted_tiebreak=weighted,
            )
            for seed in range(2000)
        ]
        assert all(pick.ordinary_tally == {first.id: 0, second.id: 0} and pick.tie_breaker_used for pick in picks)
        return sum(pick.evicted_id == first.id for pick in picks) / len(picks)

    assert share(True) == pytest.approx(probability_first, abs=0.04)
    assert share(False) in {0.0, 1.0}


def test_sole_vote_follows_the_stated_odds(ballot_setup) -> None:
    connection, (hoh, first, second) = ballot_setup
    probability_first, _ = calculate_vote_probability(hoh, first, second, active_house_size=3)
    evicted_first = 0
    for seed in range(2000):
        connection.execute("DELETE FROM votes;")
        result = run_sole_hoh_vote(hoh, first, second, week_id=1, connection=connection, rng=random.Random(seed))
        evicted_first += result.evicted_id == first.id
        assert result.votes[0].voter_id == hoh.id and not result.tie_breaker_used
    assert evicted_first / 2000 == pytest.approx(probability_first, abs=0.04)


def test_eviction_event_separates_ballots_from_the_tiebreak(tmp_path: Path) -> None:
    seen: set[str] = set()
    for seed in range(5):
        db_path = tmp_path / f"{seed}.db"
        create_season({"houseguest_count": 12, "seed": seed}, db_path=db_path)
        play(db_path, 10)
        for event in rows(db_path, "SELECT * FROM events WHERE event_type = 'eviction';"):
            data = json.loads(event["data_json"])
            ordinary, total = sum(data["ordinary_tally"].values()), sum(data["vote_tally"].values())
            assert ordinary == value(db_path, "SELECT COUNT(*) FROM votes WHERE week_id = ?;", event["week_id"])
            assert total - ordinary == (1 if data["vote_kind"] == "hoh_tiebreak" else 0)
            seen.add(data["vote_kind"])
    assert seen == {"house_vote", "hoh_tiebreak", "sole_hoh_vote"}


def test_alliance_events_have_true_times_and_only_players_in_the_house(tmp_path: Path) -> None:
    checked = 0
    formed_days: set[int] = set()
    # Cover enough alliance events without relying on archetype compatibility bonuses.
    for seed in range(12):
        db_path = tmp_path / f"{seed}.db"
        create_season({"houseguest_count": 14, "seed": seed}, db_path=db_path)
        play_out(db_path)
        left = {row["id"]: row["eviction_week"] or 99 for row in rows(db_path, "SELECT * FROM houseguests;")}
        previous = (0, 0)
        for event in rows(
            db_path, "SELECT e.*, w.week_number FROM events e LEFT JOIN weeks w ON w.id = e.week_id ORDER BY e.id;"
        ):
            assert event["week_number"] is not None
            moment = (event["week_number"], event["day_number"])
            assert moment >= previous, "event ids are chronological"
            previous = moment
            if event["event_type"] not in {"alliance_formed", "alliance_dissolved", "alliance_exposed", "betrayal"}:
                continue
            checked += 1
            if event["event_type"] == "alliance_formed":
                formed_days.add(event["day_number"])
            involved = json.loads(event["involved_houseguests_json"])
            # Nobody evicted in an earlier week can appear.
            assert all(left[houseguest_id] >= event["week_number"] for houseguest_id in involved)
        lingering = value(
            db_path,
            """
            SELECT COUNT(*) FROM alliance_members am
            INNER JOIN alliances a ON a.id = am.alliance_id AND a.status = 'active'
            INNER JOIN houseguests h ON h.id = am.houseguest_id
            WHERE am.left_week IS NULL AND h.status != 'active';
            """,
        )
        assert lingering == 0
    assert checked > 20 and len(formed_days) > 1


def test_malformed_jury_is_reported_not_papered_over(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    create_season({"houseguest_count": 12, "seed": 6}, db_path=db_path)
    play(db_path, 10)
    with closing(get_connection(db_path)) as connection:
        connection.execute("UPDATE houseguests SET status = 'evicted' WHERE finish_position = 9;")
        connection.commit()
    with pytest.raises(InvalidJuryError, match="seven jurors"):
        advance_season(load_season(db_path), db_path=db_path)
    assert value(db_path, "SELECT status FROM seasons;") == "active"
    assert value(db_path, "SELECT COUNT(*) FROM jury_votes;") == 0


def test_legacy_save_keeps_its_eight_jurors_and_final_three_veto(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    create_legacy_season(db_path, cast=12, seed=2)
    play_out(db_path)
    assert value(db_path, "SELECT COUNT(*) FROM houseguests WHERE status = ?;", HouseguestStatus.JURY.value) == 8
    assert value(db_path, "SELECT veto_winner_id FROM weeks ORDER BY week_number DESC;") is not None
    assert "rules_version" not in json.loads(value(db_path, "SELECT config_json FROM seasons;"))


def test_even_jury_tie_shows_the_tied_count_and_the_deciding_ballot(tmp_path: Path) -> None:
    for seed in range(40):
        db_path = tmp_path / f"{seed}.db"
        create_legacy_season(db_path, cast=8, seed=seed)
        finale = play_out(db_path)
        if finale["jury_tie_break"] is None:
            continue
        data = json.loads(value(db_path, "SELECT data_json FROM events WHERE event_type = 'finale';"))
        tie = data["jury_tiebreak"]
        assert len(set(tie["ordinary_tally"].values())) == 1
        assert tie["voted_for_id"] == finale["winner_id"]
        assert value(db_path, "SELECT finish_position FROM houseguests WHERE id = ?;", tie["juror_id"]) == 3
        return
    raise AssertionError("no seed produced a jury tie")


def test_forced_nominations_are_ignored_in_the_final_three_with_a_reason(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    create_season({"houseguest_count": 5, "seed": 1}, db_path=db_path)
    play(db_path, 2)
    active = [row["id"] for row in rows(db_path, "SELECT id FROM houseguests WHERE status = 'active';")]
    with closing(get_connection(db_path)) as connection:
        config = json.loads(connection.execute("SELECT config_json FROM seasons;").fetchone()[0])
        config["forced_nominations"] = {
            "3": {"hoh_id": active[0], "nominee_1_id": active[1], "nominee_2_id": active[2]}
        }
        connection.execute("UPDATE seasons SET config_json = ?;", (json.dumps(config),))
        connection.commit()
    play(db_path, 1)
    data = json.loads(
        value(db_path, "SELECT data_json FROM events WHERE event_type = 'nomination' ORDER BY id DESC;")
    )
    assert data["ignored_producer_nomination"]
    week = rows(db_path, "SELECT * FROM weeks WHERE week_number = 3;")[0]
    assert week["hoh_id"] == value(db_path, "SELECT winner_id FROM competitions WHERE week_id = ?;", week["id"])


def test_votes_table_allows_one_ballot_per_voter(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    create_season({"houseguest_count": 12, "seed": 8}, db_path=db_path)
    play(db_path, 1)
    with closing(get_connection(db_path)) as connection, pytest.raises(sqlite3.IntegrityError):
        connection.execute("INSERT INTO votes SELECT NULL, week_id, voter_id, voted_to_evict_id, 1, 0, 0 FROM votes LIMIT 1;")
