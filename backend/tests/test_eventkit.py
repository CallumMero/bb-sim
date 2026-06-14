"""Tests for scripts/eventkit.py — the event template authoring toolkit.

These tests import the subcommand functions directly (no subprocess shelling out).
The module is loaded by inserting the repo root onto sys.path so PYTHONPATH= is not
required at import time when pytest is run from the repo root.
"""

from __future__ import annotations

import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Ensure repo root is importable when pytest is invoked from the repo root.
# ---------------------------------------------------------------------------
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# Import eventkit functions directly.
from scripts.eventkit import (  # noqa: E402
    cmd_coverage,
    cmd_lint,
    cmd_preview,
    cmd_stats,
    cmd_validate,
)
from backend.app.engine.event_engine import load_event_template_library  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _bad_template_library() -> dict:
    """Return a minimal library containing one deliberately broken template."""
    return {
        "competition": [
            {
                "id": "bad_unknown_condition",
                "tier": "specific",
                "priority": 10,
                "text": "Some text",
                "conditions": {"totally_fake_key": True},  # unknown condition key
                "cooldown_weeks": 0,
                "tag_cooldown_weeks": 0,
                "tags": [],
                "continuity_refs": [],
                "state_changes": [],
                "category": "competition",
                "_source_file": "competition/test.json",
            },
            {
                # Duplicate id for dup-id test
                "id": "bad_unknown_condition",
                "tier": "fallback",
                "priority": 5,
                "text": "Fallback line",
                "conditions": {},
                "cooldown_weeks": 0,
                "tag_cooldown_weeks": 0,
                "tags": [],
                "continuity_refs": [],
                "state_changes": [],
                "category": "competition",
                "_source_file": "competition/test.json",
            },
        ]
    }


# ---------------------------------------------------------------------------
# 1. validate — clean library
# ---------------------------------------------------------------------------

class TestValidateClean:
    """validate should pass with 0 errors on the real library."""

    def test_validate_real_library_is_clean(self) -> None:
        errors = cmd_validate(echo=False)
        assert errors == [], f"Expected clean library but got errors: {errors}"

    def test_validate_returns_list(self) -> None:
        result = cmd_validate(echo=False)
        assert isinstance(result, list)


# ---------------------------------------------------------------------------
# 2. validate — injected bad template
# ---------------------------------------------------------------------------

class TestValidateBadTemplate:
    """validate should report errors when a bad library is injected."""

    def test_validate_detects_unknown_condition_key(self) -> None:
        from backend.app.engine.event_engine import validate_event_templates
        bad_lib = _bad_template_library()
        errors = validate_event_templates(template_library=bad_lib)
        assert len(errors) > 0, "Expected at least one error for unknown condition key"

    def test_validate_detects_duplicate_id(self) -> None:
        from backend.app.engine.event_engine import validate_event_templates
        bad_lib = _bad_template_library()
        errors = validate_event_templates(template_library=bad_lib)
        dup_errors = [e for e in errors if "duplicate" in e.lower()]
        assert len(dup_errors) > 0, "Expected a duplicate-id error"

    def test_validate_detects_missing_mandatory_categories(self) -> None:
        from backend.app.engine.event_engine import validate_event_templates
        # A library with only one category will be missing all mandatory ones.
        minimal_lib: dict = {}
        errors = validate_event_templates(template_library=minimal_lib)
        missing_errors = [e for e in errors if "missing required category" in e]
        assert len(missing_errors) >= 6, (
            f"Expected >= 6 missing-category errors, got {len(missing_errors)}: {missing_errors}"
        )


# ---------------------------------------------------------------------------
# 3. preview — known context selects expected template
# ---------------------------------------------------------------------------

