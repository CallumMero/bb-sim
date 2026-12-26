"""Selection engine and narrator: cooldowns, truth gates, weeks and restarts."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
import random
from typing import Any

import pytest

from backend.app.engine import event_engine
from backend.app.engine.event_engine import (
    NoFreshTemplateError,
    _select_template,
    _shared_signals,
    clear_template_cooldowns,
    generate_event_narrative,
    rebuild_season_template_state,
)
from backend.app.engine.narrative_continuity import build_continuity_context
from backend.app.engine.narrative_facts import SeasonHistory, count_votes
from backend.app.engine.rules import rules_for_config
from backend.app.engine.weekly_narration import _ALLIANCE_NARRATE_CAP_PER_WEEK, WeekNarrator, narrate_finale
from backend.app.models.event import Event, EventType
from backend.tests.narrative_helpers import StoredSeason

_TRACKERS = ("_COOLDOWN_TRACKER", "_TAG_COOLDOWN_TRACKER", "_SEASON_TEMPLATE_USAGE")


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    clear_template_cooldowns()
    yield
    clear_template_cooldowns()


@pytest.fixture
def season(tmp_path: Path) -> Iterator[StoredSeason]:
    stored = StoredSeason(tmp_path)
    yield stored
    stored.connection.close()


def _template(template_id: str, *, tags: list[str] | None = None, **fields: Any) -> dict[str, Any]:
    return {
        "id": template_id, "category": "competition", "tier": "specific", "priority": 80, "cooldown_weeks": 0,
        "tag_cooldown_weeks": 2, "tags": tags or [], "conditions": {}, "text": template_id, **fields,
    }  # fmt: skip


def _pick(templates: list[dict[str, Any]], *, week: int = 1, **context: Any) -> str:
    chosen = _select_template(
        season_id=1, current_week=week, templates=templates, context=context, rng=random.Random(1)
    )
    return str(chosen["id"])


def _narrator(season: StoredSeason, week: int) -> WeekNarrator:
    return WeekNarrator(
        season_id=season.season_id,
        week_id=season.week(week),
        week_number=week,
        rules=rules_for_config({"rules_version": 2}),
        houseguests=list(season.cast.values()),
        connection=season.connection,
    )


def test_a_category_tag_does_not_block_the_rest_of_its_category() -> None:
    templates = [
        _template("first", tags=["competition", "upset"], priority=90),
        _template("other", tags=["competition", "streak"], priority=80),
        _template("related", tags=["competition", "upset"], priority=85),
        _template("filler", tags=["competition", "fallback"], tier="fallback"),
    ]
    assert _pick(templates) == "first"
    templates[0]["cooldown_weeks"] = 2
    # "upset" is hot and still blocks its relatives; "competition" blocks nobody.
    assert _pick(templates, week=2) == "other"


def test_a_line_whose_conditions_fail_is_never_used() -> None:
    false_line = _template("false", conditions={"is_upset": True})
    assert _pick([false_line, _template("plain", tier="fallback")], is_upset=False) == "plain"
    with pytest.raises(ValueError, match="No templates available"):
        _pick([false_line], is_upset=False)


def test_a_line_naming_somebody_unknown_is_skipped() -> None:
    templates = [
        _template("named", text="{hoh_name} did it."),
        _template("plain", tier="fallback", text="Somebody did it."),
    ]
    assert _pick(templates, hoh_name=None) == "plain"
    assert _pick(templates, hoh_name="Unknown") == "plain"
    assert _pick(templates, hoh_name="Ana") == "named"


def test_optional_lines_stay_quiet_instead_of_using_filler() -> None:
    templates = [_template("fresh", cooldown_weeks=1), _template("filler", tier="fallback")]

    def optional() -> str:
        chosen = _select_template(
            season_id=1, current_week=1, templates=templates, context={}, rng=random.Random(1), allow_fallback=False
        )
        return str(chosen["id"])

    assert optional() == "fresh"
    with pytest.raises(NoFreshTemplateError):
        optional()


def test_repeat_nominees_are_counted_for_both_seats(season: StoredSeason) -> None:
    season.nomination(1, 1, (2, 3))
    season.veto(1, 2, saved=2, replacement=4)
    event = season.nomination(2, 5, (6, 4))
    conditions, variables = event_engine._nomination_context(
        event, season.cast, history=SeasonHistory(event, season.connection)
    )
    assert (conditions["is_repeat_nominee"], conditions["times_nominated"]) == (True, 2)
    assert variables["repeat_nominee_name"] == "Dee Park"  # Second seat, first named as a replacement.
    assert variables["other_nominee_name"] == "Fay Moss"
    assert not conditions["both_repeat_nominees"] and not conditions["both_first_timers"]


def test_events_without_a_week_belong_to_the_one_they_happened_in(season: StoredSeason) -> None:
    season.set_active(4)
    season.competition(9, 1)
    late = season.add(EventType.ALLIANCE_DISSOLVED, None, {"member_ids": [1, 2, 3]}, (1, 2, 3))
    history = SeasonHistory(late, season.connection)
    signals = _shared_signals(late, history=history, connection=season.connection, rules=None)
    assert (history.week_number, signals["season_phase"]) == (9, "late")


@pytest.mark.parametrize(("jury_start", "left_after", "phase"), [(8, 8, "jury"), (8, 9, "mid"), (9, 9, "jury")])
def test_phase_uses_the_house_as_it_voted(tmp_path: Path, jury_start: int, left_after: int, phase: str) -> None:
    """The first juror's own eviction is jury play, although fewer people remain afterwards."""
    season = StoredSeason(tmp_path, config={"rules_version": 2, "jury_start": jury_start})
    season.set_active(left_after + 1)
    event = season.eviction(5, left_after + 1, 1, jury=phase == "jury")
    signals = _shared_signals(
        event, history=SeasonHistory(event, season.connection), connection=season.connection, rules=None
    )
    assert signals == {"season_phase": phase, "house_size": left_after + 1}
    season.connection.close()


