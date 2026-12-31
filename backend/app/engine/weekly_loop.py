"""Weekly game loop orchestrator."""

from __future__ import annotations

from functools import partial
import json
from random import Random
import sqlite3
from typing import Any, Callable, Mapping, Sequence

from backend.app.engine.alliances import remove_evictee_from_alliances
from backend.app.engine.competitions import (
    generate_competition_event,
    get_eligible_competitors,
    resolve_competition,
    select_competition_category,
)
from backend.app.engine.modifiers import apply_modifier, get_active_modifiers
from backend.app.engine.nomination_emotions import nomination_emotions
from backend.app.engine.nominations import (
    calculate_veto_decision_probability,
    NominationPlan,
    plan_for_pair,
    select_nominees,
    select_replacement_nominee,
)
from backend.app.engine.jury_perception import evolve_jury_perception_week
from backend.app.engine.personality_drift import apply_weekly_personality_drift
from backend.app.engine.probability import weighted_random_select
from backend.app.engine.relationships import apply_event_to_relationships, update_relationship
from backend.app.engine.rules import SeasonRules, rules_for_config
from backend.app.engine.social import simulate_day
from backend.app.engine.threat_heat import update_threat_heat_for_week
from backend.app.engine.twists import create_twist, resolve_twist_schedule_entries
from backend.app.engine.voting import (
    EvictionVoteResult,
    calculate_campaign_effectiveness,
    run_eviction_vote,
    run_sole_hoh_vote,
)
from backend.app.engine.weekly_narration import (
    _ALLIANCE_NARRATE_CAP_PER_WEEK as _ALLIANCE_NARRATE_CAP_PER_WEEK,  # re-exported for existing tests
    WeekNarrator,
    _emit_dramatic_narrative as _emit_dramatic_narrative,  # re-exported for existing tests
)
from backend.app.models.alliance import Alliance, AllianceStatus
from backend.app.models.attributes import AttributeName
from backend.app.models.competition import CompetitionCategory, CompetitionType
from backend.app.models.event import Event, EventType
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.modifier import Modifier
from backend.app.models.relationship import RelationshipNetwork
from backend.app.models.season import Season
from backend.app.models.week import Week, WeekStatus
from backend.db.queries import insert_event

EventCallback = Callable[[str, dict[str, Any]], None]


def _load_active_alliances(connection: sqlite3.Connection, season_id: int) -> list[Alliance]:
    """Load active alliances and member ids from DB."""
    alliance_rows = connection.execute(
        """
        SELECT *
        FROM alliances
        WHERE season_id = ? AND status = ?;
        """,
        (season_id, AllianceStatus.ACTIVE.value),
    ).fetchall()
    alliances: list[Alliance] = []
    for row in alliance_rows:
        member_rows = connection.execute(
            """
            SELECT houseguest_id
            FROM alliance_members
            WHERE alliance_id = ?
              AND left_week IS NULL
            ORDER BY houseguest_id ASC;
            """,
            (row["id"],),
        ).fetchall()
        alliances.append(
            Alliance(
                id=int(row["id"]),
                season_id=int(row["season_id"]),
                name=str(row["name"]),
                formation_week=int(row["formation_week"]),
                member_ids=[int(member_row["houseguest_id"]) for member_row in member_rows],
                strength=float(row["strength"]),
                secrecy=float(row["secrecy"]),
                integrity=float(row["integrity"]) if row["integrity"] is not None else 75.0,
                fracture_risk=float(row["fracture_risk"]) if row["fracture_risk"] is not None else 0.0,
                stability=float(row["stability"]) if row["stability"] is not None else 50.0,
                last_fracture_week=(
                    int(row["last_fracture_week"]) if row["last_fracture_week"] is not None else None
                ),
                last_fracture_outcome=row["last_fracture_outcome"],
                status=AllianceStatus(str(row["status"])),
                dissolved_week=int(row["dissolved_week"]) if row["dissolved_week"] is not None else None,
            )
        )
    return alliances


def _insert_week_row(
    connection: sqlite3.Connection,
    *,
    season_id: int,
    week_number: int,
    is_double_eviction: bool,
) -> int:
    """Insert one week row and return id."""
    cursor = connection.execute(
        """
        INSERT INTO weeks (season_id, week_number, is_double_eviction, status)
        VALUES (?, ?, ?, ?);
        """,
        (season_id, week_number, 1 if is_double_eviction else 0, WeekStatus.ACTIVE.value),
    )
    return int(cursor.lastrowid)


def _persist_week_state(connection: sqlite3.Connection, week: Week) -> None:
    """Update week row from in-memory Week model."""
    connection.execute(
        """
        UPDATE weeks
        SET hoh_id = ?,
            nominee_1_id = ?,
            nominee_2_id = ?,
            veto_winner_id = ?,
            veto_used = ?,
            replacement_nominee_id = ?,
            evicted_id = ?,
            is_double_eviction = ?,
            status = ?
        WHERE id = ?;
        """,
        (
            week.hoh_id,
            week.nominee_1_id,
            week.nominee_2_id,
            week.veto_winner_id,
            1 if week.veto_used else 0,
            week.replacement_nominee_id,
            week.evicted_id,
            1 if week.is_double_eviction else 0,
            week.status.value,
            week.id,
        ),
    )


