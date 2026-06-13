"""Section 49 tests: Phase-2A condition/variable signals.

Covers:
- season_phase derivation across representative week/active-count cases
- house_size exposure in context
- archetype signals from houseguest_lookup (competition, nomination, eviction)
- threat_level signal (reads from Houseguest.threat_heat)
- template gating on new signals (selected when matching, not selected when not)
- full library validates with zero errors after adding new seed templates
"""

from __future__ import annotations

import random
from typing import Any

import pytest

import backend.app.engine.event_engine as event_engine
from backend.app.engine.event_engine import (
    _competition_context,  # noqa: PLC2701
    _compute_season_phase,  # noqa: PLC2701
    _compute_threat_level,  # noqa: PLC2701
    _eviction_context,  # noqa: PLC2701
    _houseguest_archetype,  # noqa: PLC2701
    _houseguest_threat_level,  # noqa: PLC2701
    _nomination_context,  # noqa: PLC2701
    _select_template,  # noqa: PLC2701
    clear_template_cooldowns,
    load_event_template_library,
    validate_event_templates,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_attributes(houseguest_id: int) -> AttributeSet:
    """Return a complete baseline AttributeSet with all values at 50."""
    return AttributeSet(
        attributes={
            name: Attribute(
                houseguest_id=houseguest_id,
                stat_name=name,
                base_value=50,
                current_value=50.0,
            )
            for name in AttributeName
        }
    )


def _make_houseguest(
    houseguest_id: int,
    name: str = "Alice",
    archetype: str = "Strategist",
    threat_heat: float = 0.0,
) -> Houseguest:
    """Build a minimal Houseguest for testing."""
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=name,
        age=25,
        hometown="Somewhere",
        occupation="Analyst",
        archetype=archetype,
        threat_heat=threat_heat,
        attributes=_make_attributes(houseguest_id),
    )


def _make_event(
    event_type: EventType,
    data: dict[str, Any] | None = None,
    involved: list[int] | None = None,
) -> Event:
    """Build a minimal Event for testing."""
    return Event(
        id=1,
        season_id=1,
        week_id=None,
        day_number=1,
        event_type=event_type,
        description="test event",
        involved_houseguests=involved or [],
        data=data or {},
    )


