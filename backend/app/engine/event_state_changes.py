"""State-change and ripple extraction for rule-based narrative templates."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class StateChange:
    """One declarative state-change directive from a template."""

    change_type: str
    target: str
    magnitude: float
    scope: str | None = None


def extract_state_changes(template: Mapping[str, Any]) -> list[StateChange]:
    """Parse template `state_changes` into typed records."""
    raw_changes = template.get("state_changes", [])
    if not isinstance(raw_changes, Sequence) or isinstance(raw_changes, (str, bytes)):
        return []

    parsed: list[StateChange] = []
    for raw_change in raw_changes:
        if not isinstance(raw_change, Mapping):
            continue
        change_type = str(raw_change.get("type", "")).strip()
        target = str(raw_change.get("target", raw_change.get("scope", "global"))).strip()
        if not change_type:
            continue
        try:
            magnitude = float(raw_change.get("magnitude", 0.0))
        except (TypeError, ValueError):
            magnitude = 0.0
        scope_raw = raw_change.get("scope")
        scope = str(scope_raw).strip() if scope_raw is not None else None
        parsed.append(
            StateChange(
                change_type=change_type,
                target=target or "global",
                magnitude=magnitude,
                scope=scope if scope else None,
            )
        )
    return parsed


def build_ripple_payload(changes: Sequence[StateChange]) -> dict[str, Any]:
    """Build a lightweight ripple summary payload for callbacks/logging."""
    return {
        "count": len(changes),
        "change_types": [change.change_type for change in changes],
        "max_magnitude": max((abs(change.magnitude) for change in changes), default=0.0),
    }


__all__ = ["StateChange", "build_ripple_payload", "extract_state_changes"]