def _get_houseguest_by_id(houseguests: Sequence[Houseguest], houseguest_id: int) -> Houseguest:
    """Return one houseguest by id."""
    for houseguest in houseguests:
        if houseguest.id == houseguest_id:
            return houseguest
    raise ValueError(f"Unknown houseguest id: {houseguest_id}")


def _create_event(
    *,
    connection: sqlite3.Connection,
    season_id: int,
    week_id: int,
    day_number: int,
    event_type: EventType,
    description: str,
    involved_ids: list[int],
    data: dict[str, object],
) -> Event:
    """Insert and return one event model."""
    event_id = insert_event(
        connection=connection,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        event_type=event_type.value,
        description=description,
        involved_houseguests_json=json.dumps(involved_ids),
        data_json=json.dumps(data),
    )
    return Event(
        id=event_id,
        season_id=season_id,
        week_id=week_id,
        day_number=day_number,
        event_type=event_type,
        description=description,
        involved_houseguests=involved_ids,
        data=data,
    )


def _get_outgoing_hoh_id(connection: sqlite3.Connection, season_id: int, week_number: int) -> int | None:
    """Return previous week's HoH for outgoing-HoH ineligibility."""
    row = connection.execute(
        """
        SELECT hoh_id
        FROM weeks
        WHERE season_id = ?
          AND week_number = ?
        LIMIT 1;
        """,
        (season_id, week_number - 1),
    ).fetchone()
    if row is None:
        return None
    return int(row["hoh_id"]) if row["hoh_id"] is not None else None


def _load_all_active_modifiers(connection: sqlite3.Connection, houseguests: Sequence[Houseguest]) -> list[Modifier]:
    """Load all active modifiers for active houseguests."""
    modifiers: list[Modifier] = []
    for houseguest in houseguests:
        modifiers.extend(get_active_modifiers(houseguest.id, connection=connection))
    return modifiers


def _narrate_main_event(
    narrator: WeekNarrator,
    event: Event,
    *,
    event_callback: EventCallback | None,
) -> None:
    """Narrate one main event and notify listeners of its confessionals."""
    for confessional in narrator.main_event(event):
        if event_callback is not None:
            event_callback(
                "confessional",
                {
                    "season_id": narrator.season_id,
                    "week_number": narrator.week_number,
                    "houseguest_id": confessional.houseguest_id,
                    "content": confessional.text,
                },
            )


def check_jury_phase(
    season: Season,
    evicted_houseguest: Houseguest,
    *,
    connection: sqlite3.Connection,
) -> HouseguestStatus:
    """Route evictee to jury status once jury phase threshold is reached."""
    remaining_active = len([houseguest for houseguest in season.houseguests if houseguest.status == HouseguestStatus.ACTIVE])

    if rules_for_config(season.config).joins_jury(remaining_active):
        evicted_houseguest.status = HouseguestStatus.JURY
    else:
        evicted_houseguest.status = HouseguestStatus.EVICTED

    connection.execute(
        """
        UPDATE houseguests
        SET status = ?
        WHERE id = ?;
        """,
        (evicted_houseguest.status.value, evicted_houseguest.id),
    )
    return evicted_houseguest.status


def check_double_eviction(
    season: Season,
    week: Week,
    *,
    connection: sqlite3.Connection,
) -> bool:
    """
    Apply double-eviction quick-turn bonus hooks when week is flagged.

    Current implementation applies adaptability-focused bonuses and returns whether
    double-eviction mode is active.
    """
    configured_weeks = set(int(value) for value in season.config.get("double_eviction_weeks", []))
    is_double = week.is_double_eviction or week.week_number in configured_weeks
    if not is_double:
        return False

    for houseguest in season.houseguests:
        if houseguest.status != HouseguestStatus.ACTIVE:
            continue
        adaptability = houseguest.attributes.get(AttributeName.ADAPTABILITY).effective_value
        if adaptability > 70.0:
            apply_modifier(
                houseguest_id=houseguest.id,
                stat_name=AttributeName.FOCUS,
                magnitude=3.0,
                duration_days=2,
                source_event_id=None,
                connection=connection,
            )
    return True


def _run_social_day(
    day_number: int,
    *,
    season: Season,
    week: Week,
    rules: SeasonRules,
    relationships: RelationshipNetwork,
    similarity_bonuses: Mapping[tuple[int, int], float] | None,
    connection: sqlite3.Connection,
    rng: Random,
    narrator: WeekNarrator,
    events: list[Event],
    event_callback: EventCallback | None,
) -> list[Alliance]:
    """Simulate and narrate one social day; return the alliances it started with."""
    alliances = _load_active_alliances(connection, season.id)
    social_events = simulate_day(
        day_number=day_number,
        houseguests=season.houseguests,
        relationships=relationships,
        similarity_bonuses=similarity_bonuses,
        alliances=alliances,
        modifiers=_load_all_active_modifiers(connection, season.houseguests),
        rng=rng,
        connection=connection,
        season_id=season.id,
        week_id=week.id,
        active_only_alliances=rules.prune_evicted_members,
    )
    events.extend(social_events)
    narrator.social(social_events)
    narrator.dramatic()
    if event_callback is not None:
        for social_event in social_events:
            if social_event.event_type not in {EventType.DIARY_ROOM, EventType.ARGUMENT, EventType.BONDING}:
                continue
            event_callback(
                "social_event",
                {
                    "season_id": season.id,
                    "week_number": week.week_number,
                    "event": social_event.model_dump(mode="json"),
                },
            )
    return alliances


