"""Backend utility CLI entrypoint."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.database import get_db_path  # noqa: E402
from backend.db.migrations import init_database, reset_database  # noqa: E402


def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for backend utility commands."""
    parser = argparse.ArgumentParser(description="Big Brother simulation backend utilities.")
    parser.add_argument(
        "command",
        choices=("init-db", "reset-db"),
        help="Database utility command to execute.",
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="Optional database path override. Defaults to DATABASE_PATH from .env.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the backend utility CLI."""
    args = _parse_args()
    db_path = Path(args.db_path).expanduser().resolve() if args.db_path else get_db_path()

    if args.command == "init-db":
        init_database(str(db_path))
        print(f"Database initialized at {db_path}")
        return

    if args.command == "reset-db":
        reset_database(str(db_path))
        print(f"Database reset at {db_path}")
        return


if __name__ == "__main__":
    main()
