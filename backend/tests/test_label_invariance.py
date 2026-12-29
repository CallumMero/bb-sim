"""BAL-08: descriptive labels must survive saves without driving simulations."""

from contextlib import closing
from pathlib import Path

from backend.app.database import get_connection, transaction
from backend.app.engine.aging import get_effective_attributes
from backend.app.engine.season_manager import create_season, restore_snapshot
from backend.app.engine.snapshots import last_event_id, write_snapshot
from backend.app.viewing.cursor import set_cursor
from backend.app.viewing.projection import SeasonView
from backend.tests.season_helpers import copy_save, create_legacy_season, dump_state, play, play_out, rows, value


def test_relabelling_a_saved_cast_preserves_all_gameplay(tmp_path: Path) -> None:
    """Keep the same scores, demographics, starting relationships and seed, including through the jury."""
    control = tmp_path / "control.db"
    create_season({"houseguest_count": 12, "seed": 270126}, db_path=control)
    relabelled = copy_save(control, tmp_path / "relabelled.db")
    guests = rows(control, "SELECT id, global_houseguest_id, archetype FROM houseguests ORDER BY id")
    labels = [guest["archetype"] for guest in guests]
    swapped = labels[1:] + labels[:1]
    assert labels != swapped
    with transaction(db_path=relabelled) as connection:
        for guest, label in zip(guests, swapped, strict=True):
            connection.execute("UPDATE houseguests SET archetype = ? WHERE id = ?", (label, guest["id"]))
            connection.execute(
                "UPDATE global_houseguests SET archetype = ? WHERE id = ?", (label, guest["global_houseguest_id"])
            )

    expected_winner = play_out(control)["winner_id"]
    actual_winner = play_out(relabelled)["winner_id"]
    expected, actual = dump_state(control), dump_state(relabelled)
    assert [row["archetype"] for row in actual["houseguests"]] == swapped
    # dump_state omits prose, snapshots and timestamps. Keep the complete event,
    # relationship, competition, vote, jury and career records for comparison.
    for state in (expected, actual):
        for table in ("houseguests", "global_houseguests"):
            for row in state[table]:
                del row["archetype"]
    assert actual_winner == expected_winner
    assert [table for table in expected if actual[table] != expected[table]] == []


def test_legacy_label_and_scores_survive_reload_draft_and_rewind(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    create_legacy_season(db_path, cast=12, seed=9)
    play_out(db_path)
    veteran_id = value(db_path, "SELECT MIN(id) FROM global_houseguests WHERE status != 'deceased'")
    # A saved label need not correspond to the new classifier's best match.
    with transaction(db_path=db_path) as connection:
        connection.execute("UPDATE global_houseguests SET archetype = 'LEGACY' WHERE id = ?", (veteran_id,))
        connection.execute("UPDATE houseguests SET archetype = 'LEGACY' WHERE global_houseguest_id = ?", (veteran_id,))
    expected = get_effective_attributes(veteran_id, db_path=db_path, current_season_number=2)
    assert len(expected) == 18
    draft = [{"global_houseguest_id": veteran_id}]
    season = create_season({"houseguest_count": 12, "draft": draft, "seed": 42}, db_path=db_path)
    assert season.id == 2

    def check_appearances() -> None:
        appearances = rows(
            db_path, "SELECT id, archetype FROM houseguests WHERE global_houseguest_id = ? ORDER BY season_id", veteran_id
        )
        assert [guest["archetype"] for guest in appearances] == ["LEGACY", "LEGACY"]
        assert value(db_path, "SELECT archetype FROM global_houseguests WHERE id = ?", veteran_id) == "LEGACY"
        attributes = rows(db_path, "SELECT stat_name, base_value FROM attributes WHERE houseguest_id = ?", appearances[1]["id"])
        assert dict(attributes) == expected

    check_appearances()
    play(db_path, 1, season.id)
    restore_snapshot(season.id, 0, db_path=db_path)
    check_appearances()


def test_secondary_match_tracks_viewed_base_scores_and_rewinds(tmp_path: Path) -> None:
    db_path = tmp_path / "drift.db"
    create_season({"houseguest_count": 12, "seed": 1}, db_path=db_path)

    # Give one guest tied starting matches so normal weekly drift can break
    # the tie without relying on a particular nomination or eviction.
    with transaction(db_path=db_path) as conn:
        conn.execute("UPDATE attributes SET base_value = 50, current_value = 50 WHERE houseguest_id = 1")
        write_snapshot(conn, 1, 0)

    def labels() -> dict[int, tuple[str, str]]:
        with closing(get_connection(db_path)) as conn:
            guests = SeasonView(conn, 1).houseguests()
            return {g.id: (g.archetype, g.secondary_archetype) for g in guests}

    def reveal_six_weeks() -> None:
        play(db_path, 6)
        # Simulating ahead must not update a label before the viewer catches up.
        assert labels() == original
        with transaction(db_path=db_path) as conn:
            set_cursor(conn, 1, last_event_id(conn, 1))

    original = labels()
    reveal_six_weeks()
    later = labels()
    assert all(later[i][0] == original[i][0] for i in original)
    assert any(later[i][1] != original[i][1] for i in original)
    restore_snapshot(1, 0, db_path=db_path)
    assert labels() == original
    reveal_six_weeks()
    assert labels() == later
