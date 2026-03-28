"""Condition evaluation helpers for rule-based event templates."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def _as_sequence(value: Any) -> list[Any]:
    """Normalize one value into a list-like sequence."""
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return list(value)
    return [value]


def _evaluate_operator(actual: Any, expected: Any) -> bool:
    """Evaluate one condition expression against an actual context value."""
    if not isinstance(expected, Mapping):
        return actual == expected

    for operator, required in expected.items():
        if operator == "eq" and actual != required:
            return False
        if operator == "neq" and actual == required:
            return False
        if operator == "gt" and not (actual is not None and actual > required):
            return False
        if operator == "gte" and not (actual is not None and actual >= required):
            return False
        if operator == "lt" and not (actual is not None and actual < required):
            return False
        if operator == "lte" and not (actual is not None and actual <= required):
            return False
        if operator == "in" and actual not in _as_sequence(required):
            return False
        if operator == "contains":
            actual_values = _as_sequence(actual)
            required_values = _as_sequence(required)
            if not all(value in actual_values for value in required_values):
                return False
        if operator == "exists":
            should_exist = bool(required)
            exists = actual is not None
            if should_exist != exists:
                return False
    return True


def conditions_match(conditions: Mapping[str, Any], context: Mapping[str, Any]) -> bool:
    """Return True when all template conditions match the event context."""
    for key, expected in conditions.items():
        actual = context.get(key)
        if not _evaluate_operator(actual, expected):
            return False
    return True


__all__ = ["conditions_match"]
