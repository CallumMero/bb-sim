"""Rule-based event engine for narrative selection and rendering."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
from pathlib import Path
from random import Random
import re
import sqlite3
from typing import Any

from backend.app.engine.emotional_state import derive_emotional_state
from backend.app.engine.event_conditions import conditions_match
from backend.app.engine.event_state_changes import StateChange, build_ripple_payload, extract_state_changes
from backend.app.engine.narrative_continuity import build_continuity_context, resolve_continuity_placeholders
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest

_EVENT_TEMPLATE_DIR = Path(__file__).resolve().parents[3] / "data" / "events"
_SCHEMA_PATH = _EVENT_TEMPLATE_DIR / "_schema.json"
_PLACEHOLDER_PATTERN = re.compile(r"{([^{}]+)}")

_TEMPLATE_CACHE: dict[str, list[dict[str, Any]]] | None = None
_COOLDOWN_TRACKER: dict[tuple[int, str], int] = {}
_TAG_COOLDOWN_TRACKER: dict[tuple[int, str], int] = {}
_SEASON_TEMPLATE_USAGE: dict[tuple[int, str], int] = {}
_TIER_RANK = {"fallback": 1, "standard": 2, "specific": 3}
_MANDATORY_CATEGORIES = {"competition", "nomination", "veto_ceremony", "eviction", "social", "diary_room"}
_FRESHNESS_PENALTY_PER_USE = 6.0

# Set once after first validation so we never re-validate on every narrative call.
_LIBRARY_VALIDATED: bool = False

# ---------------------------------------------------------------------------
# Per-category allowlists for condition keys and text-variable names.
# These are derived from the context builders below and the shared continuity/
# emotion keys that are merged into every context dict.  Keep them in sync
# with the _*_context() functions whenever new keys are added.
# ---------------------------------------------------------------------------

_SHARED_CONDITION_KEYS: frozenset[str] = frozenset(
    {
        # continuity keys (from build_continuity_context)
        "continuity_last_evicted_name",
        "continuity_last_hoh_name",
        "continuity_previous_event_type",
        "continuity_current_week_number",
        # emotional-state keys (from derive_emotional_state)
        "emotion_tension",
        "emotion_confidence",
        "emotion_momentum",
        "emotion_tone",
        # Phase-2A: season-phase and house-size signals (computed once in generate_event_narrative)
        "season_phase",
        "house_size",
    }
)

_SHARED_VARIABLE_KEYS: frozenset[str] = frozenset(
    {
        "continuity_last_evicted_name",
        "continuity_last_hoh_name",
        "continuity_previous_event_type",
        "continuity_current_week_number",
        "emotion_tension",
        "emotion_confidence",
        "emotion_momentum",
        "emotion_tone",
        # Phase-2A: season-phase and house-size signals
        "season_phase",
        "house_size",
    }
)

# Per-category condition keys (category-specific only; shared keys are always allowed).
_CATEGORY_CONDITION_KEYS: dict[str, frozenset[str]] = {
    "competition": frozenset(
        {
            "is_dominant",
            "is_moderate",
            "is_upset",
            "is_close_finish",
            # Phase-2A: archetype and threat-level signals for competition
            "winner_archetype",
            "runner_up_archetype",
            "winner_threat_level",
        }
    ),
    "nomination": frozenset(
        {
            "nomination_style",
            # Phase-2A: archetype and threat-level signals for nomination
            "hoh_archetype",
            "nominee1_archetype",
            "nominee2_archetype",
            "hoh_threat_level",
            # Phase-2A: nomination history signals
            "is_repeat_nominee",
            "times_nominated",
        }
    ),
    "eviction": frozenset(
        {
            "vote_style",
            # Phase-2A: archetype and threat-level signals for eviction
            "evicted_archetype",
            "evicted_threat_level",
            # Phase-2A: nomination history signals
            "is_repeat_nominee",
            "times_nominated",
        }
    ),
    "social": frozenset({"event_subtype"}),
    "veto_ceremony": frozenset({"veto_used"}),
    "diary_room": frozenset({"archetype"}),
    # Phase-2B: new categories
    "betrayal": frozenset({"is_blindside"}),
    "alliance": frozenset({"alliance_event"}),
    "twist": frozenset({"twist_type"}),
    "jury_finale": frozenset({"is_unanimous", "jury_size"}),
}

# Per-category variable names allowed in {placeholder} expressions.
_CATEGORY_VARIABLE_KEYS: dict[str, frozenset[str]] = {
    "competition": frozenset(
        {
            "winner_name",
            "runner_up_name",
            "winner_prob",
            "runner_up_prob",
            "comp_type",
            "category",
            # Phase-2A: archetype and threat-level variables for competition
            "winner_archetype",
            "runner_up_archetype",
            "winner_threat_level",
        }
    ),
    "nomination": frozenset(
        {
            "hoh_name",
            "nominee1_name",
            "nominee2_name",
            # Phase-2A: archetype and threat-level variables for nomination
            "hoh_archetype",
            "nominee1_archetype",
            "nominee2_archetype",
            "hoh_threat_level",
            # Phase-2A: nomination history variables
            "is_repeat_nominee",
            "times_nominated",
        }
    ),
    "eviction": frozenset(
        {
            "evicted_name",
            "vote_count_for",
            "vote_count_against",
            "total_voters",
            # Phase-2A: archetype and threat-level variables for eviction
            "evicted_archetype",
            "evicted_threat_level",
            # Phase-2A: nomination history variables
            "is_repeat_nominee",
            "times_nominated",
        }
    ),
    "social": frozenset({"name_a", "name_b"}),
    "veto_ceremony": frozenset({"veto_winner_name", "saved_name", "replacement_name"}),
    "diary_room": frozenset({"archetype", "name", "event_desc"}),
    # Phase-2B: new categories
    "betrayal": frozenset({"betrayer_name", "betrayed_name", "alliance_name", "is_blindside"}),
    "alliance": frozenset({"member1_name", "member2_name", "alliance_name", "alliance_size", "alliance_event"}),
    "twist": frozenset({"twist_type", "twist_label", "affected_name"}),
    "jury_finale": frozenset(
        {"winner_name", "runner_up_name", "winner_votes", "runner_up_votes", "jury_size", "is_unanimous"}
    ),
}


def _allowed_condition_keys(category: str) -> frozenset[str]:
    """Return the full set of legal condition keys for one category."""
    return _CATEGORY_CONDITION_KEYS.get(category, frozenset()) | _SHARED_CONDITION_KEYS


def _allowed_variable_keys(category: str) -> frozenset[str]:
    """Return the full set of legal text-variable names for one category."""
    return _CATEGORY_VARIABLE_KEYS.get(category, frozenset()) | _SHARED_VARIABLE_KEYS


@dataclass(frozen=True)
class EventNarrativeResult:
    """Final narrative line and trace metadata from a render pass."""

    text: str
    template_id: str
    category: str
    tier: str
    state_changes: list[StateChange]
    ripple_payload: dict[str, Any]
    continuity: dict[str, Any]


def _normalize_template(
    template: Mapping[str, Any],
    *,
    category: str,
    source_file: str,
    index: int,
) -> dict[str, Any]:
    """Normalize one raw template payload into the canonical runtime shape."""
    template_id = str(template.get("id", f"{category}_{index + 1}")).strip() or f"{category}_{index + 1}"
    tier = str(template.get("tier", "fallback")).strip().lower()
    if tier not in _TIER_RANK:
        tier = "fallback"

    try:
        priority = int(template.get("priority", 10))
    except (TypeError, ValueError):
        priority = 10
    priority = max(1, priority)

    try:
        cooldown_weeks = int(template.get("cooldown_weeks", 0))
    except (TypeError, ValueError):
        cooldown_weeks = 0
    cooldown_weeks = max(0, cooldown_weeks)
    try:
        tag_cooldown_weeks = int(template.get("tag_cooldown_weeks", 0))
    except (TypeError, ValueError):
        tag_cooldown_weeks = 0
    tag_cooldown_weeks = max(0, tag_cooldown_weeks)

    conditions_raw = template.get("conditions", {})
    conditions = dict(conditions_raw) if isinstance(conditions_raw, Mapping) else {}

    tags_raw = template.get("tags", [])
    tags = [str(tag) for tag in tags_raw] if isinstance(tags_raw, Sequence) and not isinstance(tags_raw, (str, bytes)) else []

    continuity_refs_raw = template.get("continuity_refs", [])
    continuity_refs = (
        [str(key) for key in continuity_refs_raw]
        if isinstance(continuity_refs_raw, Sequence) and not isinstance(continuity_refs_raw, (str, bytes))
        else []
    )

    state_changes_raw = template.get("state_changes", [])
    state_changes = (
        list(state_changes_raw)
        if isinstance(state_changes_raw, Sequence) and not isinstance(state_changes_raw, (str, bytes))
        else []
    )

    text = str(template.get("text", "")).strip()
    return {
        "id": template_id,
        "tier": tier,
        "priority": priority,
        "cooldown_weeks": cooldown_weeks,
        "tag_cooldown_weeks": tag_cooldown_weeks,
        "tags": tags,
        "conditions": conditions,
        "continuity_refs": continuity_refs,
        "state_changes": state_changes,
        "text": text,
        "category": category,
        "_source_file": source_file,
    }


def load_event_template_library(
    *,
    template_dir: Path | None = None,
    force_reload: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Load structured v2 event templates from `data/events` folders.

    Validation runs once at first load (or on force_reload) so the hot
    narrative path never re-validates the entire library on every call.
    """
    global _TEMPLATE_CACHE, _LIBRARY_VALIDATED  # noqa: PLW0603
    if _TEMPLATE_CACHE is not None and not force_reload:
        return _TEMPLATE_CACHE

    resolved_dir = template_dir or _EVENT_TEMPLATE_DIR
    library: dict[str, list[dict[str, Any]]] = {}

    if not resolved_dir.exists():
        _TEMPLATE_CACHE = {}
        _LIBRARY_VALIDATED = False
        return _TEMPLATE_CACHE

    for file_path in sorted(resolved_dir.rglob("*.json")):
        if file_path.name.startswith("_"):
            continue
        try:
            payload = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            continue

        if isinstance(payload, Mapping):
            category = str(payload.get("category", file_path.parent.name)).strip().lower()
            templates_raw = payload.get("templates", [])
        elif isinstance(payload, Sequence):
            category = file_path.parent.name.strip().lower()
            templates_raw = payload
        else:
            continue

        if not isinstance(templates_raw, Sequence) or isinstance(templates_raw, (str, bytes)):
            continue

        normalized = [
            _normalize_template(
                template if isinstance(template, Mapping) else {},
                category=category,
                source_file=str(file_path.relative_to(resolved_dir)),
                index=index,
            )
            for index, template in enumerate(templates_raw)
        ]
        library.setdefault(category, []).extend(normalized)

    for category, templates in library.items():
        templates.sort(
            key=lambda candidate: (_TIER_RANK.get(str(candidate.get("tier", "fallback")), 1), int(candidate.get("priority", 1))),
            reverse=True,
        )
        library[category] = templates

    _TEMPLATE_CACHE = library
    # Validate once on (re)load so callers in the hot path never need to.
    _LIBRARY_VALIDATED = False
    errors = validate_event_templates(template_library=library)
    if errors:
        raise ValueError(f"Invalid event template library: {' | '.join(errors)}")
    _LIBRARY_VALIDATED = True
    return library


