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
from backend.app.engine.narrative_facts import (
    SeasonHistory,
    count_votes,
    is_final_three,
    nominee_ids_of,
    optional_id,
)
from backend.app.engine.rules import LEGACY_RULES_VERSION, SeasonRules, rules_for_config
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest, HouseguestStatus

_EVENT_TEMPLATE_DIR = Path(__file__).resolve().parents[3] / "data" / "events"
_SCHEMA_PATH = _EVENT_TEMPLATE_DIR / "_schema.json"
_PLACEHOLDER_PATTERN = re.compile(r"{([^{}]+)}")

_TEMPLATE_CACHE: dict[str, list[dict[str, Any]]] | None = None
_COOLDOWN_TRACKER: dict[tuple[int, str], int] = {}
_TAG_COOLDOWN_TRACKER: dict[tuple[int, str], int] = {}
_SEASON_TEMPLATE_USAGE: dict[tuple[int, str], int] = {}
_LAST_TEMPLATE: dict[int, str] = {}
_TIER_RANK = {"fallback": 1, "standard": 2, "specific": 3}
_MANDATORY_CATEGORIES = {"competition", "nomination", "veto_ceremony", "eviction", "social", "diary_room"}
_FRESHNESS_PENALTY_PER_USE = 6.0
_NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
# Written out in prose. Votes and odds stay as digits.
_SPOKEN_COUNT_KEYS = frozenset(
    {
        "alliance_size",
        "departed_count",
        "house_size",
        "season_wins",
        "times_nominated",
        "weeks_together",
        "winner_hoh_wins",
        "winner_season_wins",
        "winner_times_nominated",
    }
)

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
        "continuity_weeks_since_eviction",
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
        "continuity_weeks_since_eviction",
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
            "comp_kind",
            "comp_category",
            "round",
            # Odds before the competition, never how it was played.
            "is_dominant",
            "is_moderate",
            "is_upset",
            "is_long_shot",
            "is_favorite",
            "is_close_finish",
            "odds_rank",
            "field_size",
            # Record so far, counting this win.
            "winner_season_wins",
            "winner_hoh_wins",
            "is_first_win",
            "won_previous_comp",
            "winner_on_block",
            "winner_is_hoh",
            "winner_is_biggest_threat",
            "winner_archetype",
            "runner_up_archetype",
            "winner_threat_level",
        }
    ),
    "nomination": frozenset(
        {
            "nomination_style",
            "round",
            "hoh_archetype",
            "nominee1_archetype",
            "nominee2_archetype",
            "hoh_threat_level",
            # True when either nominee has been on the block before.
            "is_repeat_nominee",
            "times_nominated",
            "both_repeat_nominees",
            "both_first_timers",
            # The HoH was once put on the block by one of these nominees.
            "is_payback",
            "nominates_ally",
            "nominates_own_saver",
            "nominates_previous_hoh",
            "nominees_are_allies",
            "hoh_times_nominated",
        }
    ),
    "eviction": frozenset(
        {
            "vote_style",
            "vote_kind",
            "has_house_vote",
            "total_voters",
            "round",
            "evicted_archetype",
            "evicted_threat_level",
            "is_biggest_threat",
            "ally_voted_out",
            "evicted_is_replacement",
            "evicted_was_previous_hoh",
            "evicted_season_wins",
            "joins_jury",
            "is_first_eviction",
            "is_repeat_nominee",
            "times_nominated",
            "survivor_times_nominated",
        }
    ),
    "social": frozenset(
        {
            "event_subtype",
            "are_allies",
            "hoh_involved",
            "nominee_involved",
            "both_nominees",
            "prior_arguments",
            "prior_bonds",
        }
    ),
    "veto_ceremony": frozenset(
        {
            "veto_used",
            "veto_available",
            "self_save",
            "saves_ally",
            "winner_is_hoh",
            "winner_on_block",
            "replacement_is_hoh_ally",
            "replacement_times_nominated",
        }
    ),
    "diary_room": frozenset(
        {
            "archetype",
            "moment",
            "speaker_on_block",
            "season_wins",
            "times_nominated",
            "vote_kind",
        }
    ),
    "betrayal": frozenset({"is_blindside", "outcome", "departed_count", "involves_nominee", "involves_hoh"}),
    "alliance": frozenset(
        {"alliance_event", "alliance_size", "dissolve_reason", "includes_hoh", "is_reunion", "weeks_together"}
    ),
    "twist": frozenset({"twist_type"}),
    "jury_finale": frozenset(
        {
            "is_unanimous",
            "jury_size",
            "vote_margin",
            "jury_tiebreak",
            "winner_season_wins",
            "runner_up_season_wins",
            "winner_times_nominated",
        }
    ),
}

# Per-category variable names allowed in {placeholder} expressions. Every
# "<who>_name" also has a "<who>_first" form for spoken lines.
_CATEGORY_NAME_KEYS: dict[str, frozenset[str]] = {
    "competition": frozenset({"winner_name", "runner_up_name", "hoh_name"}),
    "nomination": frozenset(
        {
            "hoh_name",
            "nominee1_name",
            "nominee2_name",
            "repeat_nominee_name",
            "other_nominee_name",
            "payback_name",
            "payback_other_name",
            "ally_name",
            "ally_other_name",
            "saver_name",
            "saver_other_name",
            "previous_hoh_name",
            "previous_hoh_other_name",
        }
    ),
    "eviction": frozenset({"evicted_name", "survivor_name", "hoh_name", "ally_name", "only_voter_name"}),
    "social": frozenset({"name_a", "name_b", "hoh_name", "not_hoh_name", "nominee_name", "not_nominee_name"}),
    "veto_ceremony": frozenset(
        {"veto_winner_name", "saved_name", "replacement_name", "hoh_name", "nominee1_name", "nominee2_name"}
    ),
    "diary_room": frozenset(
        {"name", "hoh_name", "nominee1_name", "nominee2_name", "other_nominee_name", "evicted_name", "veto_winner_name"}
    ),
    "betrayal": frozenset({"betrayer_name", "betrayed_name"}),
    "alliance": frozenset({"member1_name", "member2_name", "hoh_name"}),
    "twist": frozenset({"affected_name"}),
    "jury_finale": frozenset({"winner_name", "runner_up_name"}),
}
_CATEGORY_OTHER_VARIABLES: dict[str, frozenset[str]] = {
    "competition": frozenset(
        {
            "winner_prob",
            "runner_up_prob",
            "comp_type",
            "comp_label",
            "category",
            "others_count",
            "winner_season_wins",
            "winner_hoh_wins",
            "winner_archetype",
            "runner_up_archetype",
            "winner_threat_level",
        }
    ),
    "nomination": frozenset(
        {
            "hoh_archetype",
            "nominee1_archetype",
            "nominee2_archetype",
            "hoh_threat_level",
            "is_repeat_nominee",
            "times_nominated",
            "payback_week",
            "saver_week",
            "alliance_label",
        }
    ),
    "eviction": frozenset(
        {
            "vote_count_for",
            "vote_count_against",
            "total_voters",
            "evicted_archetype",
            "evicted_threat_level",
            "is_repeat_nominee",
            "times_nominated",
            "survivor_times_nominated",
            "evicted_season_wins",
            "alliance_label",
        }
    ),
    "social": frozenset({"alliance_label"}),
    "veto_ceremony": frozenset({"alliance_label", "replacement_times_nominated"}),
    "diary_room": frozenset({"archetype", "event_desc", "season_wins", "times_nominated"}),
    "betrayal": frozenset({"alliance_name", "alliance_label", "is_blindside", "departed_names", "departed_count"}),
    "alliance": frozenset(
        {"alliance_name", "alliance_label", "alliance_size", "alliance_event", "member_names", "weeks_together"}
    ),
    "twist": frozenset({"twist_type", "twist_label"}),
    "jury_finale": frozenset(
        {
            "winner_votes",
            "runner_up_votes",
            "jury_size",
            "is_unanimous",
            "winner_season_wins",
            "runner_up_season_wins",
            "winner_times_nominated",
        }
    ),
}