class TestPreview:
    """preview should select and render the highest-priority matching template."""

    def test_preview_comp_upset_selects_upset_template(self) -> None:
        result = cmd_preview(
            category="competition",
            context={
                "is_upset": True,
                "is_dominant": False,
                "is_moderate": False,
                "is_close_finish": False,
                "winner_name": "Jordan",
                "runner_up_name": "Tyler",
                "winner_prob": 8.0,
                "runner_up_prob": 62.0,
                "comp_type": "HOH",
                "category": "competition",
                "winner_threat_level": "low",
                "winner_archetype": "floater",
                "runner_up_archetype": "comp_beast",
                "season_phase": "mid",
                "house_size": 10,
                "continuity_last_evicted_name": "Rachel",
                "continuity_last_hoh_name": "Tyler",
                "continuity_previous_event_type": "eviction",
                "continuity_current_week_number": 5,
                "emotion_tension": 0.8,
                "emotion_confidence": 0.3,
                "emotion_momentum": 0.4,
                "emotion_tone": "high-stakes",
            },
            seed=42,
            echo=False,
        )
        assert "error" not in result
        assert result["template_id"] == "comp_specific_upset"
        assert result["tier"] == "specific"
        assert "Jordan" in result["text"]

    def test_preview_returns_rendered_text(self) -> None:
        result = cmd_preview(
            category="eviction",
            preset="evict_jury_blindside",
            seed=42,
            echo=False,
        )
        assert "error" not in result
        assert len(result["text"]) > 0
        assert "{" not in result["text"], "Unresolved placeholders found in rendered text"

    def test_preview_with_preset_comp_upset(self) -> None:
        result = cmd_preview(
            category="competition",
            preset="comp_upset",
            seed=42,
            echo=False,
        )
        assert "error" not in result
        assert result["tier"] in ("specific", "standard", "fallback")

    def test_preview_warns_on_unknown_context_key(self) -> None:
        result = cmd_preview(
            category="competition",
            context={"totally_unknown_key": "xyz", "winner_name": "Test"},
            seed=42,
            echo=False,
        )
        # Should still succeed (not error), but produce a warning.
        assert "error" not in result
        assert any("totally_unknown_key" in w for w in result.get("warnings", []))

    def test_preview_invalid_category_returns_error(self) -> None:
        result = cmd_preview(
            category="nonexistent_category_xyz",
            context={},
            echo=False,
        )
        assert "error" in result

    def test_preview_eviction_fallback_for_no_match(self) -> None:
        # Provide a context that matches nothing specific — should fall back.
        result = cmd_preview(
            category="eviction",
            context={
                "vote_style": "close",
                "evicted_name": "Sam",
                "vote_count_for": 3,
                "vote_count_against": 3,
                "total_voters": 6,
            },
            seed=42,
            echo=False,
        )
        assert "error" not in result
        assert "Sam" in result["text"]


# ---------------------------------------------------------------------------
# 4. coverage — structure and black-hole flagging
# ---------------------------------------------------------------------------

class TestCoverage:
    """coverage should return a structured dict and flag thin spots."""

    def test_coverage_returns_dict(self) -> None:
        result = cmd_coverage(echo=False)
        assert isinstance(result, dict)

    def test_coverage_has_all_categories(self) -> None:
        library = load_event_template_library()
        result = cmd_coverage(echo=False)
        for cat in library:
            assert cat in result, f"Category '{cat}' missing from coverage report"

    def test_coverage_flags_at_least_one_black_hole(self) -> None:
        result = cmd_coverage(echo=False)
        found_black_hole = False
        for _cat, cat_report in result.items():
            for _key, key_report in cat_report.items():
                for _val, counts in key_report.items():
                    if counts["specific"] + counts["standard"] == 0:
                        found_black_hole = True
                        break
                if found_black_hole:
                    break
            if found_black_hole:
                break
        assert found_black_hole, (
            "Expected at least one black hole (situation covered only by fallback) but found none."
        )

    def test_coverage_counts_are_nonnegative_ints(self) -> None:
        result = cmd_coverage(echo=False)
        for _cat, cat_report in result.items():
            for _key, key_report in cat_report.items():
                for _val, counts in key_report.items():
                    for tier, count in counts.items():
                        assert isinstance(count, int) and count >= 0, (
                            f"Count for tier '{tier}' should be a non-negative int, got {count!r}"
                        )

    def test_coverage_competition_has_condition_keys(self) -> None:
        result = cmd_coverage(echo=False)
        competition = result.get("competition", {})
        # competition should have at least is_upset and season_phase tracked
        assert "is_upset" in competition
        assert "season_phase" in competition

    def test_coverage_competition_season_phase_has_all_values(self) -> None:
        result = cmd_coverage(echo=False)
        competition = result.get("competition", {})
        season_phase = competition.get("season_phase", {})
        expected_phases = {"premiere", "early", "mid", "jury", "late", "finale"}
        assert expected_phases.issubset(set(season_phase.keys())), (
            f"Missing season_phase values. Found: {set(season_phase.keys())}"
        )