def _validate_template_shape(category: str, template: Mapping[str, Any], index: int) -> list[str]:
    """Return a list of schema-style validation errors for one template."""
    errors: list[str] = []
    required_fields = ["id", "tier", "priority", "text"]
    for field in required_fields:
        if field not in template:
            errors.append(f"{category}[{index}]: missing required field '{field}'.")

    template_id = str(template.get("id", "")).strip()
    if not template_id:
        errors.append(f"{category}[{index}]: id must be a non-empty string.")

    tier = str(template.get("tier", "")).strip().lower()
    if tier not in _TIER_RANK:
        errors.append(f"{category}[{index}]: tier '{tier}' is invalid.")

    priority = template.get("priority")
    if not isinstance(priority, int) or priority < 1:
        errors.append(f"{category}[{index}]: priority must be an integer >= 1.")

    cooldown_weeks = template.get("cooldown_weeks", 0)
    if not isinstance(cooldown_weeks, int) or cooldown_weeks < 0:
        errors.append(f"{category}[{index}]: cooldown_weeks must be an integer >= 0.")
    tag_cooldown_weeks = template.get("tag_cooldown_weeks", 0)
    if not isinstance(tag_cooldown_weeks, int) or tag_cooldown_weeks < 0:
        errors.append(f"{category}[{index}]: tag_cooldown_weeks must be an integer >= 0.")

    text = str(template.get("text", "")).strip()
    if not text:
        errors.append(f"{category}[{index}]: text must be a non-empty string.")

    conditions = template.get("conditions", {})
    if not isinstance(conditions, Mapping):
        errors.append(f"{category}[{index}]: conditions must be an object.")

    return errors


