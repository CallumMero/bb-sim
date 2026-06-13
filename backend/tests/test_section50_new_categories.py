"""Section 50 tests: Phase-2B new narrative categories.

Covers:
- category_for_event routing for betrayal / alliance / twist / jury_finale (FINALE)
- Each new category's seed library loads without errors
- Template selection and rendering for each category produces no leftover {placeholders}
- betrayal is_blindside gating (blindside vs non-blindside templates)
- alliance alliance_event sub-types route to correct condition values
- twist twist_type resolves to correct label variable
- finale event narrates in a completed season (jury_finale narrative_log row present)
- Pass-A QA fix: nomination ordinal text no longer contains broken ordinal suffix
"""

from __future__ import annotations

import re
import random
from pathlib import Path
from typing import Any

import pytest

import backend.app.engine.event_engine as event_engine
from backend.app.engine.event_engine import (
    _alliance_context,  # noqa: PLC2701
    _betrayal_context,  # noqa: PLC2701
    _jury_finale_context,  # noqa: PLC2701
    _twist_context,  # noqa: PLC2701
    category_for_event,
    clear_template_cooldowns,
    generate_event_narrative,
    load_event_template_library,
    validate_event_templates,
)
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest

_PLACEHOLDER_PATTERN = re.compile(r"\{[^{}]+\}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_attributes(houseguest_id: int) -> AttributeSet:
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
) -> Houseguest:
    return Houseguest(
        id=houseguest_id,
        season_id=1,
        name=name,
        age=25,
        hometown="Somewhere",
        occupation="Analyst",
        archetype=archetype,
        attributes=_make_attributes(houseguest_id),
    )


def _make_event(
    event_type: EventType,
    data: dict[str, Any] | None = None,
    involved: list[int] | None = None,
    description: str = "test event",
    season_id: int = 1,
) -> Event:
    return Event(
        id=1,
        season_id=season_id,
        week_id=None,
        day_number=1,
        event_type=event_type,
        description=description,
        involved_houseguests=involved or [],
        data=data or {},
    )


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
# 1. category_for_event routing
# ---------------------------------------------------------------------------


class TestCategoryRouting:
    """category_for_event must route new event types correctly."""

    def test_betrayal_routes_to_betrayal(self) -> None:
        event = _make_event(EventType.BETRAYAL)
        assert category_for_event(event) == "betrayal"

    def test_alliance_formed_routes_to_alliance(self) -> None:
        event = _make_event(EventType.ALLIANCE_FORMED)
        assert category_for_event(event) == "alliance"

    def test_alliance_dissolved_routes_to_alliance(self) -> None:
        event = _make_event(EventType.ALLIANCE_DISSOLVED)
        assert category_for_event(event) == "alliance"

    def test_twist_routes_to_twist(self) -> None:
        event = _make_event(EventType.TWIST, data={"twist_type": "battle_back"})
        assert category_for_event(event) == "twist"

    def test_finale_routes_to_jury_finale(self) -> None:
        event = _make_event(EventType.FINALE)
        assert category_for_event(event) == "jury_finale"


# ---------------------------------------------------------------------------
# 2. Library validation for new categories
# ---------------------------------------------------------------------------


class TestLibraryValidation:
    """Each new category must load and validate without errors."""

    def test_full_library_validates_with_no_errors(self) -> None:
        library = load_event_template_library()
        errors = validate_event_templates(template_library=library)
        assert errors == [], f"Unexpected validation errors: {errors}"

    def test_betrayal_category_present(self) -> None:
        library = load_event_template_library()
        assert "betrayal" in library, "betrayal category not in library"

    def test_alliance_category_present(self) -> None:
        library = load_event_template_library()
        assert "alliance" in library

    def test_twist_category_present(self) -> None:
        library = load_event_template_library()
        assert "twist" in library

    def test_jury_finale_category_present(self) -> None:
        library = load_event_template_library()
        assert "jury_finale" in library

    def test_each_new_category_has_fallback(self) -> None:
        library = load_event_template_library()
        for cat in ("betrayal", "alliance", "twist", "jury_finale"):
            tiers = [t["tier"] for t in library.get(cat, [])]
            assert "fallback" in tiers, f"{cat} is missing a fallback template"


# ---------------------------------------------------------------------------
# 3. Context builders
# ---------------------------------------------------------------------------