def _record_eviction(
    *,
    season: Season,
    week: Week,
    rules: SeasonRules,
    connection: sqlite3.Connection,
    events: list[Event],
    event_callback: EventCallback | None,
    vote_result: EvictionVoteResult,
    nominee_ids: tuple[int, int],
    saved_nominee_id: int | None,
    day_number: int,
    vote_kind: str | None = None,
    extra_data: Mapping[str, object] | None = None,
) -> Event:
    """Persist a vote's outcome: heat, placement, jury seat, event, alliances."""
    if event_callback is not None:
        for cast_vote_result in vote_result.votes:
            event_callback(
                "vote_cast",
                {
                    "season_id": season.id,
                    "week_number": week.week_number,
                    "voter_id": cast_vote_result.voter_id,
                    "voted_to_evict_id": cast_vote_result.voted_to_evict_id,
                    "probability_evict_a": cast_vote_result.probability_evict_a,
                    "probability_evict_b": cast_vote_result.probability_evict_b,
                    "roll_value": cast_vote_result.roll_value,
                },
            )
    vote_kind = vote_kind or ("hoh_tiebreak" if vote_result.tie_breaker_used else "house_vote")
    week.evicted_id = vote_result.evicted_id
    evicted_houseguest = _get_houseguest_by_id(season.houseguests, week.evicted_id)
    alliance_count_rows = connection.execute(
        """
        SELECT am.houseguest_id AS houseguest_id, COUNT(*) AS cnt
        FROM alliance_members am
        INNER JOIN alliances a ON a.id = am.alliance_id
        WHERE am.left_week IS NULL
          AND a.status = 'active'
          AND a.season_id = ?
        GROUP BY am.houseguest_id;
        """,
        (season.id,),
    ).fetchall()
    alliance_counts = {int(row["houseguest_id"]): int(row["cnt"]) for row in alliance_count_rows}
    update_threat_heat_for_week(
        season.houseguests,
        week_number=week.week_number,
        hoh_id=week.hoh_id,
        veto_winner_id=week.veto_winner_id,
        nominee_ids=[week.nominee_1_id, week.nominee_2_id, saved_nominee_id],
        replacement_nominee_id=week.replacement_nominee_id,
        veto_used=week.veto_used,
        evicted_id=week.evicted_id,
        connection=connection,
        alliance_counts=alliance_counts,
    )
    evicted_houseguest.eviction_week = week.week_number
    evicted_houseguest.finish_position = len([hg for hg in season.houseguests if hg.status == HouseguestStatus.ACTIVE])
    evicted_houseguest.status = HouseguestStatus.EVICTED
    check_jury_phase(season, evicted_houseguest, connection=connection)
    connection.execute(
        """
        UPDATE houseguests
        SET status = ?, eviction_week = ?, finish_position = ?
        WHERE id = ?;
        """,
        (
            evicted_houseguest.status.value,
            evicted_houseguest.eviction_week,
            evicted_houseguest.finish_position,
            evicted_houseguest.id,
        ),
    )
    _persist_week_state(connection, week)
    eviction_event = _create_event(
        connection=connection,
        season_id=season.id,
        week_id=week.id,
        day_number=day_number,
        event_type=EventType.EVICTION,
        description=f"{evicted_houseguest.name} was evicted.",
        involved_ids=[*nominee_ids, week.evicted_id],
        data={
            "evicted_id": week.evicted_id,
            "vote_tally": vote_result.tally,
            "tie_breaker_used": vote_result.tie_breaker_used,
            "hoh_tiebreak_vote": vote_result.hoh_tiebreak_vote,
            "ordinary_tally": vote_result.ordinary_tally,
            "vote_kind": vote_kind,
            **(extra_data or {}),
        },
    )
    events.append(eviction_event)
    if event_callback is not None:
        event_callback(
            "eviction",
            {
                "season_id": season.id,
                "week_number": week.week_number,
                "event": eviction_event.model_dump(mode="json"),
            },
        )
    if rules.prune_evicted_members:
        remove_evictee_from_alliances(
            week.evicted_id,
            season_id=season.id,
            week_number=week.week_number,
            connection=connection,
            day_number=day_number,
            week_id=week.id,
        )
    return eviction_event