def _validate_template_allowlists(category: str, template: Mapping[str, Any]) -> list[str]:
    """Check condition keys and text placeholders against per-category allowlists.

    Returns a list of human-readable error strings naming the template id,
    category, and offending key so authors can find and fix the problem fast.
    """
    errors: list[str] = []
    template_id = str(template.get("id", "?")).strip()
    allowed_conds = _allowed_condition_keys(category)
    allowed_vars = _allowed_variable_keys(category)

    conditions = template.get("conditions", {})
    if isinstance(conditions, Mapping):
        for key in conditions:
            if key not in allowed_conds:
                errors.append(
                    f"template '{template_id}' (category '{category}'): "
                    f"unknown condition key '{key}'. "
                    f"Allowed: {sorted(allowed_conds)}"
                )

    text = str(template.get("text", ""))
    for match in _PLACEHOLDER_PATTERN.finditer(text):
        var_name = match.group(1)
        # continuity placeholders use {continuity_*} syntax via resolve_continuity_placeholders,
        # but after resolution they become regular variable keys; treat both styles as allowed.
        if var_name not in allowed_vars:
            errors.append(
                f"template '{template_id}' (category '{category}'): "
                f"unknown text variable '{{{var_name}}}'. "
                f"Allowed: {sorted(allowed_vars)}"
            )

    return errors


def validate_event_templates(
    *,
    template_library: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    schema_path: Path | None = None,
) -> list[str]:
    """Validate loaded templates against the v2 schema contract and per-category allowlists."""
    _ = schema_path or _SCHEMA_PATH  # Kept for future strict schema compilation support.
    library = template_library if template_library is not None else load_event_template_library()
    errors: list[str] = []

    for category, templates in library.items():
        seen_ids: set[str] = set()
        has_fallback = False
        for index, template in enumerate(templates):
            errors.extend(_validate_template_shape(category, template, index))
            errors.extend(_validate_template_allowlists(category, template))
            template_id = str(template.get("id", "")).strip()
            if template_id in seen_ids:
                errors.append(f"{category}[{index}]: duplicate template id '{template_id}'.")
            seen_ids.add(template_id)
            if str(template.get("tier", "")).strip().lower() == "fallback":
                has_fallback = True
        if category in _MANDATORY_CATEGORIES and not has_fallback:
            errors.append(f"{category}: missing required fallback template tier.")

    for mandatory_category in sorted(_MANDATORY_CATEGORIES):
        if mandatory_category not in library:
            errors.append(f"missing required category '{mandatory_category}'.")

    return errors


def _event_type_value(event: Event) -> str:
    """Return normalized event type string."""
    if isinstance(event.event_type, EventType):
        return event.event_type.value
    return str(event.event_type).strip().lower()


def category_for_event(event: Event) -> str:
    """Map event types to narrative category folders."""
    event_type = _event_type_value(event)
    if event_type == EventType.COMPETITION.value:
        return "competition"
    if event_type == EventType.NOMINATION.value:
        return "nomination"
    if event_type == EventType.EVICTION.value:
        return "eviction"
    if event_type == EventType.DIARY_ROOM.value:
        return "social"
    if event_type == EventType.VETO_CEREMONY.value:
        return "veto_ceremony"
    if event_type in {EventType.ARGUMENT.value, EventType.BONDING.value}:
        return "social"
    # Phase-2B: new categories
    if event_type == EventType.BETRAYAL.value:
        return "betrayal"
    if event_type in {EventType.ALLIANCE_FORMED.value, EventType.ALLIANCE_DISSOLVED.value, "alliance_exposed"}:
        return "alliance"
    if event_type == EventType.TWIST.value:
        return "twist"
    if event_type == EventType.FINALE.value:
        return "jury_finale"
    return "social"


