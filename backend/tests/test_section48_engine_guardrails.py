"""Section 48 tests: engine guardrails (P1-A allowlists, P1-B startup validation, P1-C per-season reset)."""

from __future__ import annotations

import pytest
import backend.app.engine.event_engine as event_engine
from backend.app.engine.event_engine import (
    clear_template_cooldowns,
    reset_season_template_state,
    validate_event_templates,
)


@pytest.fixture(autouse=True)
def _reset_engine_state() -> None:
    """Keep event-engine in-memory state isolated across tests."""
    clear_template_cooldowns()
    # Also clear the template cache so allowlist tests with invalid templates
    # do not bleed into other tests.
    event_engine._TEMPLATE_CACHE = None  # noqa: SLF001
    event_engine._LIBRARY_VALIDATED = False  # noqa: SLF001
    yield
    event_engine._TEMPLATE_CACHE = None  # noqa: SLF001
    event_engine._LIBRARY_VALIDATED = False  # noqa: SLF001


def _minimal_library(
    category: str,
    conditions: dict,
    text: str,
) -> dict:
    """Build a minimal single-template library for validation tests."""
    return {
        category: [
            {
                "id": f"{category}_test_1",
                "tier": "fallback",
                "priority": 10,
                "cooldown_weeks": 0,
                "tag_cooldown_weeks": 0,
                "tags": [],
                "conditions": conditions,
                "state_changes": [],
                "continuity_refs": [],
                "text": text,
                "category": category,
                "_source_file": "test",
            }
        ]
    }


def _allowlist_errors_only(errors: list[str]) -> list[str]:
    """Filter to only allowlist errors, ignoring missing-category structural errors."""
    return [e for e in errors if "unknown condition key" in e or "unknown text variable" in e]


# ---------------------------------------------------------------------------
# P1-A: Author-mistake allowlists
# ---------------------------------------------------------------------------


def test_unknown_condition_key_fails_validation() -> None:
    """A template with a condition key not in the allowlist must fail validation."""
    library = _minimal_library(
        category="competition",
        conditions={"is_blindside": True},  # not a valid competition condition key
        text="{winner_name} wins.",
    )
    errors = validate_event_templates(template_library=library)
    allowlist_errors = _allowlist_errors_only(errors)
    assert allowlist_errors, "Expected validation errors for unknown condition key"
    assert any("is_blindside" in e for e in allowlist_errors), f"Expected 'is_blindside' in errors: {allowlist_errors}"
    assert any("competition_test_1" in e for e in allowlist_errors)


def test_unknown_text_variable_fails_validation() -> None:
    """A template with an unknown {placeholder} in text must fail validation."""
    library = _minimal_library(
        category="competition",
        conditions={},
        text="{winner_archtype} wins.",  # typo: 'archtype' is not in competition vars
    )
    errors = validate_event_templates(template_library=library)
    allowlist_errors = _allowlist_errors_only(errors)
    assert allowlist_errors, "Expected validation errors for unknown text variable"
    assert any("winner_archtype" in e for e in allowlist_errors), f"Expected 'winner_archtype' in errors: {allowlist_errors}"
    assert any("competition_test_1" in e for e in allowlist_errors)


def test_unknown_condition_key_error_names_template_and_category() -> None:
    """Validation error must include template id, category, and offending key."""
    library = _minimal_library(
        category="eviction",
        conditions={"is_blindside": True},  # unknown in eviction; vote_style is valid
        text="{evicted_name} leaves.",
    )
    errors = validate_event_templates(template_library=library)
    allowlist_errors = _allowlist_errors_only(errors)
    assert any("eviction_test_1" in e for e in allowlist_errors)
    assert any("eviction" in e for e in allowlist_errors)
    assert any("is_blindside" in e for e in allowlist_errors)


def test_valid_templates_pass_allowlist_validation() -> None:
    """All 35 shipped templates must pass the full allowlist validation."""
    library = event_engine.load_event_template_library(force_reload=True)
    errors = validate_event_templates(template_library=library)
    assert errors == [], f"Shipped templates failed allowlist validation: {errors}"


def test_shared_continuity_key_is_valid_condition() -> None:
    """Shared continuity keys must be accepted as valid condition keys in any category."""
    library = _minimal_library(
        category="competition",
        conditions={"continuity_current_week_number": {"gte": 3}},
        text="{winner_name} wins.",
    )
    errors = validate_event_templates(template_library=library)
    # Filter to allowlist errors only; missing-mandatory-category errors are expected
    # in a single-category test library and are not what we are testing here.
    allowlist_errors = _allowlist_errors_only(errors)
    assert allowlist_errors == [], f"Shared continuity condition key should be valid: {allowlist_errors}"


def test_shared_emotion_variable_is_valid_text_variable() -> None:
    """Shared emotion keys must be accepted as valid text variables in any category."""
    library = _minimal_library(
        category="eviction",
        conditions={},
        text="{evicted_name} leaves on a {emotion_tone} night.",
    )
    errors = validate_event_templates(template_library=library)
    allowlist_errors = _allowlist_errors_only(errors)
    assert allowlist_errors == [], f"Shared emotion variable should be valid: {allowlist_errors}"


# ---------------------------------------------------------------------------
# P1-C: Per-season usage reset
# ---------------------------------------------------------------------------


def test_reset_season_template_state_clears_usage_for_that_season() -> None:
    """reset_season_template_state must remove usage entries for the given season."""
    event_engine._SEASON_TEMPLATE_USAGE[(99, "tmpl_a")] = 3  # noqa: SLF001
    event_engine._SEASON_TEMPLATE_USAGE[(99, "tmpl_b")] = 1  # noqa: SLF001
    event_engine._SEASON_TEMPLATE_USAGE[(1, "tmpl_a")] = 5  # noqa: SLF001

    reset_season_template_state(99)

    assert (99, "tmpl_a") not in event_engine._SEASON_TEMPLATE_USAGE  # noqa: SLF001
    assert (99, "tmpl_b") not in event_engine._SEASON_TEMPLATE_USAGE  # noqa: SLF001
    # Season 1 entry must be untouched.
    assert event_engine._SEASON_TEMPLATE_USAGE[(1, "tmpl_a")] == 5  # noqa: SLF001


def test_reset_season_template_state_clears_cooldowns_for_that_season() -> None:
    """reset_season_template_state must remove cooldown entries for the given season."""
    event_engine._COOLDOWN_TRACKER[(99, "tmpl_a")] = 4  # noqa: SLF001
    event_engine._COOLDOWN_TRACKER[(1, "tmpl_a")] = 2  # noqa: SLF001
    event_engine._TAG_COOLDOWN_TRACKER[(99, "shock")] = 3  # noqa: SLF001
    event_engine._TAG_COOLDOWN_TRACKER[(1, "shock")] = 1  # noqa: SLF001

    reset_season_template_state(99)

    assert (99, "tmpl_a") not in event_engine._COOLDOWN_TRACKER  # noqa: SLF001
    assert (99, "shock") not in event_engine._TAG_COOLDOWN_TRACKER  # noqa: SLF001
    # Other season must be untouched.
    assert event_engine._COOLDOWN_TRACKER[(1, "tmpl_a")] == 2  # noqa: SLF001
    assert event_engine._TAG_COOLDOWN_TRACKER[(1, "shock")] == 1  # noqa: SLF001


def test_reset_season_template_state_on_empty_state_is_safe() -> None:
    """reset_season_template_state must not raise when there is nothing to clear."""
    reset_season_template_state(999)  # should not raise
