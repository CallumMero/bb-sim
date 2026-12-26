"""Event-to-emotion mapping helpers for narrative flavoring."""

from __future__ import annotations

from typing import Any

from backend.app.engine.narrative_facts import count_votes
from backend.app.models.event import Event, EventType


def _event_type_value(event: Event) -> str:
    """Return normalized event type string."""
    if isinstance(event.event_type, EventType):
        return event.event_type.value
    return str(event.event_type).strip().lower()


def derive_emotional_state(event: Event) -> dict[str, Any]:
    """Build a simple emotional-state snapshot from one event payload."""
    event_type = _event_type_value(event)
    tension = 45.0
    confidence = 50.0
    momentum = 50.0
    tone = "steady"

    if event_type == EventType.COMPETITION.value:
        winner_probability = float(event.data.get("winner_probability") or 0.5)
        # Judge the odds against an even share: 8% is ordinary in a field of 13.
        field_size = len(event.data.get("entries") or []) or 7
        if winner_probability * field_size <= 0.6:
            tension += 20.0
            momentum += 12.0
            tone = "shock"
        elif winner_probability > 0.50:
            confidence += 10.0
            momentum += 6.0
            tone = "control"
        else:
            tension += 8.0
            tone = "competitive"
    elif event_type == EventType.NOMINATION.value:
        tension += 18.0
        confidence -= 8.0
        tone = "anxious"
    elif event_type == EventType.VETO_CEREMONY.value:
        tension += 16.0
        momentum += 4.0 if bool(event.data.get("veto_used", False)) else -3.0
        tone = "volatile"
    elif event_type == EventType.EVICTION.value:
        votes = count_votes(event.data)
        if votes.total > 0:
            if abs(votes.to_evict - votes.to_keep) <= 1 and votes.total > 1:
                tension += 14.0
                tone = "knife_edge"
            else:
                tone = "decisive"
        confidence -= 10.0
    elif event_type in {EventType.ARGUMENT.value, EventType.BONDING.value}:
        subtype = str(event.data.get("event_subtype", event_type)).lower()
        if subtype == "argument":
            tension += 22.0
            confidence -= 6.0
            tone = "hostile"
        elif subtype == "bonding":
            tension -= 8.0
            confidence += 9.0
            tone = "warm"

    tension = max(0.0, min(100.0, tension))
    confidence = max(0.0, min(100.0, confidence))
    momentum = max(0.0, min(100.0, momentum))
    return {
        "emotion_tension": round(tension, 1),
        "emotion_confidence": round(confidence, 1),
        "emotion_momentum": round(momentum, 1),
        "emotion_tone": tone,
    }


__all__ = ["derive_emotional_state"]