def _houseguest_name(houseguest_lookup: Mapping[int, Houseguest] | None, houseguest_id: int | None) -> str:
    """Resolve one houseguest display name for template variables."""
    if houseguest_id is None:
        return "Unknown"
    if houseguest_lookup is None:
        return f"HG {houseguest_id}"
    houseguest = houseguest_lookup.get(houseguest_id)
    return houseguest.name if houseguest is not None else f"HG {houseguest_id}"


def _compute_season_phase(week_number: int, active_count: int) -> str:
    """Derive season phase from week number and active-houseguest count.

    Priority order (checked first-to-last so finale/late/jury override early/mid):
      - week <= 1                         -> premiere
      - active_count <= 3                 -> finale   (very few left, end-game voting)
      - active_count <= 5                 -> late      (approaching F3/F4 territory)
      - active_count <= 9                 -> jury      (jury has begun, mid-double-digit house)
      - week <= 3                         -> early     (opening weeks, house still large)
      - else                              -> mid       (bulk of the season)
    """
    if week_number <= 1:
        return "premiere"
    if active_count <= 3:
        return "finale"
    if active_count <= 5:
        return "late"
    if active_count <= 9:
        return "jury"
    if week_number <= 3:
        return "early"
    return "mid"


def _compute_threat_level(threat_heat: float) -> str:
    """Map a 0-100 threat_heat float to a low/medium/high string.

    Thresholds (based on the THREAT_HEAT_MIN=0 / THREAT_HEAT_MAX=100 scale):
      heat < 33  -> low
      heat < 66  -> medium
      else       -> high
    """
    if threat_heat < 33.0:
        return "low"
    if threat_heat < 66.0:
        return "medium"
    return "high"


def _houseguest_archetype(
    houseguest_lookup: Mapping[int, Houseguest] | None,
    houseguest_id: int | None,
) -> str:
    """Resolve one houseguest archetype (lowercased) for condition/variable use.

    Returns 'unknown' when the houseguest cannot be found so callers never crash.
    """
    if houseguest_id is None or houseguest_lookup is None:
        return "unknown"
    houseguest = houseguest_lookup.get(houseguest_id)
    if houseguest is None:
        return "unknown"
    return houseguest.archetype.lower().strip() or "unknown"


def _houseguest_threat_level(
    houseguest_lookup: Mapping[int, Houseguest] | None,
    houseguest_id: int | None,
) -> str:
    """Resolve threat level for one houseguest from the in-memory lookup.

    Reads threat_heat directly from the Houseguest model (already live in memory
    after weekly heat updates).  Falls back to 'medium' if not resolvable.
    """
    if houseguest_id is None or houseguest_lookup is None:
        return "medium"
    houseguest = houseguest_lookup.get(houseguest_id)
    if houseguest is None:
        return "medium"
    return _compute_threat_level(houseguest.threat_heat)


def _query_active_count(connection: sqlite3.Connection | None, season_id: int) -> int:
    """Return the number of active houseguests for a season via DB query.

    Returns 0 when no connection is available (caller should handle the fallback).
    """
    if connection is None:
        return 0
    row = connection.execute(
        "SELECT COUNT(*) AS cnt FROM houseguests WHERE season_id = ? AND status = 'active';",
        (season_id,),
    ).fetchone()
    if row is None:
        return 0
    return int(row["cnt"] if hasattr(row, "__getitem__") else row[0])