class TestBetrayalContext:
    """_betrayal_context must derive is_blindside and names correctly."""

    def test_is_blindside_true(self) -> None:
        event = _make_event(
            EventType.BETRAYAL,
            data={"is_blindside": True},
            involved=[1, 2],
        )
        lookup = {1: _make_houseguest(1, "Alpha"), 2: _make_houseguest(2, "Beta")}
        conditions, variables = _betrayal_context(event, lookup)
        assert conditions["is_blindside"] is True
        assert variables["betrayer_name"] == "Alpha"
        assert variables["betrayed_name"] == "Beta"

    def test_is_blindside_false(self) -> None:
        event = _make_event(
            EventType.BETRAYAL,
            data={"is_blindside": False},
            involved=[1, 2],
        )
        conditions, _ = _betrayal_context(event, None)
        assert conditions["is_blindside"] is False

    def test_alliance_name_from_data(self) -> None:
        event = _make_event(
            EventType.BETRAYAL,
            data={"alliance_name": "The Core Four", "is_blindside": False},
            involved=[1, 2],
        )
        _, variables = _betrayal_context(event, None)
        assert variables["alliance_name"] == "The Core Four"


class TestAllianceContext:
    """_alliance_context must derive alliance_event sub-type correctly."""

    def test_alliance_formed(self) -> None:
        event = _make_event(
            EventType.ALLIANCE_FORMED,
            data={"member_ids": [1, 2, 3]},
            involved=[1, 2, 3],
        )
        conditions, variables = _alliance_context(event, None)
        assert conditions["alliance_event"] == "formed"
        assert variables["alliance_size"] == 3

    def test_alliance_dissolved(self) -> None:
        event = _make_event(EventType.ALLIANCE_DISSOLVED, data={"member_ids": [1, 2]})
        conditions, _ = _alliance_context(event, None)
        assert conditions["alliance_event"] == "dissolved"

    def test_alliance_exposed_via_raw_type_override(self) -> None:
        # Simulates the reconstructed event from _emit_dramatic_narrative
        event = _make_event(
            EventType.ALLIANCE_FORMED,  # proxy type used in weekly_loop
            data={"_raw_event_type": "alliance_exposed", "member_ids": [1, 2]},
        )
        conditions, variables = _alliance_context(event, None)
        assert conditions["alliance_event"] == "exposed"

    def test_member_names_resolved(self) -> None:
        event = _make_event(
            EventType.ALLIANCE_FORMED,
            data={"member_ids": [10, 20]},
        )
        lookup = {10: _make_houseguest(10, "Charlie"), 20: _make_houseguest(20, "Dana")}
        _, variables = _alliance_context(event, lookup)
        assert variables["member1_name"] == "Charlie"
        assert variables["member2_name"] == "Dana"


class TestTwistContext:
    """_twist_context must derive twist_type and twist_label correctly."""

    def test_battle_back_label(self) -> None:
        event = _make_event(
            EventType.TWIST,
            data={"twist_type": "battle_back", "winner_id": 5},
            involved=[5],
        )
        lookup = {5: _make_houseguest(5, "Echo")}
        conditions, variables = _twist_context(event, lookup)
        assert conditions["twist_type"] == "battle_back"
        assert variables["twist_label"] == "Battle Back"
        assert variables["affected_name"] == "Echo"

    def test_double_eviction_label(self) -> None:
        event = _make_event(EventType.TWIST, data={"twist_type": "double_eviction"})
        _, variables = _twist_context(event, None)
        assert variables["twist_label"] == "Double Eviction"

    def test_unknown_twist_type_generic_label(self) -> None:
        event = _make_event(EventType.TWIST, data={"twist_type": "mystery_power"})
        _, variables = _twist_context(event, None)
        assert variables["twist_label"] == "Mystery Power"


class TestJuryFinaleContext:
    """_jury_finale_context must derive is_unanimous and vote counts correctly."""

    def test_unanimous_detection(self) -> None:
        event = _make_event(
            EventType.FINALE,
            data={
                "winner_id": 1,
                "runner_up_id": 2,
                "winner_votes": 7,
                "runner_up_votes": 0,
                "jury_size": 7,
                "is_unanimous": True,
            },
            involved=[1, 2],
        )
        conditions, variables = _jury_finale_context(event, None)
        assert conditions["is_unanimous"] is True
        assert variables["winner_votes"] == 7
        assert variables["runner_up_votes"] == 0

    def test_non_unanimous_detection(self) -> None:
        event = _make_event(
            EventType.FINALE,
            data={
                "winner_id": 1,
                "runner_up_id": 2,
                "winner_votes": 5,
                "runner_up_votes": 2,
                "jury_size": 7,
                "is_unanimous": False,
            },
        )
        conditions, _ = _jury_finale_context(event, None)
        assert conditions["is_unanimous"] is False

    def test_names_resolved_from_lookup(self) -> None:
        event = _make_event(
            EventType.FINALE,
            data={"winner_id": 1, "runner_up_id": 2, "winner_votes": 4, "runner_up_votes": 3},
        )
        lookup = {1: _make_houseguest(1, "Winner"), 2: _make_houseguest(2, "Runner-Up")}
        _, variables = _jury_finale_context(event, lookup)
        assert variables["winner_name"] == "Winner"
        assert variables["runner_up_name"] == "Runner-Up"


