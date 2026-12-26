"""Every conditional line has a situation it fits and a near miss it must not touch."""

from __future__ import annotations

from collections.abc import Iterator
import re
from pathlib import Path
import random
from typing import Any

import pytest

from backend.app.engine import event_engine
from backend.app.engine.event_conditions import conditions_match
from backend.app.engine.event_engine import (
    _names_are_known,
    _render_template,
    clear_template_cooldowns,
    generate_event_narrative,
    load_event_template_library,
)
from backend.app.engine.narrative_facts import SeasonHistory
from backend.app.generation.archetypes import ARCHETYPES
from backend.app.models.event import Event, EventType
from backend.tests.narrative_helpers import StoredSeason

Facts = dict[str, Any]

_SHARED: Facts = {
    "season_phase": "mid", "house_size": 10, "continuity_current_week_number": 5,
    "continuity_last_evicted_name": "Kit Vale", "continuity_weeks_since_eviction": 1,
    "continuity_last_hoh_name": "Lou Penn",
}  # fmt: skip
# An ordinary, unremarkable event of each category: no special fact is true.
_ORDINARY: dict[str, Facts] = {
    "competition": {
        "comp_kind": "special", "round": "ordinary", "is_dominant": False, "is_moderate": False, "is_upset": False,
        "is_long_shot": False, "is_favorite": False, "is_close_finish": False, "odds_rank": None, "field_size": None,
        "winner_season_wins": 1, "won_previous_comp": False, "winner_on_block": False, "winner_is_hoh": False,
        "winner_is_biggest_threat": False, "winner_name": "Ana Reyes", "winner_first": "Ana",
        "runner_up_name": "Ben Cole", "hoh_name": "Cam Drew", "comp_label": "HoH", "winner_prob": 30.0,
    },
    "nomination": {
        "round": "final_three_test", "hoh_archetype": "wildcard", "is_repeat_nominee": False, "times_nominated": 1,
        "both_first_timers": False, "is_payback": False, "nominates_ally": False, "nominates_own_saver": False,
        "nominates_previous_hoh": False, "hoh_name": "Ana Reyes", "hoh_first": "Ana", "nominee1_name": "Ben Cole",
        "nominee2_name": "Cam Drew", "repeat_nominee_name": "Ben Cole", "other_nominee_name": "Cam Drew",
        "payback_name": "Ben Cole", "payback_other_name": "Cam Drew", "payback_week": 2, "saver_name": "Ben Cole",
        "saver_first": "Ben", "saver_other_name": "Cam Drew", "saver_week": 2, "ally_name": "Ben Cole",
        "ally_first": "Ben", "ally_other_name": "Cam Drew", "previous_hoh_name": "Ben Cole",
        "previous_hoh_other_name": "Cam Drew", "alliance_label": "the Iron Pact",
    },
    "eviction": {
        "vote_style": "unknown", "vote_kind": "house_vote", "has_house_vote": True, "total_voters": 7,
        "round": "ordinary", "is_biggest_threat": False, "ally_voted_out": False, "evicted_is_replacement": False,
        "evicted_was_previous_hoh": False, "joins_jury": False, "is_first_eviction": False, "times_nominated": 1,
        "evicted_name": "Ana Reyes", "evicted_first": "Ana", "survivor_name": "Ben Cole", "hoh_name": "Cam Drew",
        "hoh_first": "Cam", "ally_name": "Dee Park", "ally_first": "Dee", "only_voter_name": "Dee Park",
        "alliance_label": "the Iron Pact", "vote_count_for": 5, "vote_count_against": 2,
    },
    "social": {
        "event_subtype": "none", "are_allies": False, "hoh_involved": False, "nominee_involved": False,
        "both_nominees": False, "prior_arguments": 0, "prior_bonds": 0, "name_a": "Ana Reyes", "name_b": "Ben Cole",
        "hoh_name": "Ana Reyes", "hoh_first": "Ana", "not_hoh_name": "Ben Cole", "nominee_name": "Ben Cole",
        "nominee_first": "Ben", "not_nominee_name": "Ana Reyes", "alliance_label": "the Iron Pact",
    },
    "veto_ceremony": {
        "veto_used": None, "veto_available": None, "self_save": False, "saves_ally": False, "winner_is_hoh": False,
        "winner_on_block": False, "replacement_is_hoh_ally": False, "veto_winner_name": "Ana Reyes",
        "saved_name": "Ben Cole", "replacement_name": "Cam Drew", "replacement_first": "Cam", "hoh_name": "Dee Park",
        "hoh_first": "Dee", "nominee1_name": "Eli Stone", "nominee2_name": "Fay Moss",
        "alliance_label": "the Iron Pact",
    },
    "diary_room": {
        "archetype": "NONE", "moment": "reacting", "speaker_on_block": False, "season_wins": 1, "times_nominated": 1,
        "vote_kind": None, "name": "Ana Reyes", "hoh_first": "Ben", "other_nominee_first": "Cam",
        "evicted_first": "Dee",
    },
    "betrayal": {
        "is_blindside": False, "outcome": None, "departed_count": 1, "involves_nominee": False, "involves_hoh": False,
        "betrayer_name": "Ana Reyes", "betrayed_name": "Ben Cole", "alliance_label": "the Iron Pact",
        "departed_names": "Ana Reyes and Cam Drew",
    },
    "alliance": {
        "alliance_event": "none", "alliance_size": 3, "dissolve_reason": None, "includes_hoh": False,
        "is_reunion": False, "weeks_together": 1, "member_names": "Ana Reyes, Ben Cole and Cam Drew",
        "alliance_label": "the Iron Pact",
    },
    "jury_finale": {
        "is_unanimous": False, "jury_size": 7, "vote_margin": 3, "jury_tiebreak": None, "winner_times_nominated": 1,
        "winner_name": "Ana Reyes", "winner_first": "Ana", "runner_up_name": "Ben Cole", "winner_votes": 5,
        "runner_up_votes": 2,
    },
    "twist": {"twist_type": "none", "affected_name": "Ana Reyes"},
}  # fmt: skip