def _query_nomination_history(
    connection: sqlite3.Connection | None,
    houseguest_id: int | None,
    season_id: int,
) -> tuple[bool, int]:
    """Return (is_repeat_nominee, times_nominated) for a houseguest in this season.

    Counts prior nomination events in which this houseguest appears as nominee_1_id
    or nominee_2_id, or is included in nominee_ids JSON array.  Returns (False, 0) if
    the connection is unavailable or houseguest_id is None — callers treat it as no
    prior nominations rather than crashing.
    """
    if connection is None or houseguest_id is None:
        return False, 0
    try:
        # Count events of type 'nomination' where this houseguest was a nominee.
        # The sim stores nominees in event.data; we check the two scalar columns
        # first (nominee_1_id, nominee_2_id) as they are reliable FK-style refs.
        rows = connection.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM events
            WHERE season_id = ?
              AND event_type = 'nomination'
              AND (
                  json_extract(data, '$.nominee_1_id') = ?
                  OR json_extract(data, '$.nominee_2_id') = ?
                  OR EXISTS (
                      SELECT 1
                      FROM json_each(json_extract(data, '$.nominee_ids'))
                      WHERE value = ?
                  )
              );
            """,
            (season_id, houseguest_id, houseguest_id, houseguest_id),
        ).fetchone()
        count = int(rows["cnt"] if hasattr(rows, "__getitem__") else rows[0])
    except Exception:  # noqa: BLE001
        # Swallow any DB/JSON errors: nomination history is best-effort.
        return False, 0
    return count > 1, count


def _competition_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for competition narratives."""
    winner_probability = float(event.data.get("winner_probability", 0.0))
    runner_up_probability = float(event.data.get("runner_up_probability", 0.0))
    winner_pct = round(winner_probability * 100.0, 1)
    runner_up_pct = round(runner_up_probability * 100.0, 1)
    winner_id = event.data.get("winner_id")
    runner_up_id = event.data.get("runner_up_id")
    winner_arch = _houseguest_archetype(houseguest_lookup, winner_id)
    runner_up_arch = _houseguest_archetype(houseguest_lookup, runner_up_id)
    winner_threat = _houseguest_threat_level(houseguest_lookup, winner_id)
    conditions = {
        "is_dominant": winner_pct > 50.0,
        "is_moderate": 25.0 <= winner_pct <= 50.0,
        "is_upset": winner_pct < 15.0,
        "is_close_finish": abs(winner_probability - runner_up_probability) <= 0.05,
        # Phase-2A: archetype and threat-level signals
        "winner_archetype": winner_arch,
        "runner_up_archetype": runner_up_arch,
        "winner_threat_level": winner_threat,
    }
    variables = {
        "winner_name": _houseguest_name(houseguest_lookup, winner_id),
        "runner_up_name": _houseguest_name(houseguest_lookup, runner_up_id),
        "winner_prob": winner_pct,
        "runner_up_prob": runner_up_pct,
        "comp_type": str(event.data.get("comp_type", "competition")).upper(),
        "category": str(event.data.get("category", "unknown")),
        # Phase-2A: archetype and threat-level variables
        "winner_archetype": winner_arch,
        "runner_up_archetype": runner_up_arch,
        "winner_threat_level": winner_threat,
    }
    return conditions, variables


def _nomination_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    connection: sqlite3.Connection | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for nomination narratives."""
    nominee_ids = list(event.data.get("nominee_ids", []))
    if not nominee_ids:
        nominee_ids = [event.data.get("nominee_1_id"), event.data.get("nominee_2_id")]
    hoh_id = event.data.get("hoh_id")
    nom1_id = nominee_ids[0] if len(nominee_ids) > 0 else None
    nom2_id = nominee_ids[1] if len(nominee_ids) > 1 else None
    hoh_arch = _houseguest_archetype(houseguest_lookup, hoh_id)
    nom1_arch = _houseguest_archetype(houseguest_lookup, nom1_id)
    nom2_arch = _houseguest_archetype(houseguest_lookup, nom2_id)
    hoh_threat = _houseguest_threat_level(houseguest_lookup, hoh_id)
    # Phase-2A: nomination history for primary nominee (nominee1)
    is_repeat, times_nom = _query_nomination_history(connection, nom1_id, event.season_id)
    conditions = {
        "nomination_style": str(event.data.get("nomination_style", "strategic")).lower(),
        # Phase-2A: archetype and threat-level signals
        "hoh_archetype": hoh_arch,
        "nominee1_archetype": nom1_arch,
        "nominee2_archetype": nom2_arch,
        "hoh_threat_level": hoh_threat,
        # Phase-2A: nomination history signals
        "is_repeat_nominee": is_repeat,
        "times_nominated": times_nom,
    }
    variables = {
        "hoh_name": _houseguest_name(houseguest_lookup, hoh_id),
        "nominee1_name": _houseguest_name(houseguest_lookup, nom1_id),
        "nominee2_name": _houseguest_name(houseguest_lookup, nom2_id),
        # Phase-2A: archetype and threat-level variables
        "hoh_archetype": hoh_arch,
        "nominee1_archetype": nom1_arch,
        "nominee2_archetype": nom2_arch,
        "hoh_threat_level": hoh_threat,
        # Phase-2A: nomination history variables
        "is_repeat_nominee": is_repeat,
        "times_nominated": times_nom,
    }
    return conditions, variables


def _eviction_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    connection: sqlite3.Connection | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for eviction narratives."""
    tally = event.data.get("vote_tally", {})
    if not isinstance(tally, Mapping):
        tally = {}
    evicted_id_raw = event.data.get("evicted_id")
    evicted_id = int(evicted_id_raw) if evicted_id_raw is not None else None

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

    evicted_arch = _houseguest_archetype(houseguest_lookup, evicted_id)
    evicted_threat = _houseguest_threat_level(houseguest_lookup, evicted_id)
    # Phase-2A: nomination history for the evicted houseguest
    is_repeat, times_nom = _query_nomination_history(connection, evicted_id, event.season_id)
    conditions = {
        "vote_style": vote_style,
        # Phase-2A: archetype and threat-level signals
        "evicted_archetype": evicted_arch,
        "evicted_threat_level": evicted_threat,
        # Phase-2A: nomination history signals
        "is_repeat_nominee": is_repeat,
        "times_nominated": times_nom,
    }
    variables = {
        "evicted_name": _houseguest_name(houseguest_lookup, evicted_id),
        "vote_count_for": vote_count_for,
        "vote_count_against": vote_count_against,
        "total_voters": total_voters,
        # Phase-2A: archetype and threat-level variables
        "evicted_archetype": evicted_arch,
        "evicted_threat_level": evicted_threat,
        # Phase-2A: nomination history variables
        "is_repeat_nominee": is_repeat,
        "times_nominated": times_nom,
    }
    return conditions, variables


