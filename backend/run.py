"""Backend utility CLI entrypoint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database import get_db_path  # noqa: E402
from backend.app.engine.attributes import get_visible_attributes  # noqa: E402
from backend.app.engine.season_manager import create_season, get_season_state, run_full_season, run_next_week  # noqa: E402
from backend.app.models.houseguest import Houseguest  # noqa: E402
from backend.app.models.season import Season, SeasonStatus  # noqa: E402
from backend.app.database import get_connection  # noqa: E402
from backend.db.migrations import init_database, reset_database  # noqa: E402


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for backend utilities and simulation runner."""
    parser = argparse.ArgumentParser(description="Big Brother simulation CLI.")
    parser.add_argument("--db-path", default=None, help="Optional database path override.")

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init-db", help="Initialize the database schema.")
    subparsers.add_parser("reset-db", help="Reset and rebuild the database schema.")

    new_season_parser = subparsers.add_parser("new-season", help="Create a new season.")
    new_season_parser.add_argument("--count", type=int, default=14, help="Houseguest count.")
    new_season_parser.add_argument("--name", type=str, default="Big Brother Season", help="Season name.")

    run_week_parser = subparsers.add_parser("run-week", help="Run one week for a season.")
    run_week_parser.add_argument("--season-id", type=int, default=None, help="Season id (defaults to latest active).")

    run_season_parser = subparsers.add_parser("run-season", help="Run full season to completion.")
    run_season_parser.add_argument("--season-id", type=int, default=None, help="Season id (defaults to latest active).")

    status_parser = subparsers.add_parser("status", help="Show current season status.")
    status_parser.add_argument("--season-id", type=int, default=None, help="Season id (defaults to latest).")

    show_houseguests_parser = subparsers.add_parser("show-houseguests", help="Show houseguest attributes.")
    show_houseguests_parser.add_argument("--season-id", type=int, default=None, help="Season id (defaults to latest).")
    show_houseguests_parser.add_argument(
        "--mode",
        type=str,
        default="tv_viewer",
        choices=("tv_viewer", "feedster", "production"),
        help="Attribute visibility mode.",
    )

    show_relationships_parser = subparsers.add_parser("show-relationships", help="Show one HG's relationships.")
    show_relationships_parser.add_argument("--season-id", type=int, default=None, help="Season id (defaults to latest).")
    show_relationships_parser.add_argument("--houseguest-id", type=int, required=True, help="Source houseguest id.")

    show_week_parser = subparsers.add_parser("show-week", help="Show one week's full summary.")
    show_week_parser.add_argument("--season-id", type=int, default=None, help="Season id (defaults to latest).")
    show_week_parser.add_argument("--week", type=int, default=None, help="Week number (defaults to latest week).")

    return parser.parse_args()


def _resolve_db_path(db_path_arg: str | None) -> Path:
    """Resolve CLI db path argument or environment default."""
    return Path(db_path_arg).expanduser().resolve() if db_path_arg else get_db_path()


def _latest_season_id(db_path: Path, *, active_only: bool = False) -> int:
    """Return latest season id by created order."""
    connection = get_connection(db_path=db_path)
    try:
        if active_only:
            row = connection.execute(
                "SELECT id FROM seasons WHERE status = 'active' ORDER BY id DESC LIMIT 1;"
            ).fetchone()
        else:
            row = connection.execute("SELECT id FROM seasons ORDER BY id DESC LIMIT 1;").fetchone()
    finally:
        connection.close()
    if row is None:
        raise ValueError("No seasons found in database.")
    return int(row["id"])


def _load_season_model(db_path: Path, season_id: int) -> Season:
    """Load minimal Season model for manager operations."""
    connection = get_connection(db_path=db_path)
    try:
        row = connection.execute("SELECT * FROM seasons WHERE id = ?;", (season_id,)).fetchone()
        if row is None:
            raise ValueError(f"Season id {season_id} not found.")
        config = json.loads(row["config_json"]) if row["config_json"] else {}
        return Season(
            id=int(row["id"]),
            name=str(row["name"]),
            status=SeasonStatus(str(row["status"])),
            houseguest_count=int(row["houseguest_count"]),
            current_week=int(row["current_week"]),
            config=config,
            houseguests=[],
        )
    finally:
        connection.close()