def _finish_week(
    *,
    season: Season,
    week: Week,
    rules: SeasonRules,
    relationships: RelationshipNetwork,
    connection: sqlite3.Connection,
    rng: Random,
    narrator: WeekNarrator,
    events: list[Event],
    event_callback: EventCallback | None,
    eviction_event: Event,
    vote_result: EvictionVoteResult,
    saved_nominee_id: int | None,
    day_number: int,
) -> Week:
    """Apply eviction fallout and weekly processing, then close the week."""
    apply_event_to_relationships(eviction_event, season.houseguests, relationships, rng=rng, connection=connection)
    _narrate_main_event(narrator, eviction_event, event_callback=event_callback)
    for cast_vote_result in vote_result.votes:
        if cast_vote_result.voted_to_evict_id != week.evicted_id:
            continue
        update_relationship(
            week.evicted_id,
            cast_vote_result.voter_id,
            "trust",
            -12.0,
            relationships=relationships,
            connection=connection,
            season_id=season.id,
            week_id=week.id,
            day_number=day_number,
            reason="eviction_vote_against_me",
            source_event_type=EventType.EVICTION.value,
        )

    narrator.dramatic()

    # Phase 10: post-eviction processing.
    impacted_houseguest_ids: set[int] = set()
    highest_affinity_id: int | None = None
    highest_affinity_value = float("-inf")
    for houseguest in season.houseguests:
        if houseguest.status != HouseguestStatus.ACTIVE or houseguest.id == week.evicted_id:
            continue
        relationship = relationships.get_relationship(houseguest.id, week.evicted_id)
        if relationship is None:
            continue
        affinity = float(relationship.personal_affinity)
        if affinity > highest_affinity_value:
            highest_affinity_value = affinity
            highest_affinity_id = houseguest.id
        if affinity > 40.0:
            apply_modifier(
                houseguest_id=houseguest.id,
                stat_name=AttributeName.COMPOSURE,
                magnitude=-4.0,
                duration_days=2,
                source_event_id=eviction_event.id,
                connection=connection,
            )
            impacted_houseguest_ids.add(houseguest.id)
    if highest_affinity_id is not None and highest_affinity_id not in impacted_houseguest_ids:
        # Safety valve: ensure at least one emotional-aftershock modifier per eviction.
        apply_modifier(
            houseguest_id=highest_affinity_id,
            stat_name=AttributeName.COMPOSURE,
            magnitude=-2.0,
            duration_days=1,
            source_event_id=eviction_event.id,
            connection=connection,
        )

    is_double = check_double_eviction(season, week, connection=connection)
    drift_summary = apply_weekly_personality_drift(
        season.houseguests,
        season_id=season.id,
        week_id=week.id,
        week_number=week.week_number,
        hoh_id=week.hoh_id,
        nominee_ids=[week.nominee_1_id, week.nominee_2_id, saved_nominee_id],
        replacement_nominee_id=week.replacement_nominee_id,
        evicted_id=week.evicted_id,
        connection=connection,
        rng=rng,
        include_alliance_events=rules.alliance_events_shape_drift,
    )
    jury_perception_summary = evolve_jury_perception_week(
        season.houseguests,
        season_id=season.id,
        week_id=week.id,
        week_number=week.week_number,
        relationships=relationships,
        connection=connection,
        rng=rng,
    )
    if event_callback is not None:
        event_callback(
            "modifier_applied",
            {
                "season_id": season.id,
                "week_number": week.week_number,
                "reason": "weekly_modifier_resolution",
                "double_eviction_bonus_applied": is_double,
            },
        )
        if is_double:
            event_callback(
                "twist_activated",
                {
                    "season_id": season.id,
                    "week_number": week.week_number,
                    "twist_type": "double_eviction",
                },
            )
        event_callback(
            "drift_processed",
            {
                "season_id": season.id,
                "week_number": week.week_number,
                "houseguest_updates": drift_summary,
            },
        )
        event_callback(
            "jury_perception_updated",
            {
                "season_id": season.id,
                "week_number": week.week_number,
                "juror_updates": jury_perception_summary,
            },
        )

    if event_callback is not None:
        # This event category is emitted every week so frontend queues stay predictable.
        event_callback(
            "alliance_event",
            {
                "season_id": season.id,
                "week_number": week.week_number,
                "note": "Alliance checks completed for this week.",
            },
        )

    week.status = WeekStatus.COMPLETE
    _persist_week_state(connection, week)
    week.events = events

    narrator.dramatic(week_end=True)

    if event_callback is not None:
        event_callback(
            "week_complete",
            {
                "season_id": season.id,
                "week_number": week.week_number,
                "evicted_id": week.evicted_id,
                "hoh_id": week.hoh_id,
            },
           )
    return week