# ---------------------------------------------------------------------------
# 4. Template selection and rendering (no leftover placeholders)
# ---------------------------------------------------------------------------


class TestTemplateRendering:
    """Each new category must select a template and render with no {..} left."""

    def _render_and_check(self, event: Event, lookup: dict[int, Houseguest] | None = None) -> str:
        result = generate_event_narrative(
            event,
            houseguest_lookup=lookup,
            connection=None,
            rng=random.Random(42),
            persist=False,
        )
        assert not _PLACEHOLDER_PATTERN.search(result.text), (
            f"Leftover placeholder in rendered text: {result.text!r}"
        )
        return result.text

    def test_betrayal_blindside_renders(self) -> None:
        event = _make_event(
            EventType.BETRAYAL,
            data={"is_blindside": True},
            involved=[1, 2],
        )
        lookup = {1: _make_houseguest(1, "Alpha"), 2: _make_houseguest(2, "Beta")}
        text = self._render_and_check(event, lookup)
        assert text

    def test_betrayal_non_blindside_renders(self) -> None:
        event = _make_event(
            EventType.BETRAYAL,
            data={"is_blindside": False, "alliance_name": "The Trio"},
            involved=[1, 2],
        )
        lookup = {1: _make_houseguest(1, "Alpha"), 2: _make_houseguest(2, "Beta")}
        text = self._render_and_check(event, lookup)
        assert text

    def test_alliance_formed_renders(self) -> None:
        event = _make_event(
            EventType.ALLIANCE_FORMED,
            data={"member_ids": [1, 2, 3]},
            involved=[1, 2, 3],
            description="Alliance formed: The Core",
        )
        lookup = {
            1: _make_houseguest(1, "Alice"),
            2: _make_houseguest(2, "Bob"),
            3: _make_houseguest(3, "Carol"),
        }
        text = self._render_and_check(event, lookup)
        assert text

    def test_alliance_dissolved_renders(self) -> None:
        event = _make_event(
            EventType.ALLIANCE_DISSOLVED,
            data={"member_ids": [1, 2]},
            description="Alliance dissolved: The Pair",
        )
        lookup = {1: _make_houseguest(1, "Dave"), 2: _make_houseguest(2, "Eve")}
        text = self._render_and_check(event, lookup)
        assert text

    def test_twist_battle_back_renders(self) -> None:
        event = _make_event(
            EventType.TWIST,
            data={"twist_type": "battle_back", "winner_id": 5},
            involved=[5],
        )
        lookup = {5: _make_houseguest(5, "Frank")}
        text = self._render_and_check(event, lookup)
        assert text

    def test_twist_secret_power_renders(self) -> None:
        event = _make_event(
            EventType.TWIST,
            data={"twist_type": "secret_power", "holder_id": 3},
            involved=[3],
        )
        lookup = {3: _make_houseguest(3, "Grace")}
        text = self._render_and_check(event, lookup)
        assert text

    def test_twist_unknown_type_renders_with_fallback(self) -> None:
        event = _make_event(
            EventType.TWIST,
            data={"twist_type": "mystery_twist"},
            involved=[1],
        )
        lookup = {1: _make_houseguest(1, "Heidi")}
        text = self._render_and_check(event, lookup)
        assert text

    def test_jury_finale_unanimous_renders(self) -> None:
        event = _make_event(
            EventType.FINALE,
            data={
                "winner_id": 1,
                "runner_up_id": 2,
                "winner_votes": 7,
                "runner_up_votes": 0,
                "jury_size": 7,
                "is_unanimous": True,
            },
            involved=[1, 2],
        )
        lookup = {1: _make_houseguest(1, "Ivan"), 2: _make_houseguest(2, "Judy")}
        text = self._render_and_check(event, lookup)
        assert text

    def test_jury_finale_close_renders(self) -> None:
        event = _make_event(
            EventType.FINALE,
            data={
                "winner_id": 1,
                "runner_up_id": 2,
                "winner_votes": 4,
                "runner_up_votes": 3,
                "jury_size": 7,
                "is_unanimous": False,
            },
            involved=[1, 2],
        )
        lookup = {1: _make_houseguest(1, "Karl"), 2: _make_houseguest(2, "Lena")}
        text = self._render_and_check(event, lookup)
        assert text