def _social_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for social narratives."""
    event_subtype = str(event.data.get("event_subtype", "")).lower()
    if not event_subtype:
        event_type = _event_type_value(event)
        if event_type == EventType.ARGUMENT.value:
            event_subtype = "argument"
        elif event_type == EventType.BONDING.value:
            event_subtype = "bonding"
        else:
            event_subtype = "neutral_chat"

    involved = list(event.involved_houseguests)
    conditions = {"event_subtype": event_subtype}
    variables = {
        "name_a": _houseguest_name(houseguest_lookup, involved[0] if len(involved) > 0 else None),
        "name_b": _houseguest_name(houseguest_lookup, involved[1] if len(involved) > 1 else None),
    }
    return conditions, variables


def _veto_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for veto-ceremony narratives."""
    veto_used = bool(event.data.get("veto_used", False))
    conditions = {"veto_used": veto_used}
    saved_id = event.data.get("saved_id")
    # Self-save: when the veto winner uses it on themselves, saved_id is None by
    # design (no cross-houseguest relationship boost applies). Render the saved
    # name as "themselves" so narration never reads "saving Unknown".
    if veto_used and saved_id is None:
        saved_name = "themselves"
    else:
        saved_name = _houseguest_name(houseguest_lookup, saved_id)
    variables = {
        "veto_winner_name": _houseguest_name(houseguest_lookup, event.data.get("veto_winner_id")),
        "saved_name": saved_name,
        "replacement_name": _houseguest_name(houseguest_lookup, event.data.get("replacement_id")),
    }
    return conditions, variables


_TWIST_LABELS: dict[str, str] = {
    "battle_back": "Battle Back",
    "double_eviction": "Double Eviction",
    "hacker": "Hacker Power",
    "pandoras_box": "Pandora's Box",
    "secret_power": "Secret Power",
}


def _betrayal_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for betrayal narratives."""
    involved = list(event.involved_houseguests)
    betrayer_id = involved[0] if len(involved) > 0 else event.data.get("betrayer_id")
    betrayed_id = involved[1] if len(involved) > 1 else event.data.get("betrayed_id")
    is_blindside = bool(event.data.get("is_blindside", False))
    alliance_name = str(event.data.get("alliance_name", "")) or str(event.data.get("name", ""))
    conditions = {"is_blindside": is_blindside}
    variables = {
        "betrayer_name": _houseguest_name(houseguest_lookup, betrayer_id),
        "betrayed_name": _houseguest_name(houseguest_lookup, betrayed_id),
        "alliance_name": alliance_name or "their alliance",
        "is_blindside": is_blindside,
    }
    return conditions, variables


def _alliance_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for alliance narratives."""
    # _raw_event_type is injected by _emit_dramatic_narrative when alliance_exposed
    # events are reconstructed (since "alliance_exposed" is not in the EventType enum).
    raw_override = str(event.data.get("_raw_event_type", "")).strip()
    event_type = raw_override if raw_override else _event_type_value(event)
    if event_type == EventType.ALLIANCE_FORMED.value:
        alliance_event = "formed"
    elif event_type == EventType.ALLIANCE_DISSOLVED.value:
        alliance_event = "dissolved"
    elif event_type == "alliance_exposed":
        alliance_event = "exposed"
    else:
        alliance_event = "exposed"

    involved = list(event.involved_houseguests)
    member_ids_from_data = list(event.data.get("member_ids", []))
    all_member_ids = member_ids_from_data or involved
    member1_id = all_member_ids[0] if len(all_member_ids) > 0 else None
    member2_id = all_member_ids[1] if len(all_member_ids) > 1 else None
    alliance_size = len(all_member_ids)

    # Try to resolve alliance name from data
    alliance_name = str(event.data.get("alliance_name", ""))
    if not alliance_name:
        # Try to look it up from description: "Alliance formed: <name>"
        desc = event.description or ""
        for prefix in ("Alliance formed: ", "Alliance exposed: ", "Alliance dissolved: "):
            if desc.startswith(prefix):
                alliance_name = desc[len(prefix):]
                break

    conditions = {"alliance_event": alliance_event}
    variables = {
        "member1_name": _houseguest_name(houseguest_lookup, member1_id),
        "member2_name": _houseguest_name(houseguest_lookup, member2_id),
        "alliance_name": alliance_name or "the alliance",
        "alliance_size": alliance_size,
        "alliance_event": alliance_event,
    }
    return conditions, variables


def _twist_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for twist narratives."""
    twist_type = str(event.data.get("twist_type", "unknown"))
    twist_label = _TWIST_LABELS.get(twist_type, twist_type.replace("_", " ").title())
    involved = list(event.involved_houseguests)
    affected_id = (
        event.data.get("winner_id")
        or event.data.get("holder_id")
        or event.data.get("reentered_houseguest_id")
        or (involved[0] if involved else None)
    )
    conditions = {"twist_type": twist_type}
    variables = {
        "twist_type": twist_type,
        "twist_label": twist_label,
        "affected_name": _houseguest_name(houseguest_lookup, affected_id),
    }
    return conditions, variables


def _jury_finale_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for jury_finale narratives."""
    winner_id = event.data.get("winner_id")
    runner_up_id = event.data.get("runner_up_id")
    winner_votes = int(event.data.get("winner_votes", 0))
    runner_up_votes = int(event.data.get("runner_up_votes", 0))
    jury_size = int(event.data.get("jury_size", winner_votes + runner_up_votes))
    is_unanimous = bool(event.data.get("is_unanimous", runner_up_votes == 0))
    conditions = {"is_unanimous": is_unanimous, "jury_size": jury_size}
    variables = {
        "winner_name": _houseguest_name(houseguest_lookup, winner_id),
        "runner_up_name": _houseguest_name(houseguest_lookup, runner_up_id),
        "winner_votes": winner_votes,
        "runner_up_votes": runner_up_votes,
        "jury_size": jury_size,
        "is_unanimous": is_unanimous,
    }
    return conditions, variables