def _run_final_three(
    *,
    season: Season,
    week: Week,
    relationships: RelationshipNetwork,
    connection: sqlite3.Connection,
    rng: Random,
    narrator: WeekNarrator,
    events: list[Event],
    event_callback: EventCallback | None,
    run_social_day: Callable[[int], list[Alliance]],
    record_eviction: Callable[..., Event],
    finish_week: Callable[..., Week],
) -> Week:
    """Run the last round: one HoH open to all three, who alone picks the evictee.

    There is no veto. The other two are on the block automatically, so nobody is
    blamed for nominating them. Scheduled twists do not apply to this round.
    """
    round_data: dict[str, object] = {"round": "final_three"}
    finalists = [houseguest for houseguest in season.houseguests if houseguest.status == HouseguestStatus.ACTIVE]
    if event_callback is not None:
        event_callback("week_started", {"season_id": season.id, "week_number": week.week_number})

    hoh_result = resolve_competition(
        competitors=finalists,
        category=CompetitionCategory.ENDURANCE_MENTAL,
        modifier_map={},
        comp_type=CompetitionType.HOH,
        week_id=week.id,
        connection=connection,
        rng=rng,
    )
    if event_callback is not None:
        event_callback(
            "probability_distribution",
            {
                "season_id": season.id,
                "week_number": week.week_number,
                "competition_type": CompetitionType.HOH.value,
                "category": CompetitionCategory.ENDURANCE_MENTAL.value,
                "distribution": [
                    {"houseguest_id": houseguest_id, "probability": probability}
                    for houseguest_id, probability in hoh_result.probability_distribution
                ],
            },
        )
    hoh = _get_houseguest_by_id(finalists, hoh_result.competition.winner_id)
    nominee_1, nominee_2 = [houseguest for houseguest in finalists if houseguest.id != hoh.id]
    week.hoh_id = hoh.id
    hoh_event = generate_competition_event(
        hoh_result.competition,
        season_id=season.id,
        day_number=1,
        connection=connection,
        extra_data=round_data,
    )
    events.append(hoh_event)
    if event_callback is not None:
        event_callback(
            "competition_result",
            {
                "season_id": season.id,
                "week_number": week.week_number,
                "event": hoh_event.model_dump(mode="json"),
            },
        )
    apply_event_to_relationships(hoh_event, season.houseguests, relationships, rng=rng, connection=connection)
    _narrate_main_event(narrator, hoh_event, event_callback=event_callback)

    week.nominee_1_id = nominee_1.id
    week.nominee_2_id = nominee_2.id
    _persist_week_state(connection, week)
    nomination_data: dict[str, object] = {
        "hoh_id": hoh.id,
        "nominee_ids": [nominee_1.id, nominee_2.id],
        "automatic": True,
        **round_data,
    }
    if season.config.get("forced_nominations", {}).get(str(week.week_number)) is not None:
        nomination_data["ignored_producer_nomination"] = "The final three are nominated automatically."
    nomination_event = _create_event(
        connection=connection,
        season_id=season.id,
        week_id=week.id,
        day_number=1,
        event_type=EventType.NOMINATION,
        description=f"{nominee_1.name} and {nominee_2.name} are automatically on the block.",
        involved_ids=[hoh.id, nominee_1.id, nominee_2.id],
        data=nomination_data,
    )
    events.append(nomination_event)
    if event_callback is not None:
        event_callback(
            "nomination",
            {
                "season_id": season.id,
                "week_number": week.week_number,
                "event": nomination_event.model_dump(mode="json"),
            },
        )
    _narrate_main_event(narrator, nomination_event, event_callback=event_callback)

    # The same social days as an ordinary week; day 3 has no veto competition.
    alliances: list[Alliance] = []
    for day_number in (2, 4, 5, 6):
        alliances = run_social_day(day_number)

    vote_result = run_sole_hoh_vote(
        hoh=hoh,
        nominee_a=nominee_1,
        nominee_b=nominee_2,
        week_id=week.id,
        connection=connection,
        rng=rng,
        relationships=relationships,
        alliances=alliances,
        campaign_effectiveness={
            nominee.id: calculate_campaign_effectiveness(nominee, [hoh], relationships)
            for nominee in (nominee_1, nominee_2)
        },
    )
    eviction_event = record_eviction(
        vote_result=vote_result,
        nominee_ids=(nominee_1.id, nominee_2.id),
        saved_nominee_id=None,
        day_number=7,
        vote_kind="sole_hoh_vote",
        extra_data=round_data,
    )
    return finish_week(
        eviction_event=eviction_event,
        vote_result=vote_result,
        saved_nominee_id=None,
        day_number=7,
    )