_FINAL = {"round": "final_three"}
_TIE = {"vote_kind": "hoh_tiebreak", "vote_style": "hoh_tiebreak", "has_house_vote": False}
_ARGUED, _BONDED = {"event_subtype": "argument"}, {"event_subtype": "bonding"}
_LEFT = {"outcome": "departure"}
_FORMED, _ENDED = {"alliance_event": "formed"}, {"alliance_event": "dissolved"}
_THREAT = {"is_biggest_threat": True}
_UNUSED = {"veto_used": False, "veto_available": True}
_SETTLED = {"jury_tiebreak": False}

# template id: (facts that make it true, the smallest change that makes it false)
_CASES: dict[str, tuple[Facts, Facts]] = {
    "alliance_specific_formed": (_FORMED, {"is_reunion": True}),
    "alliance_standard_formed_quiet": (_FORMED, {"alliance_event": "dissolved"}),
    "alliance_specific_formed_with_hoh": ({**_FORMED, "includes_hoh": True}, {"includes_hoh": False}),
    "alliance_specific_formed_reunion": ({**_FORMED, "is_reunion": True}, {"is_reunion": False}),
    "alliance_specific_dissolved": ({**_ENDED, "dissolve_reason": "fracture"}, {"dissolve_reason": "eviction"}),
    "alliance_standard_dissolved_quiet": (_ENDED, _FORMED),
    "alliance_specific_endgame_fracture": ({**_ENDED, "season_phase": "jury"}, {"season_phase": "mid"}),
    "alliance_specific_endgame_self_dissolve": ({**_ENDED, "season_phase": "late"}, {"season_phase": "jury"}),
    "alliance_specific_dissolved_long_run": ({**_ENDED, "weeks_together": 3}, {"weeks_together": 2}),
    "betrayal_specific_blindside_alliance": ({"outcome": "confrontation"}, _LEFT),
    "betrayal_specific_confrontation_noise": ({"outcome": "confrontation"}, {"outcome": "subgroup_split"}),
    "betrayal_standard_open": (_LEFT, {"outcome": "confrontation"}),
    "betrayal_standard_calculated": (_LEFT, {"outcome": None}),
    "betrayal_standard_fracture": ({"outcome": "subgroup_split", "departed_count": 2}, {"departed_count": 0}),
    "betrayal_specific_nominee_leaves_alliance": ({**_LEFT, "involves_nominee": True}, {"involves_nominee": False}),
    "betrayal_specific_hoh_leaves_alliance": ({**_LEFT, "involves_hoh": True}, {"outcome": "confrontation"}),
    "comp_specific_upset": ({"is_upset": True}, {"is_upset": False}),
    "comp_specific_upset_week1": (
        {"is_upset": True, "continuity_current_week_number": 1}, {"continuity_current_week_number": 2},
    ),
    "comp_specific_dominant": ({"is_dominant": True}, {"is_dominant": False}),
    "comp_specific_feared_player_flexes": (
        {"is_dominant": True, "winner_is_biggest_threat": True}, {"winner_is_biggest_threat": False},
    ),
    "comp_specific_finale_endgame": ({"season_phase": "finale", "house_size": 3}, {"season_phase": "late"}),
    "comp_standard_close_finish": ({"is_close_finish": True}, {"is_close_finish": False}),
    "comp_standard_steady": ({"is_moderate": True, "is_favorite": True}, {"is_favorite": False}),
    "comp_specific_hoh_new_regime": ({"comp_kind": "hoh"}, _FINAL),
    "comp_specific_hoh_first_of_season": (
        {"comp_kind": "hoh", "continuity_current_week_number": 1}, {"continuity_current_week_number": 2},
    ),
    "comp_specific_final_hoh": ({"comp_kind": "hoh", **_FINAL}, {"round": "ordinary"}),
    "comp_specific_veto_from_the_block": ({"comp_kind": "veto", "winner_on_block": True}, {"winner_on_block": False}),
    "comp_specific_veto_won_by_hoh": ({"comp_kind": "veto", "winner_is_hoh": True}, {"winner_is_hoh": False}),
    "comp_specific_veto_outsider": ({"comp_kind": "veto"}, {"winner_is_hoh": True}),
    "comp_specific_back_to_back": ({"won_previous_comp": True}, {"winner_is_hoh": True}),
    "comp_specific_win_collector": ({"winner_season_wins": 4}, {"winner_season_wins": 3}),
    "comp_specific_beat_the_better_odds": ({"odds_rank": 2}, {"is_long_shot": True}),
    "comp_specific_favorite_delivers": ({"is_favorite": True, "odds_rank": 1}, {"odds_rank": 2, "is_favorite": False}),
    "dr_standard_hoh_great_system": ({"moment": "won_hoh"}, {"moment": "won_final_hoh"}),
    "dr_standard_hoh_humble": ({"moment": "won_hoh", "season_wins": 2}, {"season_wins": 1}),
    "dr_specific_final_hoh": ({"moment": "won_final_hoh"}, {"moment": "won_hoh"}),
    "dr_specific_veto_oxygen": ({"moment": "won_veto", "speaker_on_block": True}, {"speaker_on_block": False}),
    "dr_specific_veto_attention": ({"moment": "won_veto"}, {"speaker_on_block": True}),
    "dr_specific_veto_let_them_be_nice": ({"moment": "won_veto"}, {"moment": "won_hoh"}),
    "dr_standard_nominated_mug": ({"moment": "nominated", "times_nominated": 3}, {"times_nominated": 2}),
    "dr_standard_nominated_personally": ({"moment": "nominated"}, {"moment": "final_three_block"}),
    "dr_specific_replacement_nice_week": ({"moment": "replacement"}, {"moment": "nominated"}),
    "dr_specific_replacement_somebody_else": ({"moment": "replacement"}, {"moment": "saved"}),
    "dr_specific_replacement_rest_of_the_list": ({"moment": "replacement"}, {"house_size": 5}),
    "dr_specific_strategist_survived": (
        {"archetype": "STRATEGIST", "moment": "survived", "vote_kind": "house_vote"}, {"vote_kind": "sole_hoh_vote"},
    ),
    "dr_standard_survived_sinks_in": ({"moment": "survived"}, {"moment": "nominated"}),
    "evict_specific_high_threat_evicted": (_THREAT, {"total_voters": 1}),
    "evict_specific_unanimous": ({"vote_style": "unanimous"}, {"vote_style": "landslide"}),
    "evict_standard_close": ({"vote_style": "close"}, {"vote_style": "clear"}),
    "evict_standard_landslide": ({"vote_style": "landslide"}, {"vote_style": "close"}),
    "evict_specific_clear_margin": ({"vote_style": "clear"}, _TIE),
    "evict_specific_endgame_threat_coalition": (
        {**_THREAT, "season_phase": "jury", "vote_style": "landslide"}, {"vote_style": "close"},
    ),
    "evict_specific_endgame_threat_pileon": ({**_THREAT, "season_phase": "late"}, {"is_biggest_threat": False}),
    "evict_specific_tie_hoh_decides": (_TIE, {"vote_kind": "house_vote"}),
    "evict_specific_tie_dirty_work": (_TIE, {"vote_kind": "sole_hoh_vote"}),
    "evict_specific_final_three_choice": ({"vote_kind": "sole_hoh_vote", "house_size": 3}, {"vote_kind": "house_vote"}),
    "evict_specific_lone_voter": ({"vote_style": "lone_voter", "total_voters": 1}, {"vote_style": "unanimous"}),
    "evict_specific_ally_voted_out": ({"ally_voted_out": True}, {"ally_voted_out": False}),
    "evict_specific_replacement_leaves": ({"evicted_is_replacement": True}, {"evicted_is_replacement": False}),
    "evict_specific_previous_hoh_leaves": ({"evicted_was_previous_hoh": True}, {"evicted_was_previous_hoh": False}),
    "evict_specific_block_wins_in_the_end": ({"times_nominated": 3}, {"times_nominated": 2}),
    "evict_specific_first_out": ({"is_first_eviction": True}, {"is_first_eviction": False}),
    "evict_specific_off_to_jury": ({"joins_jury": True}, {"joins_jury": False}),
    "finale_specific_unanimous_single_juror": ({"is_unanimous": True, "jury_size": 1}, {"jury_size": 7}),
    "finale_specific_unanimous": ({"is_unanimous": True}, {"is_unanimous": False}),
    "finale_specific_close_vote": ({**_SETTLED, "vote_margin": 1}, {"vote_margin": 3}),
    "finale_standard_winner_crowned": (_SETTLED, {"jury_tiebreak": True}),
    "finale_standard_jury_speaks": (_SETTLED, {"jury_tiebreak": True}),
    "finale_standard_runner_up": (_SETTLED, {"is_unanimous": True}),
    "finale_specific_jury_tiebreak": ({"jury_tiebreak": True}, _SETTLED),
    "finale_specific_never_nominated": ({**_SETTLED, "winner_times_nominated": 0}, {"winner_times_nominated": None}),
    "finale_specific_block_survivor": ({**_SETTLED, "winner_times_nominated": 3}, {"winner_times_nominated": 2}),
    "nom_specific_strategist_hoh": ({"hoh_archetype": "strategist", "round": "ordinary"}, _FINAL),
    "nom_specific_repeat_nominee": (
        {"is_repeat_nominee": True, "times_nominated": 2, "round": "ordinary"}, {"is_repeat_nominee": False},
    ),
    "nom_specific_revenge": ({"is_payback": True}, {"is_payback": False}),
    "nom_specific_alliance_pressure": ({"nominates_ally": True}, {"nominates_ally": False}),
    "nom_standard_strategic": ({"round": "ordinary"}, _FINAL),
    "nom_specific_own_saver": ({"nominates_own_saver": True}, {"nominates_own_saver": False}),
    "nom_specific_previous_hoh": ({"nominates_previous_hoh": True}, {"nominates_previous_hoh": False}),
    "nom_specific_first_timers": ({"both_first_timers": True, "round": "ordinary"}, {"both_first_timers": False}),
    "nom_specific_opening_week": (
        {"round": "ordinary", "continuity_current_week_number": 1}, {"continuity_current_week_number": 2},
    ),
    "nom_specific_final_three": (_FINAL, {"round": "ordinary"}),
    "social_specific_argument": (_ARGUED, _BONDED),
    "social_specific_argument_no_prize": (_ARGUED, {"event_subtype": "negative_chat"}),
    "social_specific_same_fight_again": ({**_ARGUED, "prior_arguments": 1}, {"prior_arguments": 0}),
    "social_specific_allies_argue": ({**_ARGUED, "are_allies": True}, {"are_allies": False}),
    "social_specific_nominee_argues_with_hoh": (
        {**_ARGUED, "nominee_involved": True, "hoh_involved": True}, {"hoh_involved": False},
    ),
    # In the final three only the HoH votes, so nobody needs votes.
    "social_specific_nominee_argues": ({**_ARGUED, "nominee_involved": True}, {"house_size": 3}),
    "social_specific_friends_fall_out": ({**_ARGUED, "prior_bonds": 1}, {"prior_arguments": 1}),
    "social_standard_bonding": (_BONDED, {"event_subtype": "positive_chat"}),
    "social_specific_bonding_trust": (_BONDED, _ARGUED),
    "social_specific_fighters_make_up": ({**_BONDED, "prior_arguments": 1}, {"prior_arguments": 0}),
    "social_specific_bonding_with_hoh": ({**_BONDED, "hoh_involved": True}, {"hoh_involved": False}),
    "social_specific_bonding_again": ({**_BONDED, "prior_bonds": 1}, {"prior_bonds": 0}),
    "social_standard_neutral_chat": ({"event_subtype": "neutral_chat"}, {"event_subtype": "negative_chat"}),
    "social_standard_neutral_chat_alt1": ({"event_subtype": "neutral_chat"}, {"event_subtype": "positive_chat"}),
    "social_standard_neutral_chat_alt2": ({"event_subtype": "neutral_chat"}, _ARGUED),
    "social_standard_positive_chat": ({"event_subtype": "positive_chat"}, {"event_subtype": "neutral_chat"}),
    "social_standard_positive_chat_votes": ({"event_subtype": "positive_chat"}, {"event_subtype": "negative_chat"}),
    "social_standard_negative_chat": ({"event_subtype": "negative_chat"}, {"event_subtype": "neutral_chat"}),
    "social_standard_negative_chat_cooler": ({"event_subtype": "negative_chat"}, {"event_subtype": "positive_chat"}),
    "twist_specific_battle_back": ({"twist_type": "battle_back"}, {"twist_type": "hacker"}),
    "twist_specific_double_eviction": ({"twist_type": "double_eviction"}, {"twist_type": "hacker"}),
    "twist_specific_hacker": ({"twist_type": "hacker"}, {"twist_type": "battle_back"}),
    "twist_specific_pandoras_box": ({"twist_type": "pandoras_box"}, {"twist_type": "hacker"}),
    "twist_specific_secret_power": ({"twist_type": "secret_power"}, {"twist_type": "hacker"}),
    "veto_specific_used": ({"veto_used": True}, {"self_save": True}),
    "veto_specific_hoh_plan_hit": ({"veto_used": True}, {"veto_used": False}),
    "veto_standard_unused": (_UNUSED, {"veto_available": False}),
    "veto_standard_locked_block": (_UNUSED, {"winner_on_block": True}),
    "veto_specific_self_save_guess": ({"veto_used": True, "self_save": True}, {"self_save": False}),
    "veto_specific_self_save_sensible": ({"veto_used": True, "self_save": True}, {"veto_used": False}),
    "veto_specific_saves_ally": ({"veto_used": True, "saves_ally": True}, {"saves_ally": False}),
    # With five left there may be only one legal replacement, so it says nothing about loyalty.
    "veto_specific_hoh_replaces_with_ally": ({"veto_used": True, "replacement_is_hoh_ally": True}, {"house_size": 5}),
    "veto_specific_nominee_does_not_use_it": ({**_UNUSED, "winner_on_block": True}, {"veto_available": False}),
    "veto_specific_nobody_can_replace": ({"veto_used": False, "veto_available": False}, {"veto_available": True}),
}  # fmt: skip