def _event_context(
    event: Event,
    *,
    houseguest_lookup: Mapping[int, Houseguest] | None = None,
    connection: sqlite3.Connection | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build event condition + variable context maps."""
    category = category_for_event(event)
    if category == "competition":
        return _competition_context(event, houseguest_lookup)
    if category == "nomination":
        return _nomination_context(event, houseguest_lookup, connection=connection)
    if category == "eviction":
        return _eviction_context(event, houseguest_lookup, connection=connection)
    if category == "veto_ceremony":
        return _veto_context(event, houseguest_lookup)
    # Phase-2B: new categories
    if category == "betrayal":
        return _betrayal_context(event, houseguest_lookup)
    if category == "alliance":
        return _alliance_context(event, houseguest_lookup)
    if category == "twist":
        return _twist_context(event, houseguest_lookup)
    if category == "jury_finale":
        return _jury_finale_context(event, houseguest_lookup)
    return _social_context(event, houseguest_lookup)


def _resolve_week_number(event: Event, connection: sqlite3.Connection | None) -> int:
    """Resolve current week number for cooldown arithmetic."""
    if connection is None or event.week_id is None:
        return 0
    row = connection.execute("SELECT week_number FROM weeks WHERE id = ?;", (event.week_id,)).fetchone()
    if row is None or row["week_number"] is None:
        return 0
    return int(row["week_number"])


def _is_on_cooldown(*, season_id: int, template_id: str, current_week: int, cooldown_weeks: int) -> bool:
    """Return True when a template is still in cooldown for this season."""
    if cooldown_weeks <= 0 or current_week <= 0:
        return False
    last_used_week = _COOLDOWN_TRACKER.get((season_id, template_id))
    if last_used_week is None:
        return False
    return (current_week - last_used_week) <= cooldown_weeks


def _is_tag_on_cooldown(
    *,
    season_id: int,
    tags: Sequence[str],
    current_week: int,
    tag_cooldown_weeks: int,
) -> bool:
    """Return True when any configured tag is still in cooldown for this season."""
    if tag_cooldown_weeks <= 0 or current_week <= 0 or not tags:
        return False
    for tag in tags:
        last_used_week = _TAG_COOLDOWN_TRACKER.get((season_id, tag))
        if last_used_week is None:
            continue
        if (current_week - last_used_week) <= tag_cooldown_weeks:
            return True
    return False


def _mark_template_used(*, season_id: int, template_id: str, current_week: int, tags: Sequence[str]) -> None:
    """Record template usage for cooldown tracking."""
    if current_week <= 0:
        _SEASON_TEMPLATE_USAGE[(season_id, template_id)] = _SEASON_TEMPLATE_USAGE.get((season_id, template_id), 0) + 1
        return
    _COOLDOWN_TRACKER[(season_id, template_id)] = current_week
    for tag in tags:
        _TAG_COOLDOWN_TRACKER[(season_id, tag)] = current_week
    _SEASON_TEMPLATE_USAGE[(season_id, template_id)] = _SEASON_TEMPLATE_USAGE.get((season_id, template_id), 0) + 1


def _template_score(template: Mapping[str, Any], *, season_id: int) -> float:
    """Compute ranking score for tier + priority with freshness weighting."""
    tier_rank = _TIER_RANK.get(str(template.get("tier", "fallback")), 1)
    priority = int(template.get("priority", 1))
    template_id = str(template.get("id", ""))
    usage_count = _SEASON_TEMPLATE_USAGE.get((season_id, template_id), 0)
    freshness_penalty = float(usage_count) * _FRESHNESS_PENALTY_PER_USE
    return (tier_rank * 100) + float(priority) - freshness_penalty


def _select_template(
    *,
    season_id: int,
    current_week: int,
    templates: Sequence[Mapping[str, Any]],
    context: Mapping[str, Any],
    rng: Random,
) -> Mapping[str, Any]:
    """Select one template by condition match, cooldown, then tier/priority rank."""
    matched = [template for template in templates if conditions_match(dict(template.get("conditions", {})), context)]
    pool = matched or list(templates)
    if not pool:
        raise ValueError("No templates available for selection.")

    cooldown_filtered = [
        template
        for template in pool
        if not _is_on_cooldown(
            season_id=season_id,
            template_id=str(template.get("id", "")),
            current_week=current_week,
            cooldown_weeks=int(template.get("cooldown_weeks", 0)),
        )
        and not _is_tag_on_cooldown(
            season_id=season_id,
            tags=[str(tag) for tag in template.get("tags", [])],
            current_week=current_week,
            tag_cooldown_weeks=int(template.get("tag_cooldown_weeks", 0)),
        )
    ]
    candidate_pool = cooldown_filtered if cooldown_filtered else pool

    max_score = max(_template_score(template, season_id=season_id) for template in candidate_pool)
    best = [template for template in candidate_pool if _template_score(template, season_id=season_id) == max_score]
    selected = rng.choice(best)
    _mark_template_used(
        season_id=season_id,
        template_id=str(selected.get("id", "")),
        current_week=current_week,
        tags=[str(tag) for tag in selected.get("tags", [])],
    )
    return selected


def _render_template(template: str, variables: Mapping[str, Any]) -> str:
    """Render placeholders and force-resolve missing values to avoid leakage."""
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        value = variables.get(key, "Unknown")
        if value is None:
            return "Unknown"
        return str(value)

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
    """Insert one narrative log row and return id."""
    cursor = connection.execute(
        """
        INSERT INTO narrative_log (event_id, week_id, houseguest_id, narrative_type, content, source)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (event_id, week_id, houseguest_id, narrative_type, content, source),
    )
    return int(cursor.lastrowid)