def _print_week_summary(db_path: Path, season_id: int, week_number: int | None = None) -> None:
    """Print a detailed week summary with probabilities, votes, and narrative."""
    connection = get_connection(db_path=db_path)
    try:
        if week_number is None:
            week_row = connection.execute(
                "SELECT * FROM weeks WHERE season_id = ? ORDER BY week_number DESC LIMIT 1;",
                (season_id,),
            ).fetchone()
        else:
            week_row = connection.execute(
                "SELECT * FROM weeks WHERE season_id = ? AND week_number = ? LIMIT 1;",
                (season_id, week_number),
            ).fetchone()
        if week_row is None:
            print("No week data available.")
            return

        houseguest_rows = connection.execute(
            "SELECT id, name FROM houseguests WHERE season_id = ?;",
            (season_id,),
        ).fetchall()
        name_by_id = {int(row["id"]): str(row["name"]) for row in houseguest_rows}
        resolved_week_number = int(week_row["week_number"])
        hoh_id = int(week_row["hoh_id"]) if week_row["hoh_id"] is not None else None
        nominee_1_id = int(week_row["nominee_1_id"]) if week_row["nominee_1_id"] is not None else None
        nominee_2_id = int(week_row["nominee_2_id"]) if week_row["nominee_2_id"] is not None else None
        veto_winner_id = int(week_row["veto_winner_id"]) if week_row["veto_winner_id"] is not None else None
        evicted_id = int(week_row["evicted_id"]) if week_row["evicted_id"] is not None else None

        print(f"Week {resolved_week_number} Summary")
        hoh_name = name_by_id.get(hoh_id, f"HG {hoh_id}") if hoh_id is not None else "N/A"
        print(f"  HoH: {hoh_name}")
        print(
            "  Nominees: "
            f"{name_by_id.get(nominee_1_id, f'HG {nominee_1_id}')} / "
            f"{name_by_id.get(nominee_2_id, f'HG {nominee_2_id}')}"
            if nominee_1_id is not None and nominee_2_id is not None
            else "  Nominees: N/A"
        )
        print(
            f"  Veto Winner: {name_by_id.get(veto_winner_id, f'HG {veto_winner_id}')}"
            if veto_winner_id is not None
            else "  Veto Winner: N/A"
        )
        print(
            f"  Evicted: {name_by_id.get(evicted_id, f'HG {evicted_id}')}"
            if evicted_id is not None
            else "  Evicted: N/A"
        )

        competition_rows = connection.execute(
            "SELECT * FROM competitions WHERE week_id = ? ORDER BY id ASC;",
            (week_row["id"],),
        ).fetchall()
        if competition_rows:
            print("  Competitions:")
            for competition_row in competition_rows:
                winner_id = competition_row["winner_id"]
                winner_label = name_by_id.get(winner_id, f"HG {winner_id}")
                print(
                    f"    - {competition_row['comp_type'].upper()} {competition_row['category']} "
                    f"(winner: {winner_label})"
                )
                entry_rows = connection.execute(
                    """
                    SELECT houseguest_id, probability
                    FROM competition_entries
                    WHERE competition_id = ?
                    ORDER BY probability DESC;
                    """,
                    (competition_row["id"],),
                ).fetchall()
                for entry_row in entry_rows:
                    entry_houseguest_id = entry_row["houseguest_id"]
                    entry_label = name_by_id.get(entry_houseguest_id, f"HG {entry_houseguest_id}")
                    print(
                        f"       {entry_label}: "
                        f"{float(entry_row['probability']) * 100:.1f}%"
                    )

        vote_rows = connection.execute(
            """
            SELECT voter_id, voted_to_evict_id, probability_evict_a, probability_evict_b
            FROM votes
            WHERE week_id = ?
            ORDER BY voter_id ASC;
            """,
            (week_row["id"],),
        ).fetchall()
        if vote_rows:
            print("  Vote Breakdown:")
            for vote_row in vote_rows:
                voter_id = vote_row["voter_id"]
                target_id = vote_row["voted_to_evict_id"]
                voter_label = name_by_id.get(voter_id, f"HG {voter_id}")
                target_label = name_by_id.get(target_id, f"HG {target_id}")
                print(
                    "    - "
                    f"{voter_label} -> "
                    f"{target_label} "
                    f"(A:{float(vote_row['probability_evict_a']) * 100:.1f}% | "
                    f"B:{float(vote_row['probability_evict_b']) * 100:.1f}%)"
                )

        narrative_rows = connection.execute(
            """
            SELECT content
            FROM narrative_log
            WHERE week_id = ?
            ORDER BY id ASC;
            """,
            (week_row["id"],),
        ).fetchall()
        if narrative_rows:
            print("  Narrative:")
            for narrative_row in narrative_rows:
                print(f"    - {narrative_row['content']}")
    finally:
        connection.close()


def _print_status(db_path: Path, season_id: int) -> None:
    """Print top-level season status."""
    connection = get_connection(db_path=db_path)
    try:
        season_row = connection.execute("SELECT * FROM seasons WHERE id = ?;", (season_id,)).fetchone()
        if season_row is None:
            print(f"Season {season_id} not found.")
            return
        remaining = connection.execute(
            "SELECT COUNT(*) AS c FROM houseguests WHERE season_id = ? AND status = 'active';",
            (season_id,),
        ).fetchone()["c"]
        alliance_count = connection.execute(
            "SELECT COUNT(*) AS c FROM alliances WHERE season_id = ? AND status = 'active';",
            (season_id,),
        ).fetchone()["c"]
        print(f"Season {season_id}: {season_row['name']} ({season_row['status']})")
        print(f"  Current week: {season_row['current_week']}")
        print(f"  Remaining houseguests: {remaining}")
        print(f"  Active alliances: {alliance_count}")
    finally:
        connection.close()