def _library() -> dict[str, dict[str, Any]]:
    return {str(t["id"]): t for templates in load_event_template_library().values() for t in templates}


def _archetype_lines() -> list[str]:
    return sorted(
        template_id
        for template_id, template in _library().items()
        if "archetype" in template["conditions"] and template_id not in _CASES
    )


def _fits(template: dict[str, Any], facts: Facts) -> bool:
    return conditions_match(template["conditions"], facts) and _names_are_known(template, facts)


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    clear_template_cooldowns()
    yield
    clear_template_cooldowns()


def test_every_reachable_conditional_line_has_a_case() -> None:
    conditional = {
        template_id
        for template_id, template in _library().items()
        if template["conditions"] and not template["unreachable"]
    }
    assert conditional == set(_CASES) | set(_archetype_lines())


@pytest.mark.parametrize("template_id", _CASES)
def test_line_fits_its_situation_and_not_the_near_miss(template_id: str) -> None:
    template = _library()[template_id]
    match, near_miss = _CASES[template_id]
    facts = {**_SHARED, **_ORDINARY[template["category"]], **match}
    assert _fits(template, facts)
    assert not _fits(template, {**facts, **near_miss})
    text = _render_template(template["text"], facts)
    assert "Unknown" not in text and "{" not in text


@pytest.mark.parametrize("template_id", _archetype_lines())
def test_archetype_line_belongs_to_one_voice_and_one_moment(template_id: str) -> None:
    template = _library()[template_id]
    voice, moment = template["conditions"]["archetype"], template["conditions"]["moment"]
    facts = {**_SHARED, **_ORDINARY["diary_room"], "archetype": voice, "moment": moment}
    assert _fits(template, facts)
    assert all(not _fits(template, {**facts, "archetype": other}) for other in ARCHETYPES if other != voice)
    for other_moment in {"won_hoh", "won_veto", "nominated", "replacement", "survived", "reacting"} - {moment}:
        assert not _fits(template, {**facts, "moment": other_moment})