def _first_name_key(name_key: str) -> str:
    """Return the first-name form of a name variable (hoh_name -> hoh_first)."""
    return "first_" + name_key[-1] if name_key in {"name_a", "name_b"} else f"{name_key.removesuffix('name')}first"


_CATEGORY_VARIABLE_KEYS: dict[str, frozenset[str]] = {
    category: names | {_first_name_key(name) for name in names} | _CATEGORY_OTHER_VARIABLES[category]
    for category, names in _CATEGORY_NAME_KEYS.items()
}

_CATEGORY_LABELS: dict[str, str] = {
    "pure_strength": "strength",
    "endurance_mental": "endurance and mental",
    "physical_mental": "physical and mental",
    "full_blend": "mixed skills",
    "crapshoot": "luck",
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
        "unreachable": bool(template.get("unreachable", False)),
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


def _compute_season_phase(week_number: int, active_count: int, *, jury_start: int = 8) -> str:
    """Derive season phase from week number and active-houseguest count.

    `active_count` is the house before this week's eviction, so jury play starts
    one above `jury_start` (the count left once the first juror has gone).

    Priority order (checked first-to-last so finale/late/jury override early/mid):
      - week <= 1                         -> premiere
      - active_count <= 3                 -> finale   (very few left, end-game voting)
      - active_count <= 5                 -> late      (approaching F3/F4 territory)
      - active_count <= jury_start + 1    -> jury      (whoever leaves now joins the jury)
      - week <= 3                         -> early     (opening weeks, house still large)
      - else                              -> mid       (bulk of the season)
    """
    if week_number <= 1:
        return "premiere"
    if active_count <= 3:
        return "finale"
    if active_count <= 5:
        return "late"
    if active_count <= jury_start + 1:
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


def _is_biggest_threat(
    houseguest_lookup: Mapping[int, Houseguest] | None,
    houseguest_id: int | None,
) -> bool:
    """Return True when nobody else still in the house carries as much heat."""
    subject = (houseguest_lookup or {}).get(houseguest_id) if houseguest_id is not None else None
    if subject is None or subject.threat_heat < 33.0:
        return False
    rivals = [
        rival.threat_heat
        for rival in (houseguest_lookup or {}).values()
        if rival.id != subject.id and rival.status == HouseguestStatus.ACTIVE
    ]
    return bool(rivals) and subject.threat_heat > max(rivals)


def _other(pair: Sequence[int], chosen_id: int | None) -> int | None:
    """Return the first person in `pair` who is not `chosen_id`."""
    return next((houseguest_id for houseguest_id in pair if houseguest_id != chosen_id), None)


def _optional_name(houseguest_lookup: Mapping[int, Houseguest] | None, houseguest_id: int | None) -> str | None:
    """Resolve a name, or None so that templates needing it are skipped."""
    return _houseguest_name(houseguest_lookup, houseguest_id) if houseguest_id is not None else None


def _alliance_label(name: str | None) -> str | None:
    """Return an alliance name for prose: "Crimson Circle 3" becomes "the Crimson Circle"."""
    if not name:
        return None
    bare = re.sub(r"\s+\d+$", "", name)
    return bare if bare.lower().startswith("the ") else f"the {bare}"


def _join_names(names: Sequence[str]) -> str:
    """Join names the way a sentence would."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _odds_facts(event: Event) -> dict[str, Any]:
    """Return where the winner stood in the odds, relative to the field.

    Entries carry odds, not a finishing order, so nothing here describes how the
    competition itself went.
    """
    winner_id = event.data.get("winner_id")
    winner = float(event.data.get("winner_probability") or 0.0)
    best_rival = float(event.data.get("runner_up_probability") or 0.0)
    entries = event.data.get("entries")
    rivals = (
        [float(entry.get("probability") or 0.0) for entry in entries if entry.get("houseguest_id") != winner_id]
        if isinstance(entries, Sequence)
        else []
    )
    facts: dict[str, Any] = {
        "field_size": len(rivals) + 1 if rivals else None,
        "odds_rank": 1 + sum(1 for rival in rivals if rival > winner) if rivals else None,
        "is_favorite": best_rival > 0.0 and winner > best_rival,
        # Level odds are judged against an even share: 5 points means little
        # between two people and everything in a field of fifteen.
        "is_close_finish": best_rival > 0.0 and abs(winner - best_rival) <= 0.1 * max(winner, best_rival),
    }
    if rivals:
        facts["is_long_shot"] = winner * (len(rivals) + 1) <= 0.6 and int(facts["odds_rank"]) > 2
    else:
        facts["is_long_shot"] = winner > 0.0 and winner <= best_rival / 2
    return facts


def _competition_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    history: SeasonHistory | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for competition narratives."""
    history = history or SeasonHistory(event, None)
    winner_pct = round(float(event.data.get("winner_probability") or 0.0) * 100.0, 1)
    runner_up_pct = round(float(event.data.get("runner_up_probability") or 0.0) * 100.0, 1)
    winner_id = optional_id(event.data.get("winner_id"))
    runner_up_id = optional_id(event.data.get("runner_up_id"))
    winner_arch = _houseguest_archetype(houseguest_lookup, winner_id)
    runner_up_arch = _houseguest_archetype(houseguest_lookup, runner_up_id)
    winner_threat = _houseguest_threat_level(houseguest_lookup, winner_id)
    comp_kind = str(event.data.get("comp_type", "")).lower()
    comp_category = str(event.data.get("category", "unknown")).lower()
    final_three = is_final_three(event.data)
    odds = _odds_facts(event)
    block = history.block()
    earlier_comps = history.of_kind(EventType.COMPETITION)
    season_wins = history.competition_wins(winner_id) + 1
    conditions = {
        "comp_kind": comp_kind,
        "comp_category": comp_category,
        "round": "final_three" if final_three else "ordinary",
        "is_dominant": winner_pct > 50.0,
        "is_moderate": 25.0 <= winner_pct <= 50.0,
        "is_upset": odds["is_long_shot"],
        **odds,
        "winner_season_wins": season_wins,
        "winner_hoh_wins": history.competition_wins(winner_id, "hoh") + (1 if comp_kind == "hoh" else 0),
        "is_first_win": history.connection is not None and season_wins == 1,
        "won_previous_comp": bool(earlier_comps) and earlier_comps[-1].data.get("winner_id") == winner_id,
        "winner_on_block": comp_kind == "veto" and winner_id in block.nominee_ids,
        "winner_is_hoh": comp_kind == "veto" and winner_id is not None and winner_id == block.hoh_id,
        "winner_is_biggest_threat": _is_biggest_threat(houseguest_lookup, winner_id),
        "winner_archetype": winner_arch,
        "runner_up_archetype": runner_up_arch,
        "winner_threat_level": winner_threat,
    }
    kind_label = {"hoh": "HoH", "veto": "veto"}.get(comp_kind, comp_kind)
    variables = {
        "winner_name": _houseguest_name(houseguest_lookup, winner_id),
        "runner_up_name": _optional_name(houseguest_lookup, runner_up_id),
        "hoh_name": _optional_name(houseguest_lookup, block.hoh_id),
        "winner_prob": winner_pct,
        "runner_up_prob": runner_up_pct,
        "comp_type": comp_kind.upper(),
        "comp_label": f"final {kind_label}" if final_three else kind_label,
        "category": _CATEGORY_LABELS.get(comp_category, comp_category.replace("_", " ")),
        "others_count": odds["field_size"] - 1 if odds["field_size"] else None,
        "winner_season_wins": conditions["winner_season_wins"],
        "winner_hoh_wins": conditions["winner_hoh_wins"],
        "winner_archetype": winner_arch.replace("_", " "),
        "runner_up_archetype": runner_up_arch.replace("_", " "),
        "winner_threat_level": winner_threat,
    }
    return conditions, variables


def _nomination_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    connection: sqlite3.Connection | None = None,
    history: SeasonHistory | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for nomination narratives."""
    history = history or SeasonHistory(event, connection)
    nominees = nominee_ids_of(event.data)
    hoh_id = optional_id(event.data.get("hoh_id"))
    nom1_id = nominees[0] if nominees else None
    nom2_id = nominees[1] if len(nominees) > 1 else None
    # Counts include this nomination, so a first trip to the block is 1.
    trips = {nominee: history.times_on_block(nominee) + 1 for nominee in nominees}
    repeat_id = max(nominees, key=lambda nominee: trips[nominee], default=None)
    times_nominated = trips[repeat_id] if repeat_id is not None else 0
    chosen = not event.data.get("automatic")

    payback_weeks = {
        nominee: week
        for nominee in nominees
        if (week := history.nominated_by_week(target_id=hoh_id, hoh_id=nominee)) is not None
    }
    payback_id = max(payback_weeks, key=lambda nominee: payback_weeks[nominee], default=None)
    saver_weeks = {
        nominee: week
        for nominee in nominees
        if (week := history.saved_by_week(saved_id=hoh_id, saver_id=nominee)) is not None
    }
    saver_id = max(saver_weeks, key=lambda nominee: saver_weeks[nominee], default=None)
    allies = {
        nominee: shared for nominee in nominees if (shared := history.shared_alliance_name(hoh_id, nominee)) is not None
    }
    ally_id = next(iter(allies), None)
    previous_hoh_id = history.last_hoh_id(before_week=history.week_number)
    if previous_hoh_id not in nominees:
        previous_hoh_id = None

    hoh_arch = _houseguest_archetype(houseguest_lookup, hoh_id)
    nom1_arch = _houseguest_archetype(houseguest_lookup, nom1_id)
    nom2_arch = _houseguest_archetype(houseguest_lookup, nom2_id)
    hoh_threat = _houseguest_threat_level(houseguest_lookup, hoh_id)
    conditions = {
        # Only present when a producer or a later rule records one.
        "nomination_style": str(event.data.get("nomination_style", "")).lower() or None,
        "round": "final_three" if is_final_three(event.data) else "ordinary",
        "hoh_archetype": hoh_arch,
        "nominee1_archetype": nom1_arch,
        "nominee2_archetype": nom2_arch,
        "hoh_threat_level": hoh_threat,
        "is_repeat_nominee": times_nominated > 1,
        "times_nominated": times_nominated,
        "both_repeat_nominees": len(trips) == 2 and all(count > 1 for count in trips.values()),
        "both_first_timers": history.connection is not None
        and len(trips) == 2
        and all(count == 1 for count in trips.values()),
        "is_payback": chosen and payback_id is not None,
        "nominates_ally": chosen and ally_id is not None,
        "nominates_own_saver": chosen and saver_id is not None,
        "nominates_previous_hoh": chosen and previous_hoh_id is not None,
        "nominees_are_allies": history.shared_alliance_name(nom1_id, nom2_id) is not None,
        "hoh_times_nominated": history.times_on_block(hoh_id),
    }

    def name(houseguest_id: int | None) -> str | None:
        return _optional_name(houseguest_lookup, houseguest_id)

    def paired(chosen_id: int | None) -> str | None:
        return name(_other(nominees, chosen_id)) if chosen_id is not None else None

    variables = {
        "hoh_name": _houseguest_name(houseguest_lookup, hoh_id),
        "nominee1_name": _houseguest_name(houseguest_lookup, nom1_id),
        "nominee2_name": _houseguest_name(houseguest_lookup, nom2_id),
        "repeat_nominee_name": name(repeat_id) if times_nominated > 1 else None,
        "other_nominee_name": paired(repeat_id),
        "payback_name": name(payback_id),
        "payback_other_name": paired(payback_id),
        "payback_week": payback_weeks.get(payback_id) if payback_id is not None else None,
        "saver_name": name(saver_id),
        "saver_other_name": paired(saver_id),
        "saver_week": saver_weeks.get(saver_id) if saver_id is not None else None,
        "ally_name": name(ally_id),
        "ally_other_name": paired(ally_id),
        "previous_hoh_name": name(previous_hoh_id),
        "previous_hoh_other_name": paired(previous_hoh_id),
        "alliance_label": _alliance_label(
            allies[ally_id] if ally_id is not None else history.shared_alliance_name(nom1_id, nom2_id)
        ),
        "hoh_archetype": hoh_arch,
        "nominee1_archetype": nom1_arch,
        "nominee2_archetype": nom2_arch,
        "hoh_threat_level": hoh_threat,
        "is_repeat_nominee": conditions["is_repeat_nominee"],
        "times_nominated": times_nominated,
    }
    return conditions, variables


def _vote_style(kind: str, *, to_evict: int, to_keep: int) -> str:
    """Name the shape of an eviction vote."""
    if kind != "house_vote":
        return kind
    if to_evict + to_keep == 0:
        return "unknown"
    if to_evict + to_keep == 1:
        return "lone_voter"
    if to_evict > 0 and to_keep == 0:
        return "unanimous"
    margin = to_evict - to_keep
    if margin >= 3:
        return "landslide"
    return "clear" if margin == 2 else "close"


def _eviction_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    connection: sqlite3.Connection | None = None,
    history: SeasonHistory | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for eviction narratives."""
    history = history or SeasonHistory(event, connection)
    evicted_id = optional_id(event.data.get("evicted_id"))
    votes = count_votes(event.data)
    vote_style = (
        "blindside"
        if event.data.get("blindside", False)
        else _vote_style(votes.kind, to_evict=votes.to_evict, to_keep=votes.to_keep)
    )
    block = history.block()
    survivor_id = _other(block.nominee_ids, evicted_id) if evicted_id in block.nominee_ids else None
    allies = history.allies_who_voted_out(evicted_id)
    ballots = history.ballots()
    evicted = (houseguest_lookup or {}).get(evicted_id) if evicted_id is not None else None
    evicted_arch = _houseguest_archetype(houseguest_lookup, evicted_id)
    evicted_threat = _houseguest_threat_level(houseguest_lookup, evicted_id)
    times_nominated = history.times_on_block(evicted_id)
    previous_hoh_id = history.last_hoh_id(before_week=history.week_number)
    conditions = {
        "vote_style": vote_style,
        "vote_kind": votes.kind,
        "has_house_vote": votes.kind == "house_vote" and votes.total > 0,
        "total_voters": votes.total,
        "round": "final_three" if is_final_three(event.data) else "ordinary",
        "evicted_archetype": evicted_arch,
        "evicted_threat_level": evicted_threat,
        "is_biggest_threat": _is_biggest_threat(houseguest_lookup, evicted_id),
        "ally_voted_out": bool(allies),
        "evicted_is_replacement": evicted_id is not None and evicted_id == block.replacement_id,
        "evicted_was_previous_hoh": evicted_id is not None and evicted_id == previous_hoh_id,
        "evicted_season_wins": history.competition_wins(evicted_id),
        "joins_jury": evicted is not None and evicted.status == HouseguestStatus.JURY,
        "is_first_eviction": history.connection is not None and history.last_eviction() is None,
        "is_repeat_nominee": times_nominated > 1,
        "times_nominated": times_nominated,
        "survivor_times_nominated": history.times_on_block(survivor_id),
    }
    variables = {
        "evicted_name": _houseguest_name(houseguest_lookup, evicted_id),
        "survivor_name": _optional_name(houseguest_lookup, survivor_id),
        "hoh_name": _optional_name(houseguest_lookup, block.hoh_id),
        "ally_name": _optional_name(houseguest_lookup, allies[0][0]) if allies else None,
        "alliance_label": _alliance_label(allies[0][1]) if allies else None,
        "only_voter_name": (
            _optional_name(houseguest_lookup, ballots[0][0])
            if vote_style == "lone_voter" and len(ballots) == 1
            else None
        ),
        "vote_count_for": votes.to_evict,
        "vote_count_against": votes.to_keep,
        "total_voters": votes.total,
        "evicted_archetype": evicted_arch.replace("_", " "),
        "evicted_threat_level": evicted_threat,
        "is_repeat_nominee": conditions["is_repeat_nominee"],
        "times_nominated": times_nominated,
        "survivor_times_nominated": conditions["survivor_times_nominated"],
        "evicted_season_wins": conditions["evicted_season_wins"],
    }
    return conditions, variables


def _social_subtype(event: Event) -> str:
    """Name what happened between two people, never better than it went."""
    subtype = str(event.data.get("event_subtype", "")).lower()
    if subtype:
        return subtype
    event_type = _event_type_value(event)
    if event_type in {EventType.ARGUMENT.value, EventType.BONDING.value}:
        return event_type
    outcome = str(event.data.get("outcome", "neutral")).lower()
    return {"positive": "positive_chat", "negative": "negative_chat"}.get(outcome, "neutral_chat")


def _social_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    history: SeasonHistory | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for social narratives."""
    history = history or SeasonHistory(event, None)
    pair = list(event.involved_houseguests)[:2]
    first_id = pair[0] if pair else None
    second_id = pair[1] if len(pair) > 1 else None
    block = history.block()
    # Until the week's nominations, the HoH is whoever just won the title.
    hoh_id = block.hoh_id
    if hoh_id is None:
        this_week = [
            past
            for past in history.of_kind(EventType.COMPETITION, week_number=history.week_number)
            if str(past.data.get("comp_type", "")).lower() == "hoh"
        ]
        hoh_id = optional_id(this_week[-1].data.get("winner_id")) if this_week else None
    nominees_here = [houseguest_id for houseguest_id in pair if houseguest_id in block.nominee_ids]
    alliance = history.shared_alliance_name(first_id, second_id)
    conditions = {
        "event_subtype": _social_subtype(event),
        "are_allies": alliance is not None,
        "hoh_involved": hoh_id is not None and hoh_id in pair,
        "nominee_involved": len(nominees_here) == 1,
        "both_nominees": len(nominees_here) == 2,
        "prior_arguments": history.pair_count(EventType.ARGUMENT, first_id, second_id),
        "prior_bonds": history.pair_count(EventType.BONDING, first_id, second_id),
    }
    nominee_id = nominees_here[0] if len(nominees_here) == 1 else None
    variables = {
        "name_a": _houseguest_name(houseguest_lookup, first_id),
        "name_b": _houseguest_name(houseguest_lookup, second_id),
        "hoh_name": _optional_name(houseguest_lookup, hoh_id) if conditions["hoh_involved"] else None,
        "not_hoh_name": (
            _optional_name(houseguest_lookup, _other(pair, hoh_id)) if conditions["hoh_involved"] else None
        ),
        "nominee_name": _optional_name(houseguest_lookup, nominee_id),
        "not_nominee_name": (
            _optional_name(houseguest_lookup, _other(pair, nominee_id)) if nominee_id is not None else None
        ),
        "alliance_label": _alliance_label(alliance),
    }
    return conditions, variables


def _veto_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    history: SeasonHistory | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for veto-ceremony narratives."""
    history = history or SeasonHistory(event, None)
    recorded = "veto_used" in event.data
    veto_used = bool(event.data.get("veto_used", False))
    winner_id = optional_id(event.data.get("veto_winner_id"))
    saved_id = optional_id(event.data.get("saved_id"))
    replacement_id = optional_id(event.data.get("replacement_id"))
    # A self-save is stored without a saved_id: no relationship boost applies.
    self_save = bool(event.data.get("self_save", veto_used and saved_id is None))
    block = history.block()
    safe_id = winner_id if self_save else saved_id
    final_nominees = [nominee for nominee in block.nominee_ids if not veto_used or nominee != safe_id]
    if veto_used and replacement_id is not None:
        final_nominees.append(replacement_id)
    alliance = history.shared_alliance_name(winner_id, saved_id) if veto_used and not self_save else None
    betrayed_ally = history.shared_alliance_name(block.hoh_id, replacement_id) if veto_used else None
    conditions = {
        "veto_used": veto_used if recorded else None,
        # Older events do not record whether a save was possible.
        "veto_available": event.data.get("veto_available"),
        "self_save": veto_used and self_save,
        "saves_ally": alliance is not None,
        "winner_is_hoh": winner_id is not None and winner_id == block.hoh_id,
        "winner_on_block": winner_id in block.nominee_ids,
        "replacement_is_hoh_ally": betrayed_ally is not None,
        "replacement_times_nominated": (
            history.times_on_block(replacement_id) + 1 if replacement_id is not None else None
        ),
    }
    variables = {
        "veto_winner_name": _optional_name(houseguest_lookup, winner_id),
        "saved_name": "themselves" if self_save else _optional_name(houseguest_lookup, saved_id),
        "replacement_name": _optional_name(houseguest_lookup, replacement_id),
        "hoh_name": _optional_name(houseguest_lookup, block.hoh_id),
        "nominee1_name": _optional_name(houseguest_lookup, final_nominees[0]) if final_nominees else None,
        "nominee2_name": _optional_name(houseguest_lookup, final_nominees[1]) if len(final_nominees) > 1 else None,
        "alliance_label": _alliance_label(alliance or betrayed_ally),
        "replacement_times_nominated": conditions["replacement_times_nominated"],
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
    history: SeasonHistory | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for betrayal narratives.

    The recorded facts are an alliance, one member who wavered, and whether
    anyone walked out. "betrayed" is only another member of the same alliance.
    """
    history = history or SeasonHistory(event, None)
    involved = list(event.involved_houseguests)
    betrayer_id = optional_id(involved[0] if len(involved) > 0 else event.data.get("betrayer_id"))
    betrayed_id = optional_id(involved[1] if len(involved) > 1 else event.data.get("betrayed_id"))
    is_blindside = bool(event.data.get("is_blindside", False))
    alliance_name = str(event.data.get("alliance_name", "")) or str(event.data.get("name", ""))
    outcome = str(event.data.get("outcome", "")).lower() or None
    departed_ids = [int(value) for value in event.data.get("departed_member_ids") or []]
    if not departed_ids and outcome == "departure" and betrayer_id is not None:
        departed_ids = [betrayer_id]
    block = history.block()
    conditions = {
        "is_blindside": is_blindside,
        "outcome": outcome,
        "departed_count": len(departed_ids),
        "involves_nominee": betrayer_id in block.nominee_ids,
        "involves_hoh": betrayer_id is not None and betrayer_id == block.hoh_id,
    }
    variables = {
        "betrayer_name": _optional_name(houseguest_lookup, betrayer_id),
        "betrayed_name": _optional_name(houseguest_lookup, betrayed_id),
        "alliance_name": alliance_name or "their alliance",
        "alliance_label": _alliance_label(alliance_name) or "their alliance",
        "is_blindside": is_blindside,
        "departed_names": _join_names([_houseguest_name(houseguest_lookup, member) for member in departed_ids]) or None,
        "departed_count": len(departed_ids),
    }
    return conditions, variables


def _alliance_context(
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    history: SeasonHistory | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for alliance narratives."""
    history = history or SeasonHistory(event, None)
    raw_override = str(event.data.get("_raw_event_type", "")).strip()
    event_type = raw_override if raw_override else _event_type_value(event)
    if event_type == EventType.ALLIANCE_FORMED.value:
        alliance_event = "formed"
    elif event_type == EventType.ALLIANCE_DISSOLVED.value:
        alliance_event = "dissolved"
    else:
        alliance_event = "exposed"

    member_ids = [int(value) for value in event.data.get("member_ids", [])] or list(event.involved_houseguests)
    member_names = [_houseguest_name(houseguest_lookup, member_id) for member_id in member_ids]

    # Try to resolve alliance name from data
    alliance_name = str(event.data.get("alliance_name", ""))
    if not alliance_name:
        # Try to look it up from description: "Alliance formed: <name>"
        desc = event.description or ""
        for prefix in ("Alliance formed: ", "Alliance exposed: ", "Alliance dissolved: "):
            if desc.startswith(prefix):
                alliance_name = desc[len(prefix):]
                break

    hoh_id = history.last_hoh_id()
    weeks_together: int | None = None
    if alliance_event == "dissolved" and history.connection is not None and event.data.get("alliance_id"):
        row = history.connection.execute(
            "SELECT formation_week FROM alliances WHERE id = ? AND season_id = ?;",
            (int(event.data["alliance_id"]), event.season_id),
        ).fetchone()
        if row is not None and history.week_number:
            weeks_together = history.week_number - int(row["formation_week"])

    conditions = {
        "alliance_event": alliance_event,
        "is_reunion": history.group_met_before(member_ids, alliance_id=optional_id(event.data.get("alliance_id"))),
        "alliance_size": len(member_ids),
        "dissolve_reason": event.data.get("reason"),
        "includes_hoh": hoh_id is not None and hoh_id in member_ids,
        "weeks_together": weeks_together,
    }
    variables = {
        "member1_name": member_names[0] if member_names else None,
        "member2_name": member_names[1] if len(member_names) > 1 else None,
        "member_names": _join_names(member_names) or None,
        "hoh_name": _optional_name(houseguest_lookup, hoh_id) if conditions["includes_hoh"] else None,
        "alliance_name": alliance_name or "the alliance",
        "alliance_label": _alliance_label(alliance_name) or "the alliance",
        "alliance_size": len(member_ids),
        "alliance_event": alliance_event,
        "weeks_together": weeks_together,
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
    history: SeasonHistory | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for jury_finale narratives."""
    history = history or SeasonHistory(event, None)
    winner_id = optional_id(event.data.get("winner_id"))
    runner_up_id = optional_id(event.data.get("runner_up_id"))
    winner_votes = int(event.data.get("winner_votes", 0))
    runner_up_votes = int(event.data.get("runner_up_votes", 0))
    jury_size = int(event.data.get("jury_size", winner_votes + runner_up_votes))
    is_unanimous = bool(event.data.get("is_unanimous", runner_up_votes == 0))
    known = history.connection is not None
    conditions = {
        "is_unanimous": is_unanimous,
        "jury_size": jury_size,
        "vote_margin": winner_votes - runner_up_votes,
        # More ballots than jurors means a deciding vote was added to a tie.
        "jury_tiebreak": bool(event.data.get("jury_tiebreak")) or winner_votes + runner_up_votes > jury_size,
        "winner_season_wins": history.competition_wins(winner_id) if known else None,
        "runner_up_season_wins": history.competition_wins(runner_up_id) if known else None,
        "winner_times_nominated": history.times_on_block(winner_id) if known else None,
    }
    variables = {
        "winner_name": _houseguest_name(houseguest_lookup, winner_id),
        "runner_up_name": _houseguest_name(houseguest_lookup, runner_up_id),
        "winner_votes": winner_votes,
        "runner_up_votes": runner_up_votes,
        "jury_size": jury_size,
        "is_unanimous": is_unanimous,
        "winner_season_wins": conditions["winner_season_wins"],
        "runner_up_season_wins": conditions["runner_up_season_wins"],
        "winner_times_nominated": conditions["winner_times_nominated"],
    }
    return conditions, variables


def _diary_moment(event: Event, speaker_id: int, history: SeasonHistory) -> str:
    """Name what just happened to the person talking."""
    event_type = _event_type_value(event)
    data = event.data
    if event_type == EventType.COMPETITION.value and data.get("winner_id") == speaker_id:
        if str(data.get("comp_type", "")).lower() == "veto":
            return "won_veto"
        return "won_final_hoh" if is_final_three(data) else "won_hoh"
    if event_type == EventType.NOMINATION.value:
        if speaker_id in nominee_ids_of(data):
            return "final_three_block" if data.get("automatic") else "nominated"
        if data.get("hoh_id") == speaker_id:
            return "made_nominations"
    if event_type == EventType.VETO_CEREMONY.value and data.get("veto_used"):
        if data.get("replacement_id") == speaker_id:
            return "replacement"
        if speaker_id == (data.get("saved_id") or data.get("veto_winner_id")):
            return "saved"
    if event_type == EventType.EVICTION.value:
        block = history.block()
        if speaker_id in block.nominee_ids and data.get("evicted_id") != speaker_id:
            return "survived"
        if speaker_id == block.hoh_id:
            return {"hoh_tiebreak": "broke_tie", "sole_hoh_vote": "chose_final_two"}.get(
                count_votes(data).kind, "reacting"
            )
    return "reacting"


def _diary_context(
    houseguest: Houseguest,
    event: Event,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    history: SeasonHistory,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return condition + variable maps for one confessional."""
    lookup = {**(houseguest_lookup or {}), houseguest.id: houseguest}
    event_type = _event_type_value(event)
    moment = _diary_moment(event, houseguest.id, history)
    block = history.block()
    nominees = nominee_ids_of(event.data) if event_type == EventType.NOMINATION.value else block.nominee_ids
    hoh_id = block.hoh_id
    if event_type == EventType.NOMINATION.value:
        hoh_id = optional_id(event.data.get("hoh_id"))
    elif moment in {"won_hoh", "won_final_hoh"}:
        hoh_id = houseguest.id
    if moment == "replacement":
        safe_id = event.data.get("saved_id") or event.data.get("veto_winner_id")
        nominees = (*[nominee for nominee in nominees if nominee != safe_id], houseguest.id)
    won_now = moment in {"won_hoh", "won_final_hoh", "won_veto"}
    named_now = moment in {"nominated", "final_three_block", "replacement"}

    def known_name(houseguest_id: int | None) -> str | None:
        found = lookup.get(houseguest_id) if houseguest_id is not None else None
        return found.name if found is not None else None

    def named_in_description(match: re.Match[str]) -> str:
        return known_name(int(match.group(1))) or "a houseguest"

    conditions = {
        "archetype": houseguest.archetype.upper(),
        "moment": moment,
        "speaker_on_block": houseguest.id in nominees,
        "season_wins": history.competition_wins(houseguest.id) + (1 if won_now else 0),
        "times_nominated": history.times_on_block(houseguest.id) + (1 if named_now else 0),
        "vote_kind": count_votes(event.data).kind if event_type == EventType.EVICTION.value else None,
    }
    variables = {
        "name": houseguest.name,
        "archetype": conditions["archetype"],
        "event_desc": re.sub(r"\bHG (\d+)\b", named_in_description, event.description),
        "hoh_name": known_name(hoh_id),
        "nominee1_name": known_name(nominees[0]) if nominees else None,
        "nominee2_name": known_name(nominees[1]) if len(nominees) > 1 else None,
        "other_nominee_name": known_name(_other(nominees, houseguest.id)) if houseguest.id in nominees else None,
        "evicted_name": known_name(optional_id(event.data.get("evicted_id"))),
        "veto_winner_name": known_name(optional_id(event.data.get("veto_winner_id"))),
        "season_wins": conditions["season_wins"],
        "times_nominated": conditions["times_nominated"],
    }
    return conditions, variables


def _event_context(
    event: Event,
    *,
    houseguest_lookup: Mapping[int, Houseguest] | None = None,
    connection: sqlite3.Connection | None = None,
    history: SeasonHistory | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build event condition + variable context maps."""
    history = history or SeasonHistory(event, connection)
    category = category_for_event(event)
    if category == "competition":
        return _competition_context(event, houseguest_lookup, history)
    if category == "nomination":
        return _nomination_context(event, houseguest_lookup, history=history)
    if category == "eviction":
        return _eviction_context(event, houseguest_lookup, history=history)
    if category == "veto_ceremony":
        return _veto_context(event, houseguest_lookup, history)
    if category == "betrayal":
        return _betrayal_context(event, houseguest_lookup, history)
    if category == "alliance":
        return _alliance_context(event, houseguest_lookup, history)
    if category == "twist":
        return _twist_context(event, houseguest_lookup)
    if category == "jury_finale":
        return _jury_finale_context(event, houseguest_lookup, history)
    return _social_context(event, houseguest_lookup, history)


def _first_name_variables(
    variables: Mapping[str, Any],
    houseguest_lookup: Mapping[int, Houseguest] | None,
) -> dict[str, Any]:
    """Add a spoken first name for every full name.

    Two castmates who share a first name keep their full names.
    """
    cast_firsts = [houseguest.name.split()[0] for houseguest in (houseguest_lookup or {}).values()]
    spoken: dict[str, Any] = {}
    for key, value in variables.items():
        if not (key.endswith("_name") or key in {"name", "name_a", "name_b"}):
            continue
        if not isinstance(value, str) or not value:
            spoken[_first_name_key(key)] = value
            continue
        first = value.split()[0]
        # "HG 12" is a stand-in used when no cast is available.
        spoken[_first_name_key(key)] = value if cast_firsts.count(first) > 1 or first == "HG" else first
    return spoken


def _season_rules(connection: sqlite3.Connection | None, season_id: int) -> SeasonRules:
    """Return the rules a season is played under."""
    config: dict[str, Any] = {"rules_version": LEGACY_RULES_VERSION}
    if connection is not None:
        row = connection.execute("SELECT config_json FROM seasons WHERE id = ?;", (season_id,)).fetchone()
        if row is not None:
            config = json.loads(row["config_json"] or "{}")
    return rules_for_config(config)


def _shared_signals(
    event: Event,
    *,
    history: SeasonHistory,
    connection: sqlite3.Connection | None,
    rules: SeasonRules | None,
) -> dict[str, Any]:
    """Return the phase and house size as they were when the event took place."""
    house_size = _query_active_count(connection, event.season_id)
    if connection is not None and _event_type_value(event) == EventType.EVICTION.value:
        # The evictee has already been marked as gone, but voted from the block.
        row = connection.execute(
            "SELECT status FROM houseguests WHERE id = ?;", (event.data.get("evicted_id"),)
        ).fetchone()
        if row is not None and row["status"] != HouseguestStatus.ACTIVE.value:
            house_size += 1
    resolved_rules = rules or _season_rules(connection, event.season_id)
    phase = _compute_season_phase(history.week_number, house_size, jury_start=resolved_rules.jury_start)
    return {"season_phase": phase, "house_size": house_size}


def _is_on_cooldown(*, season_id: int, template_id: str, current_week: int, cooldown_weeks: int) -> bool:
    """Return True when a template is still in cooldown for this season."""
    if cooldown_weeks <= 0 or current_week <= 0:
        return False
    last_used_week = _COOLDOWN_TRACKER.get((season_id, template_id))
    if last_used_week is None:
        return False
    return (current_week - last_used_week) <= cooldown_weeks


def _cooldown_tags(template: Mapping[str, Any]) -> list[str]:
    """Return the tags that can block related lines.

    A category's own tag sits on every line in it, so letting it cool down would
    leave only fallback text after a single use.
    """
    category = str(template.get("category", ""))
    ignored = {category, "fallback"} | ({"finale"} if category == "jury_finale" else set())
    return [str(tag) for tag in template.get("tags", []) if str(tag) not in ignored]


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
    _LAST_TEMPLATE[season_id] = template_id
    _SEASON_TEMPLATE_USAGE[(season_id, template_id)] = _SEASON_TEMPLATE_USAGE.get((season_id, template_id), 0) + 1
    if current_week <= 0:
        return
    _COOLDOWN_TRACKER[(season_id, template_id)] = current_week
    for tag in tags:
        _TAG_COOLDOWN_TRACKER[(season_id, tag)] = current_week


def _template_score(template: Mapping[str, Any], *, season_id: int) -> float:
    """Compute ranking score for tier + priority with freshness weighting."""
    tier_rank = _TIER_RANK.get(str(template.get("tier", "fallback")), 1)
    priority = int(template.get("priority", 1))
    template_id = str(template.get("id", ""))
    usage_count = _SEASON_TEMPLATE_USAGE.get((season_id, template_id), 0)
    freshness_penalty = float(usage_count) * _FRESHNESS_PENALTY_PER_USE
    return (tier_rank * 100) + float(priority) - freshness_penalty


class NoFreshTemplateError(Exception):
    """Only filler is left, and the caller would rather stay quiet."""


def _names_are_known(template: Mapping[str, Any], context: Mapping[str, Any]) -> bool:
    """Return True when every placeholder has a real value to show."""
    return all(
        context.get(match.group(1)) not in (None, "Unknown")
        for match in _PLACEHOLDER_PATTERN.finditer(str(template.get("text", "")))
    )


def _select_template(
    *,
    season_id: int,
    current_week: int,
    templates: Sequence[Mapping[str, Any]],
    context: Mapping[str, Any],
    rng: Random,
    allow_fallback: bool = True,
) -> Mapping[str, Any]:
    """Select one template by condition match, cooldown, then tier/priority rank.

    A template whose conditions do not hold is never used, even when nothing
    else is available: only unconditional lines may stand in.
    """
    matched = [
        template
        for template in templates
        if conditions_match(dict(template.get("conditions", {})), context) and _names_are_known(template, context)
    ]
    pool = matched or [template for template in templates if not template.get("conditions")]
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
            tags=_cooldown_tags(template),
            current_week=current_week,
            tag_cooldown_weeks=int(template.get("tag_cooldown_weeks", 0)),
        )
    ]
    candidate_pool = cooldown_filtered if cooldown_filtered else pool
    if not allow_fallback:
        candidate_pool = [template for template in cooldown_filtered if template.get("tier") != "fallback"]
        if not candidate_pool:
            raise NoFreshTemplateError

    max_score = max(_template_score(template, season_id=season_id) for template in candidate_pool)
    best = [template for template in candidate_pool if _template_score(template, season_id=season_id) == max_score]
    # Equal-ranked filler lines can otherwise repeat when usage counts tie.
    if len(best) > 1 and best[0].get("tier") == "fallback":
        previous = _LAST_TEMPLATE.get(season_id)
        best = [template for template in best if template.get("id") != previous] or best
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
        value = variables.get(key)
        if value is None:
            return "Unknown"
        if key in _SPOKEN_COUNT_KEYS and isinstance(value, int) and 0 <= value < len(_NUMBER_WORDS):
            value = _NUMBER_WORDS[value]
        text = str(value)
        # "the Crimson Circle" and "four" may open a sentence.
        opens_sentence = re.search(r'(^|[.!?] |")$', template[: match.start()]) is not None
        return text[:1].upper() + text[1:] if opens_sentence else text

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
    template_id: str | None = None,
    template_category: str | None = None,
) -> int:
    """Insert one narrative log row and return id."""
    cursor = connection.execute(
        """
        INSERT INTO narrative_log (
            event_id, week_id, houseguest_id, narrative_type, content, source, template_id, template_category
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """,
        (event_id, week_id, houseguest_id, narrative_type, content, source, template_id, template_category),
    )
    return int(cursor.lastrowid)


def reset_season_template_state(season_id: int) -> None:
    """Clear per-season template usage and cooldown state for one season."""
    _LAST_TEMPLATE.pop(season_id, None)
    keys_to_remove = [key for key in _SEASON_TEMPLATE_USAGE if key[0] == season_id]
    for key in keys_to_remove:
        del _SEASON_TEMPLATE_USAGE[key]
    cooldown_keys = [key for key in _COOLDOWN_TRACKER if key[0] == season_id]
    for key in cooldown_keys:
        del _COOLDOWN_TRACKER[key]
    tag_keys = [key for key in _TAG_COOLDOWN_TRACKER if key[0] == season_id]
    for key in tag_keys:
        del _TAG_COOLDOWN_TRACKER[key]


def rebuild_season_template_state(season_id: int, *, connection: sqlite3.Connection) -> None:
    """Rebuild usage and cooldowns from the lines that are actually stored.

    Called before every week and the finale, so a restart, a rolled-back week and
    a rewind all leave the narrator remembering exactly what was said. Lines from
    before template ids were stored are ignored.
    """
    reset_season_template_state(season_id)
    tags_by_id = {
        str(template["id"]): [str(tag) for tag in template.get("tags", [])]
        for templates in load_event_template_library().values()
        for template in templates
    }
    for row in connection.execute(
        """
        SELECT nl.template_id, COALESCE(w.week_number, (
            SELECT ew.week_number FROM events near
            INNER JOIN weeks ew ON ew.id = near.week_id
            WHERE near.season_id = e.season_id AND near.id < e.id
            ORDER BY near.id DESC LIMIT 1
        ), 0) AS week_number
        FROM narrative_log nl
        INNER JOIN events e ON e.id = nl.event_id
        LEFT JOIN weeks w ON w.id = e.week_id
        WHERE e.season_id = ? AND nl.template_id IS NOT NULL
        ORDER BY nl.id ASC;
        """,
        (season_id,),
    ).fetchall():
        template_id = str(row["template_id"])
        _mark_template_used(
            season_id=season_id,
            template_id=template_id,
            current_week=int(row["week_number"]),
            tags=tags_by_id.get(template_id, []),
        )


def _narrate(
    event: Event,
    *,
    category: str,
    context: dict[str, Any],
    history: SeasonHistory,
    houseguest_lookup: Mapping[int, Houseguest] | None,
    speaker_id: int | None,
    connection: sqlite3.Connection | None,
    rng: Random,
    persist: bool,
    allow_fallback: bool,
    rules: SeasonRules | None,
) -> EventNarrativeResult:
    """Pick, render and store one line."""
    templates = load_event_template_library().get(category, [])
    if not templates:
        raise ValueError(f"No event templates configured for category '{category}'.")
    continuity = build_continuity_context(
        event, connection=connection, houseguest_lookup=houseguest_lookup, history=history
    )
    context.update(_first_name_variables(context, houseguest_lookup))
    context.update(continuity)
    context.update(derive_emotional_state(event))
    context.update(_shared_signals(event, history=history, connection=connection, rules=rules))
    selected = _select_template(
        season_id=event.season_id,
        current_week=history.week_number,
        templates=templates,
        context=context,
        rng=rng,
        allow_fallback=allow_fallback,
    )
    text = _render_template(resolve_continuity_placeholders(str(selected.get("text", "")), continuity), context)
    state_changes = extract_state_changes(selected)
    if persist and connection is not None:
        _insert_narrative_log(
            connection=connection,
            event_id=event.id,
            week_id=event.week_id,
            houseguest_id=speaker_id,
            narrative_type="confessional" if speaker_id is not None else "commentary",
            content=text,
            source="template",
            template_id=str(selected.get("id", "")),
            template_category=category,
        )
    return EventNarrativeResult(
        text=text,
        template_id=str(selected.get("id", "")),
        category=category,
        tier=str(selected.get("tier", "fallback")),
        state_changes=state_changes,
        ripple_payload=build_ripple_payload(state_changes),
        continuity=continuity,
    )


def generate_event_narrative(
    event: Event,
    *,
    houseguest_lookup: Mapping[int, Houseguest] | None = None,
    connection: sqlite3.Connection | None = None,
    rng: Random,
    persist: bool = True,
    allow_fallback: bool = True,
    rules: SeasonRules | None = None,
) -> EventNarrativeResult:
    """Generate one event commentary line through the rule-based engine.

    With `allow_fallback=False`, raises NoFreshTemplateError instead of filling
    the space with a generic line.
    """
    history = SeasonHistory(event, connection)
    conditions, variables = _event_context(event, houseguest_lookup=houseguest_lookup, history=history)
    return _narrate(
        event,
        category=category_for_event(event),
        context={**conditions, **variables},
        history=history,
        houseguest_lookup=houseguest_lookup,
        speaker_id=None,
        connection=connection,
        rng=rng,
        persist=persist,
        allow_fallback=allow_fallback,
        rules=rules,
    )


def generate_diary_confessional(
    houseguest: Houseguest,
    event: Event,
    *,
    houseguest_lookup: Mapping[int, Houseguest] | None = None,
    connection: sqlite3.Connection | None = None,
    rng: Random,
    persist: bool = True,
    allow_fallback: bool = True,
    rules: SeasonRules | None = None,
) -> EventNarrativeResult:
    """Generate one diary-room line through the rule-based engine."""
    history = SeasonHistory(event, connection)
    conditions, variables = _diary_context(houseguest, event, houseguest_lookup, history)
    return _narrate(
        event,
        category="diary_room",
        context={**conditions, **variables},
        history=history,
        houseguest_lookup=houseguest_lookup or {houseguest.id: houseguest},
        speaker_id=houseguest.id,
        connection=connection,
        rng=rng,
        persist=persist,
        allow_fallback=allow_fallback,
        rules=rules,
    )


def clear_template_cooldowns() -> None:
    """Reset in-memory event-engine state trackers (test helper)."""
    _COOLDOWN_TRACKER.clear()
    _TAG_COOLDOWN_TRACKER.clear()
    _SEASON_TEMPLATE_USAGE.clear()
    _LAST_TEMPLATE.clear()


__all__ = [
    "EventNarrativeResult",
    "NoFreshTemplateError",
    "category_for_event",
    "clear_template_cooldowns",
    "generate_diary_confessional",
    "generate_event_narrative",
    "load_event_template_library",
    "rebuild_season_template_state",
    "reset_season_template_state",
    "validate_event_templates",
]