def test_last_hoh_is_not_the_veto_winner(season: StoredSeason) -> None:
    season.competition(1, 1)
    season.competition(1, 2, kind="veto")
    event = season.nomination(1, 1, (3, 4))
    context = build_continuity_context(event, connection=season.connection, houseguest_lookup=season.cast)
    assert context["continuity_last_hoh_name"] == "Ana Reyes"
    assert context["continuity_last_evicted_name"] is None
    assert context["continuity_weeks_since_eviction"] is None


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"ordinary_tally": {"2": 3, "3": 3}, "vote_tally": {"2": 4, "3": 3}, "vote_kind": "hoh_tiebreak"},
         ("hoh_tiebreak", 3, 3)),
        # Older events add the HoH's ballot to the tally.
        ({"vote_tally": {"2": 4, "3": 3}, "tie_breaker_used": True, "hoh_tiebreak_vote": 2}, ("hoh_tiebreak", 3, 3)),
        ({"vote_tally": {"2": 1, "3": 0}, "tie_breaker_used": True, "hoh_tiebreak_vote": 2}, ("sole_hoh_vote", 0, 0)),
        ({"vote_tally": {"2": 4, "3": 1}}, ("house_vote", 4, 1)),
        ({}, ("house_vote", 0, 0)),
    ],
)  # fmt: skip
def test_house_ballots_are_kept_apart_from_the_hoh_decision(
    data: dict[str, Any], expected: tuple[str, int, int]
) -> None:
    votes = count_votes({"evicted_id": 2, **data})
    assert (votes.kind, votes.to_evict, votes.to_keep) == expected


def test_odds_are_judged_against_the_field(season: StoredSeason) -> None:
    def conditions(winner: int, odds: dict[int, float]) -> dict[str, Any]:
        event = season.competition(1, winner, odds=odds)
        return event_engine._competition_context(event, season.cast)[0]

    # 8% is an even share of twelve, not an upset.
    even = conditions(1, {hg: 1 / 12 for hg in range(1, 13)})
    assert not even["is_upset"] and even["is_close_finish"]
    crowd = {hg: 0.96 / 11 for hg in range(2, 13)}
    outsider = conditions(1, {1: 0.04, **crowd})
    assert outsider["is_upset"] and (outsider["odds_rank"], outsider["field_size"]) == (12, 12)
    favorite = conditions(1, {1: 0.6, 2: 0.3, 3: 0.1})
    assert favorite["is_favorite"] and favorite["is_dominant"] and not favorite["is_long_shot"]


def test_small_talk_is_labelled_by_how_it_went(season: StoredSeason) -> None:
    subtypes = {
        outcome: event_engine._social_subtype(season.add(EventType.DIARY_ROOM, 1, {"outcome": outcome}, (1, 2)))
        for outcome in ("positive", "neutral", "negative")
    }
    assert subtypes == {"positive": "positive_chat", "neutral": "neutral_chat", "negative": "negative_chat"}


def test_an_ally_is_someone_who_shared_an_alliance_and_voted(season: StoredSeason) -> None:
    season.competition(1, 1)
    season.nomination(1, 1, (2, 3))
    alliance_id = season.alliance("Iron Pact 3", (2, 4, 5))
    season.ballot(1, 4, 2)
    season.ballot(1, 5, 3)
    season.ballot(1, 6, 2)

    def allies(event: Event) -> list[tuple[int, str]]:
        return SeasonHistory(event, season.connection).allies_who_voted_out(2)

    event = season.eviction(1, 2, 3, votes=(2, 1))
    assert allies(event) == [(4, "Iron Pact 3")]
    # Rules version 2 removes the evictee from alliances as they leave.
    season.connection.execute(
        "UPDATE alliance_members SET left_week = 1 WHERE alliance_id = ? AND houseguest_id = 2;", (alliance_id,)
    )
    assert allies(event) == [(4, "Iron Pact 3")]