def run_week(
    season: Season,
    week_number: int,
    *,
    relationships: RelationshipNetwork,
    connection: sqlite3.Connection,
    rng: Random,
    similarity_bonuses: Mapping[tuple[int, int], float] | None = None,
    event_callback: EventCallback | None = None,
) -> Week:
    """
    Execute the full 10-phase weekly loop and return completed Week state.
    """
    rules = rules_for_config(season.config)
    configured_double_weeks = set(int(value) for value in season.config.get("double_eviction_weeks", []))
    is_double_eviction = week_number in configured_double_weeks
    week_id = _insert_week_row(
        connection,
        season_id=season.id,
        week_number=week_number,
        is_double_eviction=is_double_eviction,
    )
    week = Week(
        id=week_id,
        season_id=season.id,
        week_number=week_number,
        is_double_eviction=is_double_eviction,
        status=WeekStatus.ACTIVE,
    )
    events: list[Event] = []
    # Narration only: it has its own RNG and never influences gameplay.
    narrator = WeekNarrator(
        season_id=season.id,
        week_id=week.id,
        week_number=week_number,
        rules=rules,
        houseguests=season.houseguests,
        connection=connection,
    )
    run_social_day = partial(
        _run_social_day,
        season=season,
        week=week,
        rules=rules,
        relationships=relationships,
        similarity_bonuses=similarity_bonuses,
        connection=connection,
        rng=rng,
        narrator=narrator,
        events=events,
        event_callback=event_callback,
    )
    finish_week = partial(
        _finish_week,
        season=season,
        week=week,
        rules=rules,
        relationships=relationships,
        connection=connection,
        rng=rng,
        narrator=narrator,
        events=events,
        event_callback=event_callback,
    )
    record_eviction = partial(
        _record_eviction,
        season=season,
        week=week,
        rules=rules,
        connection=connection,
        events=events,
        event_callback=event_callback,
    )

    active_players = [houseguest for houseguest in season.houseguests if houseguest.status == HouseguestStatus.ACTIVE]
    if rules.final_three_single_hoh and len(active_players) == 3:
        return _run_final_three(
            season=season,
            week=week,
            relationships=relationships,
            connection=connection,
            rng=rng,
            narrator=narrator,
            events=events,
            event_callback=event_callback,
            run_social_day=run_social_day,
            record_eviction=record_eviction,
            finish_week=finish_week,
        )

    day_cursor = 1
    scheduled_twist_entries = resolve_twist_schedule_entries(season.config, week_number)
    active_twists: dict[str, tuple[object, dict[str, Any], dict[str, Any]]] = {}

    for twist_entry in scheduled_twist_entries:
        try:
            twist = create_twist(twist_entry["type"])
        except ValueError:
            continue
        activation_result = twist.activate(
            season,
            week,
            connection=connection,
            rng=rng,
            params=twist_entry.get("params", {}),
        )
        active_twists[twist_entry["type"]] = (twist, twist_entry.get("params", {}), activation_result)
        if event_callback is not None:
            event_callback(
                "twist_activated",
                {
                    "season_id": season.id,
                    "week_number": week_number,
                    "twist_type": twist_entry["type"],
                    "activation": activation_result,
                },
            )

    if event_callback is not None:
        event_callback(
            "week_started",
            {"season_id": season.id, "week_number": week_number},
        )

    # Phase 1: HoH competition.
    hoh_category = select_competition_category(season, week_number, rng=rng, connection=connection)
    outgoing_hoh_id = _get_outgoing_hoh_id(connection, season.id, week_number)
    hoh_competitors = get_eligible_competitors(
        season.houseguests,
        CompetitionType.HOH,
        week=None,
        rng=rng,
        outgoing_hoh_id=outgoing_hoh_id,
    )
    hoh_result = resolve_competition(
        competitors=hoh_competitors,
        category=hoh_category,
        modifier_map={},
        comp_type=CompetitionType.HOH,
        week_id=week.id,
        connection=connection,
        rng=rng,
    )
    if event_callback is not None:
        event_callback(
            "probability_distribution",
            {
                "season_id": season.id,
                "week_number": week_number,
                "competition_type": CompetitionType.HOH.value,
                "category": hoh_category.value,
                "distribution": [
                    {"houseguest_id": houseguest_id, "probability": probability}
                    for houseguest_id, probability in hoh_result.probability_distribution
                ],
            },
        )
    week.hoh_id = hoh_result.competition.winner_id
    _persist_week_state(connection, week)
    hoh_event = generate_competition_event(
        hoh_result.competition,
        season_id=season.id,
        day_number=day_cursor,
        connection=connection,
    )
    events.append(hoh_event)
    if event_callback is not None:
        event_callback(
            "competition_result",
            {
                "season_id": season.id,
                "week_number": week_number,
                "event": hoh_event.model_dump(mode="json"),
            },
        )
    if "pandoras_box" in active_twists:
        pandoras_twist, params, _ = active_twists["pandoras_box"]
        pandoras_result = pandoras_twist.resolve(
            season,
            week,
            relationships=relationships,
            connection=connection,
            rng=rng,
            params=params,
        )
        if event_callback is not None:
            event_callback(
                "twist_activated",
                {
                    "season_id": season.id,
                    "week_number": week_number,
                    "twist_type": "pandoras_box",
                    "result": pandoras_result,
                },
            )
    apply_event_to_relationships(hoh_event, season.houseguests, relationships, rng=rng, connection=connection)
    _narrate_main_event(narrator, hoh_event, event_callback=event_callback)

    # Phase 2: pre-nomination social days (1-2 days).
    pre_nom_days = 1 if rules.fixed_seven_day_week else rng.randint(1, 2)
    for _ in range(pre_nom_days):
        day_cursor += 1
        run_social_day(day_cursor)

    # Phase 3: nomination ceremony.
    hoh_houseguest = _get_houseguest_by_id(season.houseguests, week.hoh_id)
    alliances = _load_active_alliances(connection, season.id)
    forced_nominations = season.config.get("forced_nominations", {})
    forced_for_week = forced_nominations.get(str(week_number))
    if forced_for_week is not None:
        forced_hoh_id = int(forced_for_week.get("hoh_id", week.hoh_id))
        forced_nominee_1_id = int(forced_for_week["nominee_1_id"])
        forced_nominee_2_id = int(forced_for_week["nominee_2_id"])
        if forced_hoh_id != week.hoh_id:
            week.hoh_id = forced_hoh_id
            hoh_houseguest = _get_houseguest_by_id(season.houseguests, forced_hoh_id)
        plan = NominationPlan((forced_nominee_1_id, forced_nominee_2_id))
    else:
        pair = select_nominees(
            hoh=hoh_houseguest,
            houseguests=season.houseguests,
            relationships=relationships,
            alliances=alliances,
            rng=rng,
            emotions=nomination_emotions(connection, hoh_houseguest, week_number),
            current_week=week_number,
        )
        plan = plan_for_pair(hoh_houseguest, pair, season.houseguests, relationships, alliances)
    nominee_1_id, nominee_2_id = plan.nominees
    week.nominee_1_id = nominee_1_id
    week.nominee_2_id = nominee_2_id
    _persist_week_state(connection, week)
    nomination_event = _create_event(
        connection=connection,
        season_id=season.id,
        week_id=week.id,
        day_number=day_cursor,
        event_type=EventType.NOMINATION,
        description=(
            f"{hoh_houseguest.name} nominated "
            f"{_get_houseguest_by_id(season.houseguests, nominee_1_id).name} and "
            f"{_get_houseguest_by_id(season.houseguests, nominee_2_id).name}."
        ),
        involved_ids=[week.hoh_id, nominee_1_id, nominee_2_id],
        data={"hoh_id": week.hoh_id, "nominee_ids": [nominee_1_id, nominee_2_id]},
    )
    events.append(nomination_event)
    if event_callback is not None:
        event_callback(
            "nomination",
            {
                "season_id": season.id,
                "week_number": week_number,
                "event": nomination_event.model_dump(mode="json"),
            },
        )
    if "hacker" in active_twists:
        hacker_twist, params, _ = active_twists["hacker"]
        hacker_result = hacker_twist.resolve(
            season,
            week,
            relationships=relationships,
            connection=connection,
            rng=rng,
            params=params,
        )
        _persist_week_state(connection, week)
        if event_callback is not None:
            event_callback(
                "twist_activated",
                {
                    "season_id": season.id,
                    "week_number": week_number,
                    "twist_type": "hacker",
                    "result": hacker_result,
                },
            )
    apply_event_to_relationships(nomination_event, season.houseguests, relationships, rng=rng, connection=connection)
    _narrate_main_event(narrator, nomination_event, event_callback=event_callback)

    # Phase 4 + 5: veto player draw and veto competition.
    day_cursor += 1
    week_for_veto = Week(
        id=week.id,
        season_id=season.id,
        week_number=week.week_number,
        hoh_id=week.hoh_id,
        nominee_1_id=week.nominee_1_id,
        nominee_2_id=week.nominee_2_id,
        status=week.status,
    )
    veto_competitors = get_eligible_competitors(
        season.houseguests,
        CompetitionType.VETO,
        week=week_for_veto,
        rng=rng,
    )
    veto_category = CompetitionCategory(rng.choice(list(CompetitionCategory)).value)
    veto_result = resolve_competition(
        competitors=veto_competitors,
        category=veto_category,
        modifier_map={},
        comp_type=CompetitionType.VETO,
        week_id=week.id,
        connection=connection,
        rng=rng,
    )
    if event_callback is not None:
        event_callback(
            "probability_distribution",
            {
                "season_id": season.id,
                "week_number": week_number,
                "competition_type": CompetitionType.VETO.value,
                "category": veto_category.value,
                "distribution": [
                    {"houseguest_id": houseguest_id, "probability": probability}
                    for houseguest_id, probability in veto_result.probability_distribution
                ],
            },
        )
    week.veto_winner_id = veto_result.competition.winner_id
    _persist_week_state(connection, week)
    veto_comp_event = generate_competition_event(
        veto_result.competition,
        season_id=season.id,
        day_number=day_cursor,
        connection=connection,
    )
    events.append(veto_comp_event)
    if event_callback is not None:
        event_callback(
            "competition_result",
            {
                "season_id": season.id,
                "week_number": week_number,
                "event": veto_comp_event.model_dump(mode="json"),
            },
        )
    apply_event_to_relationships(veto_comp_event, season.houseguests, relationships, rng=rng, connection=connection)
    _narrate_main_event(narrator, veto_comp_event, event_callback=event_callback)

    # Phase 6: one social day post-veto, pre-ceremony.
    day_cursor += 1
    # Not broadcast live, as before; the events are stored like any other day.
    alliances = run_social_day(day_cursor, event_callback=None)

    # Phase 7: veto ceremony.
    nominee_1 = _get_houseguest_by_id(season.houseguests, week.nominee_1_id)
    nominee_2 = _get_houseguest_by_id(season.houseguests, week.nominee_2_id)
    veto_winner = _get_houseguest_by_id(season.houseguests, week.veto_winner_id)
    if plan.nominees != (nominee_1.id, nominee_2.id):
        plan = NominationPlan((nominee_1.id, nominee_2.id))
    veto_available = any(
        houseguest.status == HouseguestStatus.ACTIVE
        and houseguest.id not in {week.hoh_id, nominee_1.id, nominee_2.id, veto_winner.id}
        for houseguest in season.houseguests
    )
    if rules.precheck_veto and not veto_available:
        # Nobody could legally replace a saved nominee, so saving is not an option.
        decision_id = 3
    else:
        use_prob_1, use_prob_2, dont_use_prob = calculate_veto_decision_probability(
            veto_winner=veto_winner,
            plan=plan,
            houseguests=season.houseguests,
            nominees=(nominee_1, nominee_2),
            hoh=hoh_houseguest,
            relationships=relationships,
            alliances=alliances,
        )
        decision_id, _ = weighted_random_select(
            [(1, use_prob_1), (2, use_prob_2), (3, dont_use_prob)],
            rng=rng,
        )
    saved_nominee_id: int | None = None
    replacement_nominee_id: int | None = None
    if decision_id in {1, 2}:
        saved_nominee_id = nominee_1.id if decision_id == 1 else nominee_2.id
        saved_nominee = _get_houseguest_by_id(season.houseguests, saved_nominee_id)
        try:
            replacement_nominee_id = select_replacement_nominee(
                hoh=hoh_houseguest,
                original_nominees=(nominee_1, nominee_2),
                saved_nominee=saved_nominee,
                houseguests=season.houseguests,
                relationships=relationships,
                alliances=alliances,
                veto_winner_id=veto_winner.id,
                plan=plan,
                rng=rng,
                emotions=nomination_emotions(connection, hoh_houseguest, week_number),
                current_week=week_number,
            )
            week.veto_used = True
            if saved_nominee_id == nominee_1.id:
                week.nominee_1_id = replacement_nominee_id
            else:
                week.nominee_2_id = replacement_nominee_id
            week.replacement_nominee_id = replacement_nominee_id
        except ValueError:
            if rules.precheck_veto:
                raise
            # Legacy seasons: undo a save that has no legal replacement.
            week.veto_used = False
            saved_nominee_id = None
            replacement_nominee_id = None
    _persist_week_state(connection, week)
    veto_event = _create_event(
        connection=connection,
        season_id=season.id,
        week_id=week.id,
        day_number=day_cursor,
        event_type=EventType.VETO_CEREMONY,
        description="Veto ceremony completed.",
        involved_ids=[
            houseguest_id
            for houseguest_id in [week.hoh_id, week.nominee_1_id, week.nominee_2_id, week.veto_winner_id]
            if houseguest_id is not None
        ],
        data={
            "veto_winner_id": week.veto_winner_id,
            "veto_used": week.veto_used,
            "saved_id": (
                saved_nominee_id
                if saved_nominee_id is not None and saved_nominee_id != week.veto_winner_id
                else None
            ),
            "replacement_id": replacement_nominee_id,
            "veto_user_id": week.veto_winner_id,
            "veto_available": veto_available,
            "self_save": saved_nominee_id is not None and saved_nominee_id == week.veto_winner_id,
        },
    )
    events.append(veto_event)
    if event_callback is not None:
        event_callback(
            "veto_ceremony",
            {
                "season_id": season.id,
                "week_number": week_number,
                "event": veto_event.model_dump(mode="json"),
            },
        )
    apply_event_to_relationships(veto_event, season.houseguests, relationships, rng=rng, connection=connection)
    _narrate_main_event(narrator, veto_event, event_callback=event_callback)

    # Phase 8: campaign period (1-2 social days).
    campaign_days = 2 if rules.fixed_seven_day_week else rng.randint(1, 2)
    for _ in range(campaign_days):
        day_cursor += 1
        alliances = run_social_day(day_cursor)

    # Phase 9: live eviction vote.
    day_cursor += 1
    nominee_1 = _get_houseguest_by_id(season.houseguests, week.nominee_1_id)
    nominee_2 = _get_houseguest_by_id(season.houseguests, week.nominee_2_id)
    campaign_effectiveness = {
        nominee_1.id: calculate_campaign_effectiveness(nominee_1, season.houseguests, relationships),
        nominee_2.id: calculate_campaign_effectiveness(nominee_2, season.houseguests, relationships),
    }
    vote_result = run_eviction_vote(
        voters=season.houseguests,
        nominee_a=nominee_1,
        nominee_b=nominee_2,
        hoh=hoh_houseguest,
        week_id=week.id,
        connection=connection,
        rng=rng,
        relationships=relationships,
        alliances=alliances,
        campaign_effectiveness=campaign_effectiveness,
        active_house_size=len(
            [hg for hg in season.houseguests if hg.status == HouseguestStatus.ACTIVE]
        ),
        weighted_tiebreak=rules.weighted_hoh_tiebreak,
    )
    eviction_event = record_eviction(
        vote_result=vote_result,
        nominee_ids=(nominee_1.id, nominee_2.id),
        saved_nominee_id=saved_nominee_id,
        day_number=day_cursor,
    )

    if "battle_back" in active_twists:
        battle_back_twist, params, _ = active_twists["battle_back"]
        battle_back_result = battle_back_twist.resolve(
            season,
            week,
            relationships=relationships,
            connection=connection,
            rng=rng,
            params=params,
        )
        if event_callback is not None:
            event_callback(
                "twist_activated",
                {
                    "season_id": season.id,
                    "week_number": week_number,
                    "twist_type": "battle_back",
                    "result": battle_back_result,
                },
            )

    if "double_eviction" in active_twists:
        double_twist, params, _ = active_twists["double_eviction"]
        double_result = double_twist.resolve(
            season,
            week,
            relationships=relationships,
            connection=connection,
            rng=rng,
            params=params,
        )
        if event_callback is not None:
            event_callback(
                "twist_activated",
                {
                    "season_id": season.id,
                    "week_number": week_number,
                    "twist_type": "double_eviction",
                    "result": double_result,
                },
            )

    if "secret_power" in active_twists or season.config.get("active_secret_power"):
        secret_twist = active_twists.get("secret_power")
        secret_power_impl = secret_twist[0] if secret_twist is not None else create_twist("secret_power")
        secret_params = secret_twist[1] if secret_twist is not None else {}
        secret_result = secret_power_impl.resolve(
            season,
            week,
            relationships=relationships,
            connection=connection,
            rng=rng,
            params=secret_params,
        )
        if event_callback is not None:
            event_callback(
                "twist_activated",
                {
                    "season_id": season.id,
                    "week_number": week_number,
                    "twist_type": "secret_power",
                    "result": secret_result,
                },
            )
    return finish_week(
        eviction_event=eviction_event,
        vote_result=vote_result,
        saved_nominee_id=saved_nominee_id,
        day_number=day_cursor,
    )


__all__ = ["check_double_eviction", "check_jury_phase", "run_week"]