def test_every_archetype_has_its_own_line_for_the_main_moments() -> None:
    voices: dict[tuple[str, str], int] = {}
    for template in _library().values():
        if "archetype" in template["conditions"] and template["category"] == "diary_room":
            key = (template["conditions"]["archetype"], template["conditions"]["moment"])
            voices[key] = voices.get(key, 0) + 1
    assert set(voices) == {(name, moment) for name in ARCHETYPES for moment in ("won_hoh", "nominated", "survived")}


def test_house_style() -> None:
    """No em dashes, no glued adjectives, and no line changes the game when new."""
    for template_id, template in _library().items():
        if template["category"] == "twist" or template["unreachable"]:
            continue
        spoken = re.sub(r"\{[^}]+\}", "", template["text"])
        assert "—" not in spoken and not re.search(r"[a-z]-[a-z]", spoken), template_id
        assert not re.search(r"\b(he|she|his|her|hers|him)\b", spoken, re.IGNORECASE), template_id


# -- The same facts, read from a stored season ------------------------------------------


@pytest.fixture
def season(tmp_path: Path) -> Iterator[StoredSeason]:
    stored = StoredSeason(tmp_path)
    yield stored
    stored.connection.close()


def _tell(season: StoredSeason, event: Event) -> str:
    result = generate_event_narrative(
        event, houseguest_lookup=season.cast, connection=season.connection, rng=random.Random(1)
    )
    return result.template_id


