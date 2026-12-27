"""The voting history grid: right ballots, right moment, no odds."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.tests.viewing_helpers import app_client, new_season, press, rows, simulate


def test_a_finished_season_matches_the_stored_ballots(tmp_path: Path) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 14, 77)
    simulate(db_path, season_id)
    with app_client(db_path) as client:
        assert press(client, season_id, "end-season").status_code == 200
        response = client.get(f"/api/seasons/{season_id}/voting-history")
    history = response.json()
    assert "probability" not in response.text and "roll" not in response.text

    stored = rows(
        db_path,
        "SELECT w.week_number, v.voter_id, v.voted_to_evict_id FROM votes v JOIN weeks w ON w.id = v.week_id;",
    )
    shown = [{"week_number": week["week_number"], **vote} for week in history["weeks"] for vote in week["votes"]]
    key = lambda row: (row["week_number"], row["voter_id"])  # noqa: E731
    assert sorted(shown, key=key) == sorted(stored, key=key)

    assert [week["week_number"] for week in history["weeks"]] == list(range(1, 13))
    for week in history["weeks"][:-1]:
        voters = {vote["voter_id"] for vote in week["votes"]}
        assert not voters & {week["hoh_id"], *week["nominee_ids"]}
        assert week["evicted_id"] in week["nominee_ids"]
        toward = [vote["voted_to_evict_id"] for vote in week["votes"]].count(week["evicted_id"])
        tied = toward * 2 == len(week["votes"])
        assert week["tiebreak_vote_id"] == (week["evicted_id"] if tied else None)
    final_three = history["weeks"][-1]
    assert [vote["voter_id"] for vote in final_three["votes"]] == [final_three["hoh_id"]]

    ballots = rows(db_path, "SELECT juror_id, voted_for_id FROM jury_votes;")
    by_juror = lambda row: row["juror_id"]  # noqa: E731
    assert sorted(history["jury"]["votes"], key=by_juror) == sorted(ballots, key=by_juror)
    assert len(ballots) == 7
    winner = rows(db_path, "SELECT id FROM houseguests WHERE finish_position = 1;")[0]["id"]
    assert history["jury"]["winner_id"] == winner


@pytest.mark.parametrize("seed", [5, 8])
def test_ballots_and_the_winner_wait_for_the_viewer(tmp_path: Path, seed: int) -> None:
    db_path = tmp_path / "season.db"
    season_id = new_season(db_path, 12, seed)
    simulate(db_path, season_id)
    url = f"/api/seasons/{season_id}/voting-history"
    evicted_before_reveal = 0
    jury_sizes: list[int] = []
    with app_client(db_path) as client:
        assert client.get(url).json() == {"season_id": season_id, "weeks": [], "jury": None}
        for _ in range(500):
            moved = press(client, season_id, "next-event").json()
            history = client.get(url).json()
            phase = moved["viewing"]["phase"]
            latest = history["weeks"][-1]
            if phase in {"hoh", "nominations", "veto_competition", "veto_ceremony"}:
                evicted_before_reveal += 1
                assert latest["votes"] == [] and latest["evicted_id"] is None and latest["tiebreak_vote_id"] is None
            if history["jury"] is not None:
                jury_sizes.append(len(history["jury"]["votes"]))
                assert (history["jury"]["winner_id"] is not None) == moved["viewing"]["season_revealed"]
            if moved["viewing"]["season_revealed"]:
                break
    assert evicted_before_reveal > 0
    assert jury_sizes == [1, 2, 3, 4, 5, 6, 7, 7]
