"""Career data without the results of seasons whose finale is still unwatched.

Finishing a season immediately updates careers, ages everyone by a year, rolls
off-season deaths and settles showmances. All of that is held back here.
"""

from __future__ import annotations

from collections.abc import Collection
import sqlite3
from typing import Any

from backend.app.engine.aging import calculate_age_decline, get_effective_attributes
from backend.app.engine.roster import get_houseguest_history
from backend.app.engine.snapshots import load_snapshot_tables
from backend.app.models.attributes import ATTRIBUTE_CATEGORIES, AttributeCategory, AttributeName

Row = dict[str, Any]


def _id_list(ids: Collection[int]) -> str:
    return ", ".join(str(int(value)) for value in sorted(ids))


def current_season_number(connection: sqlite3.Connection, hidden: Collection[int]) -> int:
    """Return the universe season used for ages, treating hidden seasons as still running."""
    unfinished = "status IN ('setup', 'active')" + (f" OR id IN ({_id_list(hidden)})" if hidden else "")
    row = connection.execute(
        f"SELECT MAX(CASE WHEN {unfinished} THEN id END) AS running, MAX(id) AS latest FROM seasons;"
    ).fetchone()
    if row["running"] is not None:
        return int(row["running"])
    return int(row["latest"]) + 1 if row["latest"] is not None else 1


def roster_source(connection: sqlite3.Connection, hidden: Collection[int]) -> str:
    """Return SQL to read global houseguests from, as they were before hidden seasons ended."""
    if not hidden:
        return "global_houseguests"
    hidden_ids = _id_list(hidden)
    # Off-season deaths are stamped with the season after the one that just ended.
    died_after_hidden = f"g.deceased_at_season IN ({_id_list([season_id + 1 for season_id in hidden])})"
    seen = f"FROM season_appearances sa WHERE sa.global_houseguest_id = g.id AND sa.season_id NOT IN ({hidden_ids})"
    playing = (
        "EXISTS (SELECT 1 FROM houseguests h INNER JOIN seasons s ON s.id = h.season_id "
        f"WHERE h.global_houseguest_id = g.id AND (s.status IN ('setup', 'active') OR s.id IN ({hidden_ids})))"
    )
    masked = {
        "status": (
            f"CASE WHEN g.status = 'deceased' AND NOT COALESCE({died_after_hidden}, 0) THEN g.status "
            f"WHEN {playing} THEN 'active_in_season' ELSE 'available' END"
        ),
        "deceased_at_season": f"CASE WHEN {died_after_hidden} THEN NULL ELSE g.deceased_at_season END",
        "deceased_at_age": f"CASE WHEN {died_after_hidden} THEN NULL ELSE g.deceased_at_age END",
        "seasons_played": f"(SELECT COUNT(*) {seen})",
        "best_finish": f"(SELECT MIN(sa.finish_position) {seen})",
        "total_comp_wins": f"(SELECT COALESCE(SUM(sa.comp_wins), 0) {seen})",
        "total_hoh_wins": f"(SELECT COALESCE(SUM(sa.hoh_wins), 0) {seen})",
        "total_veto_wins": f"(SELECT COALESCE(SUM(sa.veto_wins), 0) {seen})",
        "best_season_hoh_wins": f"(SELECT COALESCE(MAX(sa.hoh_wins), 0) {seen})",
        "best_season_veto_wins": f"(SELECT COALESCE(MAX(sa.veto_wins), 0) {seen})",
        "total_days_inside": f"(SELECT COALESCE(SUM(sa.days_inside), 0) {seen})",
        "total_wins": f"(SELECT COUNT(*) {seen} AND sa.was_winner = 1)",
        # The earlier value was overwritten when the season ended, so it cannot be shown.
        "showmance_partner_id": "NULL",
        "showmance_status": "NULL",
    }
    columns = [str(row["name"]) for row in connection.execute("PRAGMA table_info('global_houseguests');")]
    selected = ", ".join(f"{masked.get(column, f'g.{column}')} AS {column}" for column in columns)
    return f"(SELECT {selected} FROM global_houseguests g)"


def roster_profile(connection: sqlite3.Connection, global_id: int, hidden: Collection[int]) -> Row:
    """Return one career profile. Raises ValueError for an unknown id."""
    season_number = current_season_number(connection, hidden)
    profile = get_houseguest_history(global_id, connection=connection, current_season_number=season_number)
    if not hidden:
        return profile
    row = connection.execute(
        f"SELECT * FROM {roster_source(connection, hidden)} WHERE id = ?;", (global_id,)
    ).fetchone()
    profile["global_houseguest"] = dict(row)
    for key in ("season_appearances", "attribute_evolution", "relationship_history", "key_moments"):
        profile[key] = [entry for entry in profile[key] if entry["season_id"] not in hidden]
    baseline = _attributes_before(connection, global_id, hidden, season_number)
    profile["attributes"] = [
        {"stat_name": stat, "prime_value": value, "current_base": value} for stat, value in sorted(baseline.items())
    ]
    profile["effective_attributes"] = baseline
    return profile


def _attributes_before(
    connection: sqlite3.Connection, global_id: int, hidden: Collection[int], season_number: int
) -> dict[str, int]:
    """Return attributes without hidden drift; empty when they cannot be recovered."""
    row = connection.execute(
        f"""
        SELECT id, season_id FROM houseguests
        WHERE global_houseguest_id = ? AND season_id IN ({_id_list(hidden)})
        ORDER BY season_id ASC LIMIT 1;
        """,
        (global_id,),
    ).fetchone()
    if row is not None:
        snapshot = load_snapshot_tables(connection, int(row["season_id"]), 0)
        if snapshot is None:
            return {}
        return {
            str(attribute["stat_name"]): int(attribute["base_value"])
            for attribute in snapshot["tables"]["attributes"]
            if attribute["houseguest_id"] == row["id"]
        }
    person = connection.execute("SELECT * FROM global_houseguests WHERE id = ?;", (global_id,)).fetchone()
    primes = {
        AttributeName(str(attribute["stat_name"])): int(attribute["prime_value"])
        for attribute in connection.execute(
            "SELECT stat_name, prime_value FROM global_attributes WHERE global_houseguest_id = ?;", (global_id,)
        )
    }
    declines = calculate_age_decline(person, current_season_number=season_number)
    effective = get_effective_attributes(global_id, connection=connection, current_season_number=season_number)
    # Physical scores are stored already aged by the hidden season's extra year.
    effective |= {
        stat.value: max(1, min(100, prime - int(declines[stat])))
        for stat, prime in primes.items()
        if ATTRIBUTE_CATEGORIES[stat] == AttributeCategory.PHYSICAL
    }
    # Losing a partner raises empathy. Leaving it out for everyone keeps an off-season death quiet.
    effective.pop(AttributeName.EMPATHY.value, None)
    return effective


__all__ = ["current_season_number", "roster_profile", "roster_source"]