def reset_season_template_state(season_id: int) -> None:
    """Clear per-season template usage and cooldown state for one season."""
    keys_to_remove = [key for key in _SEASON_TEMPLATE_USAGE if key[0] == season_id]
    for key in keys_to_remove:
        del _SEASON_TEMPLATE_USAGE[key]
    cooldown_keys = [key for key in _COOLDOWN_TRACKER if key[0] == season_id]
    for key in cooldown_keys:
        del _COOLDOWN_TRACKER[key]
    tag_keys = [key for key in _TAG_COOLDOWN_TRACKER if key[0] == season_id]
    for key in tag_keys:
        del _TAG_COOLDOWN_TRACKER[key]


def generate_event_narrative(
    event: Event,
    *,
    houseguest_lookup: Mapping[int, Houseguest] | None = None,
    connection: sqlite3.Connection | None = None,
    rng: Random,
    persist: bool = True,
) -> EventNarrativeResult:
    """Generate one event commentary line through the rule-based engine."""
    template_library = load_event_template_library()
    category = category_for_event(event)
    templates = template_library.get(category, [])
    if not templates:
        raise ValueError(f"No event templates configured for category '{category}'.")
    conditions, variables = _event_context(event, houseguest_lookup=houseguest_lookup, connection=connection)
    continuity = build_continuity_context(event, connection=connection, houseguest_lookup=houseguest_lookup)
    emotional_state = derive_emotional_state(event)
    current_week = _resolve_week_number(event, connection)
    active_count = _query_active_count(connection, event.season_id)
    season_phase = _compute_season_phase(current_week, active_count)
    shared_signals: dict[str, Any] = {"season_phase": season_phase, "house_size": active_count}
    merged_context: dict[str, Any] = {}
    merged_context.update(conditions)
    merged_context.update(variables)
    merged_context.update(continuity)
    merged_context.update(emotional_state)
    merged_context.update(shared_signals)
    selected = _select_template(
        season_id=event.season_id,
        current_week=current_week,
        templates=templates,
        context=merged_context,
        rng=rng,
    )
    continuity_resolved = resolve_continuity_placeholders(str(selected.get("text", "")), continuity)
    text = _render_template(continuity_resolved, merged_context)
    state_changes = extract_state_changes(selected)
    ripple_payload = build_ripple_payload(state_changes)
    if persist and connection is not None:
        _insert_narrative_log(
            connection=connection,
            event_id=event.id,
            week_id=event.week_id,
            houseguest_id=None,
            narrative_type="commentary",
            content=text,
            source="template",
        )
    return EventNarrativeResult(
        text=text,
        template_id=str(selected.get("id", "")),
        category=category,
        tier=str(selected.get("tier", "fallback")),
        state_changes=state_changes,
        ripple_payload=ripple_payload,
        continuity=continuity,
    )


def generate_diary_confessional(
    houseguest: Houseguest,
    event: Event,
    *,
    connection: sqlite3.Connection | None = None,
    rng: Random,
    persist: bool = True,
) -> EventNarrativeResult:
    """Generate one diary-room line through the rule-based engine."""
    template_library = load_event_template_library()
    templates = template_library.get("diary_room", [])
    if not templates:
        raise ValueError("No event templates configured for category 'diary_room'.")
    continuity = build_continuity_context(event, connection=connection, houseguest_lookup={houseguest.id: houseguest})
    emotional_state = derive_emotional_state(event)
    context: dict[str, Any] = {
        "archetype": houseguest.archetype.upper(),
        "name": houseguest.name,
        "event_desc": event.description,
    }
    context.update(continuity)
    context.update(emotional_state)
    selected = _select_template(
        season_id=event.season_id,
        current_week=_resolve_week_number(event, connection),
        templates=templates,
        context=context,
        rng=rng,
    )
    continuity_resolved = resolve_continuity_placeholders(str(selected.get("text", "")), continuity)
    text = _render_template(continuity_resolved, context)
    state_changes = extract_state_changes(selected)
    ripple_payload = build_ripple_payload(state_changes)
    if persist and connection is not None:
        _insert_narrative_log(
            connection=connection,
            event_id=event.id,
            week_id=event.week_id,
            houseguest_id=houseguest.id,
            narrative_type="confessional",
            content=text,
            source="template",
        )
    return EventNarrativeResult(
        text=text,
        template_id=str(selected.get("id", "")),
        category="diary_room",
        tier=str(selected.get("tier", "fallback")),
        state_changes=state_changes,
        ripple_payload=ripple_payload,
        continuity=continuity,
    )


def clear_template_cooldowns() -> None:
    """Reset in-memory event-engine state trackers (test helper)."""
    _COOLDOWN_TRACKER.clear()
    _TAG_COOLDOWN_TRACKER.clear()
    _SEASON_TEMPLATE_USAGE.clear()


__all__ = [
    "EventNarrativeResult",
    "category_for_event",
    "clear_template_cooldowns",
    "generate_diary_confessional",
    "generate_event_narrative",
    "load_event_template_library",
    "reset_season_template_state",
    "validate_event_templates",
]