def test_grudges_and_favors_come_from_recorded_weeks(season: StoredSeason) -> None:
    season.nomination(1, 1, (2, 3))
    season.veto(1, 4, saved=2, replacement=5)
    assert _tell(season, season.nomination(2, 2, (1, 6))) == "nom_specific_revenge"
    assert _tell(season, season.nomination(3, 2, (4, 6))) == "nom_specific_own_saver"
    # Houseguest 7 has no history with either nominee.
    assert _tell(season, season.nomination(4, 7, (8, 9))) not in {"nom_specific_revenge", "nom_specific_own_saver"}


def test_nominating_an_ally_needs_a_live_alliance(season: StoredSeason) -> None:
    season.alliance("Iron Pact 3", (1, 2, 3))
    season.connection.execute("UPDATE alliance_members SET left_week = 1 WHERE houseguest_id = 3;")
    assert _tell(season, season.nomination(2, 1, (4, 2))) == "nom_specific_alliance_pressure"
    assert _tell(season, season.nomination(3, 1, (4, 3))) != "nom_specific_alliance_pressure"


def test_final_three_block_is_never_described_as_a_choice(season: StoredSeason) -> None:
    """Even with a grudge, a shared alliance and a favor on record, nobody was chosen."""
    season.competition(1, 2)
    season.nomination(1, 2, (1, 3))
    season.veto(1, 3, saved=1, replacement=4)
    season.alliance("Iron Pact 3", (1, 2, 3))
    season.set_active(3)
    event = season.nomination(
        2, 1, (2, 3), round="final_three", automatic=True,
        ignored_producer_nomination="The final three are nominated automatically.",
    )  # fmt: skip
    conditions, variables = event_engine._nomination_context(
        event, season.cast, history=SeasonHistory(event, season.connection)
    )
    facts = {**_SHARED, "season_phase": "finale", "house_size": 3, **conditions, **variables, "hoh_first": "Ana"}
    fitting = {
        str(template["id"])
        for template in load_event_template_library()["nomination"]
        if conditions_match(template["conditions"], facts)
    }
    assert fitting == {"nom_specific_final_three", "nom_fallback_generic", "nom_fallback_block_set"}
    assert _tell(season, event) == "nom_specific_final_three"