def test_someone_who_already_walked_out_was_not_betrayed(season: StoredSeason) -> None:
    season.nomination(1, 1, (2, 3))
    alliance_id = season.alliance("Iron Pact 3", (2, 4, 5))
    season.add(
        EventType.BETRAYAL,
        1,
        {"alliance_id": alliance_id, "betrayer_id": 2, "outcome": "departure", "departed_member_ids": [2]},
        (2, 4),
    )
    season.connection.execute("UPDATE alliance_members SET left_week = 1 WHERE houseguest_id = 2;")
    season.ballot(1, 4, 2)
    event = season.eviction(1, 2, 3)
    assert SeasonHistory(event, season.connection).allies_who_voted_out(2) == []


def test_alliance_news_is_told_when_it_happens_or_not_at_all(season: StoredSeason) -> None:
    season.competition(1, 1)
    first = _narrator(season, 1)
    formed = [
        season.add(EventType.ALLIANCE_FORMED, None, {"member_ids": [1, 2, 3], "alliance_name": f"Iron Pact {n}"}, (1, 2, 3))
        for n in range(4)
    ]
    first.dramatic()
    told = {row["event_id"] for row in season.lines()}
    assert len(told) == _ALLIANCE_NARRATE_CAP_PER_WEEK
    first.dramatic(week_end=True)
    season.competition(2, 2)
    second = _narrator(season, 2)
    second.dramatic()
    second.dramatic(week_end=True)
    assert {row["event_id"] for row in season.lines()} == told < {event.id for event in formed}


def test_mid_week_betrayal_is_told_before_the_eviction(season: StoredSeason) -> None:
    season.competition(1, 1)
    narrator = _narrator(season, 1)
    season.nomination(1, 1, (2, 3))
    betrayal = season.add(
        EventType.BETRAYAL, 1, {"alliance_name": "Iron Pact 3", "outcome": "departure", "betrayer_id": 4}, (4, 5)
    )
    narrator.dramatic()
    narrator.main_event(season.eviction(1, 2, 3))
    assert season.lines()[0]["event_id"] == betrayal.id


def test_confessionals_come_from_the_people_it_happened_to(season: StoredSeason) -> None:
    season.competition(1, 1)
    narrator = _narrator(season, 1)
    nominated = narrator.main_event(season.nomination(1, 1, (2, 3)))
    assert {line.houseguest_id for line in nominated} <= {2, 3} and len(nominated) == 1
    replaced = narrator.main_event(season.veto(1, 2, saved=2, replacement=4))
    assert [line.houseguest_id for line in replaced] == [4]
    survived = narrator.main_event(season.eviction(1, 3, 4))
    assert [line.houseguest_id for line in survived] == [4]
    assert narrator.main_event(season.veto(1, 2)) == []


def _state(season_id: int) -> list[dict[Any, Any]]:
    return [{k: v for k, v in getattr(event_engine, name).items() if k[0] == season_id} for name in _TRACKERS]


def test_memory_is_rebuilt_from_stored_lines(season: StoredSeason) -> None:
    """A restart, a rollback and a rewind must all leave the same memory as the log."""
    rng = random.Random(4)
    for week in (1, 2):
        for event in (season.competition(week, week), season.nomination(week, week, (3, 4))):
            generate_event_narrative(event, houseguest_lookup=season.cast, connection=season.connection, rng=rng)
    # An event stored without a week still counts towards week 2.
    generate_event_narrative(
        season.add(EventType.BETRAYAL, None, {"outcome": "departure", "betrayer_id": 5}, (5, 6)),
        houseguest_lookup=season.cast, connection=season.connection, rng=rng,
    )  # fmt: skip
    remembered = _state(season.season_id)
    assert all(remembered) and all(row["template_id"] and row["template_category"] for row in season.lines())

    clear_template_cooldowns()
    rebuild_season_template_state(season.season_id, connection=season.connection)
    assert _state(season.season_id) == remembered

    # Rewind: week 2 is deleted, so its lines are forgotten.
    season.connection.execute("DELETE FROM narrative_log WHERE event_id > 2;")
    rebuild_season_template_state(season.season_id, connection=season.connection)
    assert set(_state(season.season_id)[0].values()) == {1}
    assert sum(_state(season.season_id)[2].values()) == 2


def test_finale_without_a_jury_stays_silent(season: StoredSeason) -> None:
    event = season.add(EventType.FINALE, 1, {"winner_id": 1, "runner_up_id": 2, "jury_size": 0}, (1, 2))
    narrate_finale(
        event,
        houseguests=list(season.cast.values()),
        rules=rules_for_config({"rules_version": 2}),
        connection=season.connection,
    )
    assert season.lines() == []
