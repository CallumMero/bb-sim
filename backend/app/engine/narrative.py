"""Template narrative generation engine."""

from __future__ import annotations

from pathlib import Path
from random import Random
import json
import logging
import re
import sqlite3
from typing import Any, Mapping

from backend.app.engine.event_engine import generate_diary_confessional, generate_event_narrative
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest

_TEMPLATE_DIR = Path(__file__).resolve().parents[3] / "data" / "templates"
_TEMPLATE_FILES: dict[str, str] = {
    "competition": "competition.json",
    "nomination": "nomination.json",
    "eviction": "eviction.json",
    "diary_room": "diary_room.json",
    "social": "social.json",
}
_PLACEHOLDER_PATTERN = re.compile(r"{([^{}]+)}")
_TEMPLATE_CACHE: dict[str, list[dict[str, Any]]] | None = None
logger = logging.getLogger(__name__)


def load_templates(template_dir: Path | None = None) -> dict[str, list[dict[str, Any]]]:
    """Load all narrative template JSON files."""
    global _TEMPLATE_CACHE  # noqa: PLW0603
    resolved_template_dir = template_dir or _TEMPLATE_DIR
    templates: dict[str, list[dict[str, Any]]] = {}
    for key, file_name in _TEMPLATE_FILES.items():
        file_path = resolved_template_dir / file_name
        templates[key] = json.loads(file_path.read_text(encoding="utf-8"))
    _TEMPLATE_CACHE = templates
    return templates


def _get_templates() -> dict[str, list[dict[str, Any]]]:
    """Return template cache, loading on first call."""
    if _TEMPLATE_CACHE is None:
        return load_templates()
    return _TEMPLATE_CACHE


def _resolve_template_key(event_type: str) -> str:
    """Map event_type to template group key."""
    normalized = event_type.strip().lower()
    if normalized in {"competition"}:
        return "competition"
    if normalized in {"nomination"}:
        return "nomination"
    if normalized in {"eviction"}:
        return "eviction"
    if normalized in {"diary_room"}:
        return "diary_room"
    if normalized in {"argument", "bonding", "social"}:
        return "social"
    return "social"


def select_template(
    event_type: str,
    conditions: Mapping[str, Any],
    *,
    templates: dict[str, list[dict[str, Any]]] | None = None,
    rng: Random,
) -> str:
    """
    Select one best-fit template text for an event type + conditions.
    """
    template_map = templates or _get_templates()
    key = _resolve_template_key(event_type)
    candidates = template_map.get(key, [])
    if not candidates:
        raise ValueError(f"No templates found for key '{key}'.")

    exact_matches: list[str] = []
    generic_matches: list[str] = []
    for candidate in candidates:
        candidate_conditions = dict(candidate.get("conditions", {}))
        text = str(candidate.get("text", "")).strip()
        if not text:
            continue
        if not candidate_conditions:
            generic_matches.append(text)
            continue
        if all(conditions.get(condition_key) == condition_value for condition_key, condition_value in candidate_conditions.items()):
            exact_matches.append(text)

    pool = exact_matches or generic_matches
    if not pool:
        raise ValueError(f"No template fits this '{key}' event.")
    return rng.choice(pool)


def render_template(template: str, variables: Mapping[str, Any]) -> str:
    """Render `{variable}` placeholders with provided values."""
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in variables:
            return match.group(0)
        return str(variables[key])

    return _PLACEHOLDER_PATTERN.sub(_replace, template)