def test_replacement_and_ally_votes_are_told_from_the_ballots(season: StoredSeason) -> None:
    season.eviction(1, 12, 11)
    season.nomination(2, 1, (2, 3))
    season.veto(2, 4, saved=3, replacement=5)
    season.ballot(2, 6, 5)
    assert _tell(season, season.eviction(2, 5, 2)) == "evict_specific_replacement_leaves"
    season.alliance("Iron Pact 3", (7, 8, 9))
    season.nomination(3, 1, (7, 3))
    season.ballot(3, 8, 7)
    assert _tell(season, season.eviction(3, 7, 3)) == "evict_specific_ally_voted_out"


def test_jury_tie_is_not_reported_as_an_ordinary_result(season: StoredSeason) -> None:
    result = {
        "winner_id": 1, "runner_up_id": 2, "winner_votes": 4, "runner_up_votes": 3, "jury_size": 6,
        "is_unanimous": False,
        "jury_tiebreak": {"juror_id": 3, "voted_for_id": 1, "ordinary_tally": {"1": 3, "2": 3}},
    }  # fmt: skip
    season.week(5)
    assert _tell(season, season.add(EventType.FINALE, 5, result, (1, 2))) == "finale_specific_jury_tiebreak"


def test_numbers_and_names_open_a_sentence_with_a_capital() -> None:
    text = "{alliance_label} is {alliance_size} people. {alliance_size} is a crowd, says {alliance_label}."
    assert (
        _render_template(text, {"alliance_label": "the Iron Pact", "alliance_size": 4})
        == "The Iron Pact is four people. Four is a crowd, says the Iron Pact."
    )


def test_two_people_with_one_first_name_keep_their_surnames(season: StoredSeason) -> None:
    season.cast[2].name = "Ana Cole"
    names = event_engine._first_name_variables({"hoh_name": "Ana Reyes", "nominee1_name": "Cam Drew"}, season.cast)
    assert names == {"hoh_first": "Ana Reyes", "nominee1_first": "Cam"}