# ---------------------------------------------------------------------------
# 5. stats — correct counts
# ---------------------------------------------------------------------------

class TestStats:
    """stats should return correct counts matching the real library."""

    def test_stats_total_matches_library(self) -> None:
        library = load_event_template_library()
        expected_total = sum(len(templates) for templates in library.values())
        result = cmd_stats(echo=False)
        assert result["total"] == expected_total, (
            f"stats total {result['total']} != library total {expected_total}"
        )

    def test_stats_per_category_counts_correct(self) -> None:
        library = load_event_template_library()
        result = cmd_stats(echo=False)
        for cat, templates in library.items():
            assert result["per_category"].get(cat) == len(templates), (
                f"Category '{cat}': expected {len(templates)}, got {result['per_category'].get(cat)}"
            )

    def test_stats_tier_counts_sum_to_total(self) -> None:
        result = cmd_stats(echo=False)
        tier_sum = sum(result["per_tier"].values())
        assert tier_sum == result["total"], (
            f"Tier counts sum ({tier_sum}) != total ({result['total']})"
        )

    def test_stats_has_target_and_progress(self) -> None:
        result = cmd_stats(echo=False)
        assert result["target"] == 350
        assert 0.0 <= result["progress_pct"] <= 100.0

    def test_stats_per_tag_is_nonempty(self) -> None:
        result = cmd_stats(echo=False)
        assert len(result["per_tag"]) > 0

    def test_stats_all_tiers_present(self) -> None:
        result = cmd_stats(echo=False)
        for tier in ("specific", "standard", "fallback"):
            assert tier in result["per_tier"], f"Tier '{tier}' missing from stats"


# ---------------------------------------------------------------------------
# 6. lint — structural checks
# ---------------------------------------------------------------------------

class TestLint:
    """lint should run without errors and report correct structure."""

    def test_lint_returns_dict_with_expected_keys(self) -> None:
        result = cmd_lint(echo=False)
        assert "duplicate_ids" in result
        assert "impossible_conditions" in result
        assert "near_duplicate_text" in result
        assert "unused_tags" in result

    def test_lint_no_duplicates_in_clean_library(self) -> None:
        result = cmd_lint(echo=False)
        assert result["duplicate_ids"] == {}, (
            f"Clean library should have no duplicate ids, found: {result['duplicate_ids']}"
        )

    def test_lint_no_impossible_conditions_in_clean_library(self) -> None:
        result = cmd_lint(echo=False)
        assert result["impossible_conditions"] == [], (
            f"Clean library should have no impossible conditions, found: {result['impossible_conditions']}"
        )

    def test_lint_no_near_duplicates_in_clean_library(self) -> None:
        result = cmd_lint(echo=False)
        assert result["near_duplicate_text"] == [], (
            f"Clean library should have no near-duplicate text, found: {result['near_duplicate_text']}"
        )

    def test_lint_unused_tags_is_list(self) -> None:
        result = cmd_lint(echo=False)
        assert isinstance(result["unused_tags"], list)

    def test_lint_detects_impossible_condition(self) -> None:
        """Inject a template with eq+neq on same key and same value."""
        from scripts.eventkit import _conditions_are_contradictory
        impossible = {"vote_style": {"eq": "blindside", "neq": "blindside"}}
        assert _conditions_are_contradictory(impossible) is True

    def test_lint_detects_contradictory_range(self) -> None:
        from scripts.eventkit import _conditions_are_contradictory
        # gt 5 and lt 3 is impossible
        contradictory = {"some_count": {"gt": 5, "lt": 3}}
        assert _conditions_are_contradictory(contradictory) is True

    def test_lint_valid_condition_not_flagged(self) -> None:
        from scripts.eventkit import _conditions_are_contradictory
        valid = {"vote_style": "blindside"}
        assert _conditions_are_contradictory(valid) is False
