"""Twist registry and factory helpers."""

from __future__ import annotations

from typing import Any

from .base_twist import BaseTwist
from .battle_back import BattleBackTwist
from .double_eviction import DoubleEvictionTwist
from .hacker import HackerTwist
from .pandoras_box import PandorasBoxTwist
from .secret_power import SecretPowerTwist

_TWIST_REGISTRY: dict[str, type[BaseTwist]] = {
    "double_eviction": DoubleEvictionTwist,
    "battle_back": BattleBackTwist,
    "secret_power": SecretPowerTwist,
    "hacker": HackerTwist,
    "pandoras_box": PandorasBoxTwist,
}


def normalize_twist_type(raw_twist_type: str) -> str:
    """Normalize user/config twist names to canonical registry keys."""
    return raw_twist_type.strip().lower().replace(" ", "_")


def create_twist(raw_twist_type: str) -> BaseTwist:
    """Instantiate a twist implementation from the registry."""
    twist_type = normalize_twist_type(raw_twist_type)
    twist_class = _TWIST_REGISTRY.get(twist_type)
    if twist_class is None:
        raise ValueError(f"Unknown twist type: {raw_twist_type}")
    return twist_class()


def get_registered_twists() -> list[str]:
    """Return sorted list of supported twist type keys."""
    return sorted(_TWIST_REGISTRY.keys())


def resolve_twist_schedule_entries(config: dict[str, Any], week_number: int) -> list[dict[str, Any]]:
    """Return schedule entries for one week."""
    schedule = list(config.get("twist_schedule", []))
    resolved: list[dict[str, Any]] = []
    for entry in schedule:
        if int(entry.get("week", -1)) != int(week_number):
            continue
        resolved.append(
            {
                "type": normalize_twist_type(str(entry.get("type", ""))),
                "week": int(entry.get("week", week_number)),
                "params": dict(entry.get("params", {})),
            }
        )
    return resolved


__all__ = [
    "BaseTwist",
    "BattleBackTwist",
    "DoubleEvictionTwist",
    "HackerTwist",
    "PandorasBoxTwist",
    "SecretPowerTwist",
    "create_twist",
    "get_registered_twists",
    "normalize_twist_type",
    "resolve_twist_schedule_entries",
]