def _insert_narrative_log(
    *,
    connection: sqlite3.Connection,
    event_id: int | None,
    week_id: int | None,
    houseguest_id: int | None,
    narrative_type: str,
    content: str,
    source: str = "template",
) -> int:
    """Insert one narrative row and return id."""
    cursor = connection.execute(
        """
        INSERT INTO narrative_log (event_id, week_id, houseguest_id, narrative_type, content, source)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (event_id, week_id, houseguest_id, narrative_type, content, source),
    )
    return int(cursor.lastrowid)


def _houseguest_name(houseguest_lookup: Mapping[int, Houseguest] | None, houseguest_id: int | None) -> str:
    """Return houseguest display name from lookup when available."""
    if houseguest_id is None:
        return "Unknown"
    if houseguest_lookup is None or houseguest_id not in houseguest_lookup:
        return f"HG {houseguest_id}"
    return houseguest_lookup[houseguest_id].name


def _competition_narrative_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build conditions + variables for competition narrative."""
    winner_probability = float(event.data.get("winner_probability", 0.0))
    runner_up_probability = float(event.data.get("runner_up_probability", 0.0))
    winner_probability_pct = round(winner_probability * 100.0, 1)
    runner_up_probability_pct = round(runner_up_probability * 100.0, 1)

    conditions = {
        "is_dominant": winner_probability_pct > 50.0,
        "is_moderate": 25.0 <= winner_probability_pct <= 50.0,
        "is_upset": winner_probability_pct < 15.0,
        "is_close_finish": abs(winner_probability - runner_up_probability) <= 0.05,
    }
    variables = {
        "winner_name": _houseguest_name(houseguest_lookup, event.data.get("winner_id")),
        "winner_prob": winner_probability_pct,
        "comp_type": str(event.data.get("comp_type", "competition")).upper(),
        "category": str(event.data.get("category", "unknown")),
        "runner_up_name": _houseguest_name(houseguest_lookup, event.data.get("runner_up_id")),
        "runner_up_prob": runner_up_probability_pct,
    }
    return conditions, variables


def _nomination_narrative_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build conditions + variables for nomination narrative."""
    nominee_ids = list(event.data.get("nominee_ids", []))
    if not nominee_ids:
        nominee_ids = [event.data.get("nominee_1_id"), event.data.get("nominee_2_id")]
    conditions = {"nomination_style": str(event.data.get("nomination_style", "strategic")).lower()}
    variables = {
        "hoh_name": _houseguest_name(houseguest_lookup, event.data.get("hoh_id")),
        "nominee1_name": _houseguest_name(houseguest_lookup, nominee_ids[0] if len(nominee_ids) > 0 else None),
        "nominee2_name": _houseguest_name(houseguest_lookup, nominee_ids[1] if len(nominee_ids) > 1 else None),
    }
    return conditions, variables


def _eviction_narrative_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build conditions + variables for eviction narrative."""
    tally = event.data.get("vote_tally", {})
    if not isinstance(tally, dict):
        tally = {}
    evicted_id = int(event.data.get("evicted_id")) if event.data.get("evicted_id") is not None else None
    vote_count_for = int(tally.get(str(evicted_id), tally.get(evicted_id, 0))) if evicted_id is not None else 0
    total_voters = int(sum(int(value) for value in tally.values())) if tally else 0
    vote_count_against = max(0, total_voters - vote_count_for)

    vote_style = "close"
    if event.data.get("blindside", False):
        vote_style = "blindside"
    elif total_voters > 0 and vote_count_against == 0:
        vote_style = "unanimous"
    elif vote_count_for - vote_count_against >= 3:
        vote_style = "landslide"
    elif abs(vote_count_for - vote_count_against) <= 1:
        vote_style = "close"

    conditions = {"vote_style": vote_style}
    variables = {
        "evicted_name": _houseguest_name(houseguest_lookup, evicted_id),
        "vote_count_for": vote_count_for,
        "vote_count_against": vote_count_against,
        "total_voters": total_voters,
    }
    return conditions, variables


def _social_narrative_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build conditions + variables for social narratives."""
    event_subtype = str(event.data.get("event_subtype", "")).lower()
    if not event_subtype:
        if event.event_type == EventType.ARGUMENT:
            event_subtype = "argument"
        elif event.event_type == EventType.BONDING:
            event_subtype = "bonding"
        else:
            event_subtype = "neutral_chat"

    involved = event.involved_houseguests
    conditions = {"event_subtype": event_subtype}
    variables = {
        "name_a": _houseguest_name(houseguest_lookup, involved[0] if len(involved) > 0 else None),
        "name_b": _houseguest_name(houseguest_lookup, involved[1] if len(involved) > 1 else None),
    }
    return conditions, variables


def generate_narrative(
    event: Event,
    *,
    houseguest_lookup: Mapping[int, Houseguest] | None = None,
    templates: dict[str, list[dict[str, Any]]] | None = None,
    connection: sqlite3.Connection | None = None,
    rng: Random,
) -> str:
    """
    Generate and optionally persist one narrative line for an event.
    """
    try:
        return generate_event_narrative(
            event,
            houseguest_lookup=houseguest_lookup,
            connection=connection,
            rng=rng,
            persist=True,
        ).text
    except ValueError as error:
        # Graceful compatibility fallback while templates transition from data/templates -> data/events.
        logger.debug("event_narrative_fallback_to_legacy_templates", extra={"context": {"error": str(error)}})

    event_type = event.event_type.value if isinstance(event.event_type, EventType) else str(event.event_type)

    if event_type == EventType.COMPETITION.value:
        conditions, variables = _competition_narrative_context(event, houseguest_lookup)
    elif event_type == EventType.NOMINATION.value:
        conditions, variables = _nomination_narrative_context(event, houseguest_lookup)
    elif event_type == EventType.EVICTION.value:
        conditions, variables = _eviction_narrative_context(event, houseguest_lookup)
    else:
        conditions, variables = _social_narrative_context(event, houseguest_lookup)

    template = select_template(event_type, conditions, templates=templates, rng=rng)
    text = render_template(template, variables)

    if connection is not None:
        _insert_narrative_log(
            connection=connection,
            event_id=event.id,
            week_id=event.week_id,
            houseguest_id=None,
            narrative_type="commentary",
            content=text,
            source="template",
        )
    return text


def generate_confessional(
    houseguest: Houseguest,
    event: Event,
    *,
    houseguest_lookup: Mapping[int, Houseguest] | None = None,
    templates: dict[str, list[dict[str, Any]]] | None = None,
    connection: sqlite3.Connection | None = None,
    rng: Random,
) -> str:
    """
    Generate and optionally persist one archetype-specific diary room confessional.
    """
    try:
        return generate_diary_confessional(
            houseguest,
            event,
            houseguest_lookup=houseguest_lookup,
            connection=connection,
            rng=rng,
            persist=True,
        ).text
    except ValueError as error:
        # Graceful compatibility fallback while templates transition from data/templates -> data/events.
        logger.debug("confessional_fallback_to_legacy_templates", extra={"context": {"error": str(error)}})

    template_text = select_template(
        event_type="diary_room",
        conditions={"archetype": houseguest.archetype.upper()},
        templates=templates or _get_templates(),
        rng=rng,
    )
    confessional = render_template(
        template_text,
        {
            "name": houseguest.name,
            "archetype": houseguest.archetype,
            "event_desc": event.description,
        },
    )

    if connection is not None:
        _insert_narrative_log(
            connection=connection,
            event_id=event.id,
            week_id=event.week_id,
            houseguest_id=houseguest.id,
            narrative_type="confessional",
            content=confessional,
            source="template",
        )
    return confessional


__all__ = [
    "generate_confessional",
    "generate_narrative",
    "load_templates",
    "render_template",
    "select_template",
]