def _print_houseguests(db_path: Path, season_id: int, mode: str) -> None:
    """Print houseguest roster with visibility-filtered attributes."""
    state = get_season_state(season_id, db_path=db_path)
    print(f"Houseguests (Season {season_id}, mode={mode}):")
    for houseguest_data in state["houseguests"]:
        houseguest = Houseguest.model_validate(houseguest_data)
        print(f"  {houseguest.id:>2} | {houseguest.name} | {houseguest.archetype} | {houseguest.status.value}")
        visible_attributes = get_visible_attributes(houseguest, viewer_mode=mode)
        attribute_line = ", ".join(
            f"{attribute_name.value}:{visible_attributes[attribute_name].effective_value:.0f}"
            for attribute_name in sorted(visible_attributes.keys(), key=lambda value: value.value)
        )
        print(f"     {attribute_line}")


def _print_relationships(db_path: Path, season_id: int, houseguest_id: int) -> None:
    """Print 3-scale relationships for one source houseguest."""
    connection = get_connection(db_path=db_path)
    try:
        name_row = connection.execute("SELECT name FROM houseguests WHERE id = ?;", (houseguest_id,)).fetchone()
        if name_row is None:
            print(f"Houseguest id {houseguest_id} not found.")
            return
        print(f"Relationships for {name_row['name']} (HG {houseguest_id}):")
        rows = connection.execute(
            """
            SELECT r.houseguest_b_id, h.name, r.personal_affinity, r.strategic_assessment, r.trust
            FROM relationships r
            INNER JOIN houseguests h ON h.id = r.houseguest_b_id
            WHERE r.houseguest_a_id = ? AND r.season_id = ?
            ORDER BY r.houseguest_b_id ASC;
            """,
            (houseguest_id, season_id),
        ).fetchall()
        for row in rows:
            print(
                f"  -> {row['name']} (HG {row['houseguest_b_id']}): "
                f"PA={float(row['personal_affinity']):.1f}, "
                f"SA={float(row['strategic_assessment']):.1f}, "
                f"TR={float(row['trust']):.1f}"
            )
    finally:
        connection.close()


def main() -> None:
    """Run CLI command dispatch."""
    args = _parse_args()
    db_path = _resolve_db_path(args.db_path)

    if args.command == "init-db":
        init_database(str(db_path))
        print(f"Database initialized at {db_path}")
        return
    if args.command == "reset-db":
        reset_database(str(db_path))
        print(f"Database reset at {db_path}")
        return
    if args.command == "new-season":
        try:
            count = int(args.count)
        except (TypeError, ValueError):
            print("Error: --count must be an integer >= 4.", file=sys.stderr)
            sys.exit(1)
        if count < 4:
            print(f"Error: --count must be an integer >= 4 (got {count}).", file=sys.stderr)
            sys.exit(1)
        # Pass rng=None so the engine derives its deterministic RNG from the
        # stored rng_seed instead of an unseeded Random().
        season = create_season(
            {"name": args.name, "houseguest_count": count},
            db_path=db_path,
            rng=None,
        )
        print(f"Created Season {season.id}: {season.name}")
        print("Cast:")
        for houseguest in season.houseguests:
            visible_attributes = get_visible_attributes(houseguest, viewer_mode="tv_viewer")
            attribute_summary = ", ".join(
                f"{attribute_name.value}:{visible_attributes[attribute_name].effective_value:.0f}"
                for attribute_name in sorted(visible_attributes.keys(), key=lambda value: value.value)
            )
            print(f"  {houseguest.id:>2} | {houseguest.name} | {houseguest.archetype} | {attribute_summary}")
        return

    if args.command in {"run-week", "run-season", "status", "show-houseguests", "show-relationships", "show-week"}:
        season_id = args.season_id if getattr(args, "season_id", None) is not None else _latest_season_id(
            db_path, active_only=(args.command in {"run-week", "run-season"})
        )

    if args.command == "run-week":
        season = _load_season_model(db_path, season_id)
        week = run_next_week(season, db_path=db_path, rng=None)
        print(f"Ran Week {week.week_number} for Season {season_id}.")
        _print_week_summary(db_path, season_id, week.week_number)
        return

    if args.command == "run-season":
        season = _load_season_model(db_path, season_id)
        finale_result = run_full_season(season, db_path=db_path, rng=None)
        print(f"Completed Season {season_id}. Winner: HG {finale_result['winner_id']}")
        _print_status(db_path, season_id)
        return

    if args.command == "status":
        _print_status(db_path, season_id)
        return

    if args.command == "show-houseguests":
        _print_houseguests(db_path, season_id, args.mode)
        return

    if args.command == "show-relationships":
        _print_relationships(db_path, season_id, args.houseguest_id)
        return

    if args.command == "show-week":
        _print_week_summary(db_path, season_id, args.week)
        return


class RandomSeed:
    """Shared CLI random strategy."""

    @staticmethod
    def default() -> random.Random:
        return random.Random()


if __name__ == "__main__":
    main()
