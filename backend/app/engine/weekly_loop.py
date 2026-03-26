"""Weekly game loop orchestrator."""

from __future__ import annotations

import json
from random import Random
import sqlite3
from typing import Mapping, Sequence

from backend.app.engine.competitions import (
    generate_competition_event,
    get_eligible_competitors,
    resolve_competition,
    select_competition_category,
)
from backend.app.engine.modifiers import apply_modifier, get_active_modifiers
from backend.app.engine.narrative import generate_narrative
from backend.app.engine.nominations import (
    calculate_veto_decision_probability,
    select_nominees,
    select_replacement_nominee,
)
from backend.app.engine.probability import weighted_random_select
from backend.app.engine.relationships import apply_event_to_relationships, update_relationship
from backend.app.engine.social import simulate_day
from backend.app.engine.voting import (
    calculate_campaign_effectiveness,
    run_eviction_vote,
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


def check_jury_phase(
    season: Season,
    evicted_houseguest: Houseguest,
    *,
    connection: sqlite3.Connection,
) -> HouseguestStatus:
    """Route evictee to jury status once jury phase threshold is reached."""
    jury_start_remaining = int(season.config.get("jury_start", 9))
    remaining_active = len([houseguest for houseguest in season.houseguests if houseguest.status == HouseguestStatus.ACTIVE])

    if remaining_active <= jury_start_remaining and remaining_active > 1:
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


def run_week(
    season: Season,
    week_number: int,
    *,
    relationships: RelationshipNetwork,
    connection: sqlite3.Connection,
    rng: Random,
    similarity_bonuses: Mapping[tuple[int, int], float] | None = None,
) -> Week:
    """
    Execute the full 10-phase weekly loop and return completed Week state.
    """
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
    houseguest_lookup = {houseguest.id: houseguest for houseguest in season.houseguests}
    day_cursor = 1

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
    week.hoh_id = hoh_result.competition.winner_id
    _persist_week_state(connection, week)
    hoh_event = generate_competition_event(
        hoh_result.competition,
        season_id=season.id,
        day_number=day_cursor,
        connection=connection,
    )
    events.append(hoh_event)
    apply_event_to_relationships(hoh_event, season.houseguests, relationships, rng=rng, connection=connection)
    generate_narrative(
        event=hoh_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=rng,
    )

    # Phase 2: pre-nomination social days (1-2 days).
    pre_nom_days = rng.randint(1, 2)
    for _ in range(pre_nom_days):
        day_cursor += 1
        alliances = _load_active_alliances(connection, season.id)
        modifiers = _load_all_active_modifiers(connection, season.houseguests)
        events.extend(
            simulate_day(
                day_number=day_cursor,
                houseguests=season.houseguests,
                relationships=relationships,
                similarity_bonuses=similarity_bonuses,
                alliances=alliances,
                modifiers=modifiers,
                rng=rng,
                connection=connection,
                season_id=season.id,
                week_id=week.id,
            )
        )

    # Phase 3: nomination ceremony.
    hoh_houseguest = _get_houseguest_by_id(season.houseguests, week.hoh_id)
    alliances = _load_active_alliances(connection, season.id)
    nominee_1_id, nominee_2_id = select_nominees(
        hoh=hoh_houseguest,
        houseguests=season.houseguests,
        relationships=relationships,
        alliances=alliances,
        rng=rng,
    )
    week.nominee_1_id = nominee_1_id
    week.nominee_2_id = nominee_2_id
    _persist_week_state(connection, week)
    nomination_event = _create_event(
        connection=connection,
        season_id=season.id,
        week_id=week.id,
        day_number=day_cursor,
        event_type=EventType.NOMINATION,
        description=f"HoH nominated HG {nominee_1_id} and HG {nominee_2_id}.",
        involved_ids=[week.hoh_id, nominee_1_id, nominee_2_id],
        data={"hoh_id": week.hoh_id, "nominee_ids": [nominee_1_id, nominee_2_id]},
    )
    events.append(nomination_event)
    apply_event_to_relationships(nomination_event, season.houseguests, relationships, rng=rng, connection=connection)
    generate_narrative(
        event=nomination_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=rng,
    )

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
    week.veto_winner_id = veto_result.competition.winner_id
    _persist_week_state(connection, week)
    veto_comp_event = generate_competition_event(
        veto_result.competition,
        season_id=season.id,
        day_number=day_cursor,
        connection=connection,
    )
    events.append(veto_comp_event)
    apply_event_to_relationships(veto_comp_event, season.houseguests, relationships, rng=rng, connection=connection)
    generate_narrative(
        event=veto_comp_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=rng,
    )

    # Phase 6: one social day post-veto, pre-ceremony.
    day_cursor += 1
    alliances = _load_active_alliances(connection, season.id)
    modifiers = _load_all_active_modifiers(connection, season.houseguests)
    events.extend(
        simulate_day(
            day_number=day_cursor,
            houseguests=season.houseguests,
            relationships=relationships,
            similarity_bonuses=similarity_bonuses,
            alliances=alliances,
            modifiers=modifiers,
            rng=rng,
            connection=connection,
            season_id=season.id,
            week_id=week.id,
        )
    )

    # Phase 7: veto ceremony.
    nominee_1 = _get_houseguest_by_id(season.houseguests, week.nominee_1_id)
    nominee_2 = _get_houseguest_by_id(season.houseguests, week.nominee_2_id)
    veto_winner = _get_houseguest_by_id(season.houseguests, week.veto_winner_id)
    use_prob_1, use_prob_2, dont_use_prob = calculate_veto_decision_probability(
        veto_winner=veto_winner,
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
                rng=rng,
            )
            week.veto_used = True
            if saved_nominee_id == nominee_1.id:
                week.nominee_1_id = replacement_nominee_id
            else:
                week.nominee_2_id = replacement_nominee_id
            week.replacement_nominee_id = replacement_nominee_id
        except ValueError:
            # Endgame edge case: no legal replacement nominee exists.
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
        },
    )
    events.append(veto_event)
    apply_event_to_relationships(veto_event, season.houseguests, relationships, rng=rng, connection=connection)
    generate_narrative(
        event=veto_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=rng,
    )

    # Phase 8: campaign period (1-2 social days).
    campaign_days = rng.randint(1, 2)
    for _ in range(campaign_days):
        day_cursor += 1
        alliances = _load_active_alliances(connection, season.id)
        modifiers = _load_all_active_modifiers(connection, season.houseguests)
        events.extend(
            simulate_day(
                day_number=day_cursor,
                houseguests=season.houseguests,
                relationships=relationships,
                similarity_bonuses=similarity_bonuses,
                alliances=alliances,
                modifiers=modifiers,
                rng=rng,
                connection=connection,
                season_id=season.id,
                week_id=week.id,
            )
        )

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
    )
    week.evicted_id = vote_result.evicted_id
    evicted_houseguest = _get_houseguest_by_id(season.houseguests, week.evicted_id)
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
        day_number=day_cursor,
        event_type=EventType.EVICTION,
        description=f"HG {week.evicted_id} was evicted.",
        involved_ids=[nominee_1.id, nominee_2.id, week.evicted_id],
        data={
            "evicted_id": week.evicted_id,
            "vote_tally": vote_result.tally,
            "tie_breaker_used": vote_result.tie_breaker_used,
            "hoh_tiebreak_vote": vote_result.hoh_tiebreak_vote,
        },
    )
    events.append(eviction_event)
    apply_event_to_relationships(eviction_event, season.houseguests, relationships, rng=rng, connection=connection)
    generate_narrative(
        event=eviction_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=rng,
    )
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
            day_number=day_cursor,
            reason="eviction_vote_against_me",
            source_event_type=EventType.EVICTION.value,
        )

    # Phase 10: post-eviction processing.
    for houseguest in season.houseguests:
        if houseguest.status != HouseguestStatus.ACTIVE or houseguest.id == week.evicted_id:
            continue
        relationship = relationships.get_relationship(houseguest.id, week.evicted_id)
        if relationship is None:
            continue
        if relationship.personal_affinity > 40.0:
            apply_modifier(
                houseguest_id=houseguest.id,
                stat_name=AttributeName.COMPOSURE,
                magnitude=-4.0,
                duration_days=2,
                source_event_id=eviction_event.id,
                connection=connection,
            )

    check_double_eviction(season, week, connection=connection)
    week.status = WeekStatus.COMPLETE
    _persist_week_state(connection, week)
    week.events = events
    return week


__all__ = ["check_double_eviction", "check_jury_phase", "run_week"]