def _minimal_template(
    template_id: str,
    category: str,
    conditions: dict[str, Any],
    text: str,
    tier: str = "specific",
    priority: int = 90,
) -> dict[str, Any]:
    """Return a fully-formed template dict for use with _select_template."""
    return {
        "id": template_id,
        "tier": tier,
        "priority": priority,
        "cooldown_weeks": 0,
        "tag_cooldown_weeks": 0,
        "tags": [],
        "conditions": conditions,
        "continuity_refs": [],
        "state_changes": [],
        "text": text,
        "category": category,
        "_source_file": "test",
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_engine_state() -> None:
    """Isolate cooldown/cache state across tests."""
    clear_template_cooldowns()
    event_engine._TEMPLATE_CACHE = None  # noqa: SLF001
    event_engine._LIBRARY_VALIDATED = False  # noqa: SLF001
    yield
    event_engine._TEMPLATE_CACHE = None  # noqa: SLF001
    event_engine._LIBRARY_VALIDATED = False  # noqa: SLF001


# ---------------------------------------------------------------------------
# 1. season_phase derivation
# ---------------------------------------------------------------------------


class TestSeasonPhase:
    """_compute_season_phase must return the correct phase for each boundary."""

    def test_premiere_when_week_is_1(self) -> None:
        # week <= 1 always means premiere regardless of house size
        assert _compute_season_phase(week_number=1, active_count=16) == "premiere"

    def test_premiere_when_week_is_0(self) -> None:
        # week 0 is a safe fallback (DB miss), still premiere
        assert _compute_season_phase(week_number=0, active_count=16) == "premiere"

    def test_finale_when_three_active(self) -> None:
        # active <= 3 -> finale (week > 1)
        assert _compute_season_phase(week_number=10, active_count=3) == "finale"

    def test_finale_beats_late(self) -> None:
        # active = 3 should return finale not late
        assert _compute_season_phase(week_number=8, active_count=3) == "finale"

    def test_late_when_five_active(self) -> None:
        # active = 5, week > 1 -> late
        assert _compute_season_phase(week_number=8, active_count=5) == "late"

    def test_late_when_four_active(self) -> None:
        # active = 4, week > 1 -> late (<=5 but >3)
        assert _compute_season_phase(week_number=9, active_count=4) == "late"

    def test_jury_when_nine_active(self) -> None:
        # active = 9, week > 3 -> jury
        assert _compute_season_phase(week_number=7, active_count=9) == "jury"

    def test_jury_when_six_active(self) -> None:
        # active = 6, week > 1 -> jury (<=9 but >5)
        assert _compute_season_phase(week_number=5, active_count=6) == "jury"

    def test_early_when_week_two_large_house(self) -> None:
        # week <= 3, active > 9 -> early
        assert _compute_season_phase(week_number=2, active_count=14) == "early"

    def test_early_when_week_three_large_house(self) -> None:
        # week = 3 is still early
        assert _compute_season_phase(week_number=3, active_count=12) == "early"

    def test_mid_week_four_large_house(self) -> None:
        # week 4, active > 9 -> mid
        assert _compute_season_phase(week_number=4, active_count=11) == "mid"

    def test_mid_week_five_large_house(self) -> None:
        assert _compute_season_phase(week_number=5, active_count=10) == "mid"

    def test_jury_beats_early(self) -> None:
        # If active <= 9 but week <= 3, jury should win over early
        # (the spec says finale/late/jury win over early/mid)
        result = _compute_season_phase(week_number=2, active_count=8)
        assert result == "jury"


# ---------------------------------------------------------------------------
# 2. threat_level computation
# ---------------------------------------------------------------------------


class TestThreatLevel:
    """_compute_threat_level must map heat to low/medium/high correctly."""

    def test_zero_heat_is_low(self) -> None:
        assert _compute_threat_level(0.0) == "low"

    def test_below_33_is_low(self) -> None:
        assert _compute_threat_level(32.9) == "low"

    def test_exactly_33_is_medium(self) -> None:
        assert _compute_threat_level(33.0) == "medium"

    def test_mid_range_is_medium(self) -> None:
        assert _compute_threat_level(50.0) == "medium"

    def test_below_66_is_medium(self) -> None:
        assert _compute_threat_level(65.9) == "medium"

    def test_exactly_66_is_high(self) -> None:
        assert _compute_threat_level(66.0) == "high"

    def test_max_heat_is_high(self) -> None:
        assert _compute_threat_level(100.0) == "high"


# ---------------------------------------------------------------------------
# 3. houseguest_archetype / threat_level helpers
# ---------------------------------------------------------------------------


class TestHouseguestHelpers:
    """_houseguest_archetype and _houseguest_threat_level must handle lookups gracefully."""

    def test_archetype_lowercased(self) -> None:
        hg = _make_houseguest(1, archetype="Strategist")
        result = _houseguest_archetype({1: hg}, 1)
        assert result == "strategist"

    def test_archetype_missing_id_returns_unknown(self) -> None:
        hg = _make_houseguest(1)
        result = _houseguest_archetype({1: hg}, 99)
        assert result == "unknown"

    def test_archetype_none_id_returns_unknown(self) -> None:
        result = _houseguest_archetype({}, None)
        assert result == "unknown"

    def test_archetype_none_lookup_returns_unknown(self) -> None:
        result = _houseguest_archetype(None, 1)
        assert result == "unknown"

    def test_threat_level_from_heat(self) -> None:
        hg_low = _make_houseguest(1, threat_heat=10.0)
        hg_mid = _make_houseguest(2, threat_heat=50.0)
        hg_high = _make_houseguest(3, threat_heat=80.0)
        assert _houseguest_threat_level({1: hg_low}, 1) == "low"
        assert _houseguest_threat_level({2: hg_mid}, 2) == "medium"
        assert _houseguest_threat_level({3: hg_high}, 3) == "high"

    def test_threat_level_missing_id_returns_medium(self) -> None:
        # Unknown houseguest falls back to medium (safe default)
        result = _houseguest_threat_level({}, 99)
        assert result == "medium"

    def test_threat_level_none_lookup_returns_medium(self) -> None:
        result = _houseguest_threat_level(None, 1)
        assert result == "medium"


# ---------------------------------------------------------------------------
# 4. per-category archetype signals in context builders
# ---------------------------------------------------------------------------


class TestCategoryArchetypeSignals:
    """Context builders must include archetype and threat_level keys for their category."""

    def test_competition_context_includes_winner_archetype(self) -> None:
        hg = _make_houseguest(1, name="Jordan", archetype="Athlete")
        event = _make_event(
            EventType.COMPETITION,
            data={"winner_id": 1, "runner_up_id": 2, "winner_probability": 0.6},
        )
        conds, variables = _competition_context(event, {1: hg})
        assert conds["winner_archetype"] == "athlete"
        assert variables["winner_archetype"] == "athlete"

    def test_competition_context_missing_runner_up_is_unknown(self) -> None:
        hg = _make_houseguest(1, archetype="Athlete")
        event = _make_event(EventType.COMPETITION, data={"winner_id": 1, "runner_up_id": 99})
        conds, _ = _competition_context(event, {1: hg})
        assert conds["runner_up_archetype"] == "unknown"

    def test_competition_context_includes_winner_threat_level(self) -> None:
        hg = _make_houseguest(1, threat_heat=75.0)
        event = _make_event(EventType.COMPETITION, data={"winner_id": 1})
        conds, variables = _competition_context(event, {1: hg})
        assert conds["winner_threat_level"] == "high"
        assert variables["winner_threat_level"] == "high"

    def test_nomination_context_includes_hoh_archetype(self) -> None:
        hg = _make_houseguest(1, name="Alex", archetype="Floater")
        event = _make_event(
            EventType.NOMINATION,
            data={"hoh_id": 1, "nominee_ids": [2, 3], "nomination_style": "strategic"},
        )
        conds, variables = _nomination_context(event, {1: hg})
        assert conds["hoh_archetype"] == "floater"
        assert variables["hoh_archetype"] == "floater"

    def test_nomination_context_includes_hoh_threat_level(self) -> None:
        hg = _make_houseguest(1, threat_heat=10.0)
        event = _make_event(EventType.NOMINATION, data={"hoh_id": 1, "nominee_ids": [2, 3]})
        conds, _ = _nomination_context(event, {1: hg})
        assert conds["hoh_threat_level"] == "low"

    def test_eviction_context_includes_evicted_archetype(self) -> None:
        hg = _make_houseguest(5, name="Sam", archetype="Villain")
        event = _make_event(
            EventType.EVICTION,
            data={"evicted_id": 5, "vote_tally": {"5": 4, "6": 0}},
        )
        conds, variables = _eviction_context(event, {5: hg})
        assert conds["evicted_archetype"] == "villain"
        assert variables["evicted_archetype"] == "villain"

    def test_eviction_context_includes_evicted_threat_level(self) -> None:
        hg = _make_houseguest(5, threat_heat=70.0)
        event = _make_event(EventType.EVICTION, data={"evicted_id": 5})
        conds, variables = _eviction_context(event, {5: hg})
        assert conds["evicted_threat_level"] == "high"
        assert variables["evicted_threat_level"] == "high"

    def test_eviction_context_unknown_hg_no_crash(self) -> None:
        # No lookup at all — should return "unknown" / "medium" defaults
        event = _make_event(EventType.EVICTION, data={"evicted_id": 99})
        conds, _ = _eviction_context(event, {})
        assert conds["evicted_archetype"] == "unknown"
        assert conds["evicted_threat_level"] == "medium"


# ---------------------------------------------------------------------------
# 5. house_size is exposed (via generate_event_narrative merged context)
# We test this via _select_template with a manually built context that includes
# house_size, confirming it gates templates correctly.
# ---------------------------------------------------------------------------


class TestHouseSizeSignal:
    """house_size must gate templates when present in context."""

    def test_house_size_gates_template(self) -> None:
        templates = [
            _minimal_template(
                "small_house",
                "competition",
                conditions={"house_size": {"lte": 5}},
                text="Small house win.",
                priority=90,
            ),
            _minimal_template(
                "fallback",
                "competition",
                conditions={},
                text="Generic win.",
                tier="fallback",
                priority=10,
            ),
        ]
        # house_size = 4 -> small_house should be selected
        selected = _select_template(
            season_id=1,
            current_week=5,
            templates=templates,
            context={"house_size": 4},
            rng=random.Random(1),
        )
        assert selected["id"] == "small_house"

    def test_house_size_not_matching_falls_back(self) -> None:
        templates = [
            _minimal_template(
                "small_house",
                "competition",
                conditions={"house_size": {"lte": 5}},
                text="Small house win.",
                priority=90,
            ),
            _minimal_template(
                "fallback",
                "competition",
                conditions={},
                text="Generic win.",
                tier="fallback",
                priority=10,
            ),
        ]
        # house_size = 10 -> small_house does NOT match, fallback selected
        selected = _select_template(
            season_id=1,
            current_week=5,
            templates=templates,
            context={"house_size": 10},
            rng=random.Random(1),
        )
        assert selected["id"] == "fallback"


# ---------------------------------------------------------------------------
# 6. Template gated on winner_threat_level: high selects when high, not when low
# ---------------------------------------------------------------------------


class TestThreatLevelGating:
    """Templates gated on winner_threat_level must only fire when the level matches."""

    def _make_templates(self) -> list[dict[str, Any]]:
        return [
            _minimal_template(
                "feared_player",
                "competition",
                conditions={"winner_threat_level": {"eq": "high"}},
                text="Feared player wins.",
                priority=95,
            ),
            _minimal_template(
                "generic_win",
                "competition",
                conditions={},
                text="Someone wins.",
                tier="fallback",
                priority=10,
            ),
        ]

    def test_high_threat_selects_specific_template(self) -> None:
        templates = self._make_templates()
        selected = _select_template(
            season_id=1,
            current_week=3,
            templates=templates,
            context={"winner_threat_level": "high", "is_dominant": True},
            rng=random.Random(42),
        )
        assert selected["id"] == "feared_player"

    def test_low_threat_does_not_select_high_threat_template(self) -> None:
        templates = self._make_templates()
        selected = _select_template(
            season_id=1,
            current_week=3,
            templates=templates,
            context={"winner_threat_level": "low", "is_dominant": True},
            rng=random.Random(42),
        )
        assert selected["id"] == "generic_win"

    def test_medium_threat_does_not_select_high_threat_template(self) -> None:
        templates = self._make_templates()
        selected = _select_template(
            season_id=2,
            current_week=3,
            templates=templates,
            context={"winner_threat_level": "medium"},
            rng=random.Random(7),
        )
        assert selected["id"] == "generic_win"


# ---------------------------------------------------------------------------
# 7. season_phase gating
# ---------------------------------------------------------------------------


class TestSeasonPhaseGating:
    """Templates gated on season_phase must select correctly."""

    def test_jury_phase_template_selected_in_jury(self) -> None:
        templates = [
            _minimal_template(
                "jury_blindside",
                "eviction",
                conditions={"season_phase": {"eq": "jury"}, "vote_style": {"eq": "blindside"}},
                text="Jury blindside.",
                priority=96,
            ),
            _minimal_template(
                "fallback",
                "eviction",
                conditions={},
                text="Generic eviction.",
                tier="fallback",
                priority=10,
            ),
        ]
        context = {"season_phase": "jury", "vote_style": "blindside"}
        selected = _select_template(
            season_id=1,
            current_week=6,
            templates=templates,
            context=context,
            rng=random.Random(1),
        )
        assert selected["id"] == "jury_blindside"

    def test_jury_phase_template_not_selected_outside_jury(self) -> None:
        templates = [
            _minimal_template(
                "jury_blindside",
                "eviction",
                conditions={"season_phase": {"eq": "jury"}, "vote_style": {"eq": "blindside"}},
                text="Jury blindside.",
                priority=96,
            ),
            _minimal_template(
                "fallback",
                "eviction",
                conditions={},
                text="Generic eviction.",
                tier="fallback",
                priority=10,
            ),
        ]
        context = {"season_phase": "early", "vote_style": "blindside"}
        selected = _select_template(
            season_id=1,
            current_week=2,
            templates=templates,
            context=context,
            rng=random.Random(1),
        )
        assert selected["id"] == "fallback"


# ---------------------------------------------------------------------------
# 8. Full library validates with zero errors
# ---------------------------------------------------------------------------


def test_full_library_validates_with_zero_errors() -> None:
    """The shipped template library (existing + new seed templates) must validate cleanly."""
    library = load_event_template_library(force_reload=True)
    errors = validate_event_templates(template_library=library)
    assert errors == [], "Library validation failed:\n" + "\n".join(errors)


def test_full_library_has_new_seed_templates() -> None:
    """Verify the new Phase-2A seed templates are present in the loaded library."""
    library = load_event_template_library(force_reload=True)
    comp_ids = {t["id"] for t in library.get("competition", [])}
    nom_ids = {t["id"] for t in library.get("nomination", [])}
    evict_ids = {t["id"] for t in library.get("eviction", [])}

    assert "comp_specific_feared_player_flexes" in comp_ids
    assert "comp_specific_finale_endgame" in comp_ids
    assert "nom_specific_strategist_hoh" in nom_ids
    assert "nom_specific_repeat_nominee" in nom_ids
    assert "evict_specific_jury_blindside" in evict_ids
    assert "evict_specific_high_threat_evicted" in evict_ids


def test_library_template_count_increased() -> None:
    """Total template count must be at least 41 (35 existing + 6 new seed templates)."""
    library = load_event_template_library(force_reload=True)
    total = sum(len(templates) for templates in library.values())
    assert total >= 41, f"Expected at least 41 templates, got {total}"