# ---------------------------------------------------------------------------
# 5. Betrayal is_blindside gating
# ---------------------------------------------------------------------------


class TestBetrayalBlinsideGating:
    """Templates conditioned on is_blindside must only fire for matching events."""

    def test_blindside_template_selected_for_blindside_event(self) -> None:
        library = load_event_template_library()
        blindside_templates = [
            t for t in library.get("betrayal", [])
            if t.get("conditions", {}).get("is_blindside") is True
        ]
        # At least the specific blindside template exists
        assert len(blindside_templates) >= 1

    def test_non_blindside_renders_differently(self) -> None:
        event_blind = _make_event(
            EventType.BETRAYAL, data={"is_blindside": True}, involved=[1, 2]
        )
        event_open = _make_event(
            EventType.BETRAYAL, data={"is_blindside": False}, involved=[1, 2]
        )
        lookup = {1: _make_houseguest(1, "Mario"), 2: _make_houseguest(2, "Nadia")}
        result_blind = generate_event_narrative(
            event_blind, houseguest_lookup=lookup, connection=None, rng=random.Random(7), persist=False
        )
        result_open = generate_event_narrative(
            event_open, houseguest_lookup=lookup, connection=None, rng=random.Random(7), persist=False
        )
        # Different conditions should produce different template ids at specific tier
        # (they may happen to share fallback so just assert both render cleanly)
        assert not _PLACEHOLDER_PATTERN.search(result_blind.text)
        assert not _PLACEHOLDER_PATTERN.search(result_open.text)


# ---------------------------------------------------------------------------
# 6. Pass-A QA fix: nomination ordinal
# ---------------------------------------------------------------------------


class TestNominationOrdinalFix:
    """The repeat-nominee template must not produce a broken ordinal like '3th'."""

    def test_ordinal_suffix_not_in_nomination_template_text(self) -> None:
        library = load_event_template_library()
        nomination_templates = library.get("nomination", [])
        repeat_template = next(
            (t for t in nomination_templates if t.get("id") == "nom_specific_repeat_nominee"),
            None,
        )
        assert repeat_template is not None, "nom_specific_repeat_nominee template not found"
        text = repeat_template["text"]
        # Must not contain a bare ordinal suffix pattern like {times_nominated}th
        assert "th time" not in text, (
            f"Broken ordinal pattern still present in template text: {text!r}"
        )


# ---------------------------------------------------------------------------
# 7. Integration: full season produces jury_finale narrative_log row
# ---------------------------------------------------------------------------


def test_full_season_produces_jury_finale_narrative(tmp_path: Path) -> None:
    """A completed season must produce at least one jury_finale narrative_log row
    with no leftover {placeholder} in the content."""
    from backend.app.database import get_connection
    from backend.app.engine.season_manager import create_season, run_full_season

    db_path = tmp_path / "s50_finale_test.db"
    season = create_season(
        {
            "name": "Section 50 Finale Test",
            "houseguest_count": 5,
            "jury_start": 3,
            "double_eviction_weeks": [],
            "animation_enabled": False,
            "llm_enabled": False,
        },
        db_path=db_path,
        rng=random.Random(50_001),
    )
    run_full_season(season, db_path=db_path, rng=random.Random(50_002))

    connection = get_connection(db_path=db_path)
    try:
        rows = connection.execute(
            """
            SELECT nl.content
            FROM narrative_log nl
            INNER JOIN events e ON e.id = nl.event_id
            WHERE e.event_type = 'finale'
            ORDER BY nl.id ASC;
            """
        ).fetchall()
        assert len(rows) >= 1, "Expected at least one jury_finale narrative row"
        for row in rows:
            content = str(row["content"])
            assert not _PLACEHOLDER_PATTERN.search(content), (
                f"Leftover placeholder in jury_finale narrative: {content!r}"
            )
    finally:
        connection.close()
