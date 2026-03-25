"""SQLite connection utilities for the Big Brother simulation."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"

load_dotenv(ENV_PATH)


def get_db_path() -> Path:
    """Return the resolved database path from environment configuration.

    Args:
        None

    Returns:
        Path: Absolute path to the SQLite database file.

    Side effects:
        Creates the parent directory when it does not exist.
    """
    configured_path = os.getenv("DATABASE_PATH", "data/bb_sim.db")
    path = Path(configured_path)
    resolved_path = path if path.is_absolute() else (PROJECT_ROOT / path)
    resolved_path = resolved_path.resolve()
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    return resolved_path


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Create a configured SQLite connection.

    Args:
        db_path: Optional explicit path override.

    Returns:
        sqlite3.Connection: Connection with row factory and pragmas configured.

    Side effects:
        Opens a database connection.
    """
    resolved_path = Path(db_path).expanduser().resolve() if db_path else get_db_path()
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(resolved_path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON;")
    connection.execute("PRAGMA journal_mode = WAL;")
    return connection


@contextmanager
def transaction(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a managed database connection with commit/rollback behavior.

    Args:
        db_path: Optional explicit database path override.

    Returns:
        Iterator[sqlite3.Connection]: Context-managed SQLite connection.

    Side effects:
        Commits on success, rolls back on failure, and always closes connection.
    """
    connection = get_connection(db_path=db_path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
