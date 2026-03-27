"""Runtime configuration for the FastAPI backend."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"
load_dotenv(ENV_PATH)

DEFAULT_CORS_ORIGINS = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000,http://127.0.0.1:5173"


@dataclass(frozen=True)
class Settings:
    """Strongly-typed application settings loaded from environment."""

    database_path: str
    anthropic_api_key: str | None
    openai_api_key: str | None
    producer_api_key: str
    log_level: str
    cors_origins: list[str]


def _parse_cors_origins(raw_value: str | None) -> list[str]:
    """Parse a comma-separated CORS_ORIGINS string."""
    raw = raw_value if raw_value is not None else DEFAULT_CORS_ORIGINS
    origins = [entry.strip() for entry in raw.split(",")]
    return [entry for entry in origins if entry]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache app settings from `.env` and process environment."""
    return Settings(
        database_path=os.getenv("DATABASE_PATH", "data/bb_sim.db"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        producer_api_key=os.getenv("PRODUCER_API_KEY", "dev-producer-key"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        cors_origins=_parse_cors_origins(os.getenv("CORS_ORIGINS")),
    )


settings = get_settings()

DATABASE_PATH = settings.database_path
ANTHROPIC_API_KEY = settings.anthropic_api_key
OPENAI_API_KEY = settings.openai_api_key
PRODUCER_API_KEY = settings.producer_api_key
LOG_LEVEL = settings.log_level
CORS_ORIGINS = settings.cors_origins

__all__ = [
    "ANTHROPIC_API_KEY",
    "CORS_ORIGINS",
    "DATABASE_PATH",
    "LOG_LEVEL",
    "OPENAI_API_KEY",
    "PRODUCER_API_KEY",
    "Settings",
    "get_settings",
    "settings",
]
