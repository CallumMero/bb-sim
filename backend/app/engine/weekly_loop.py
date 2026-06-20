"""Weekly game loop orchestrator."""

from __future__ import annotations

import json
from random import Random
import sqlite3
from typing import Any, Callable, Mapping, Sequence

from backend.app.engine.competitions import (
    generate_competition_event,
    get_eligible_competitors,
    resolve_competition,
    select_competition_category,
)
from backend.app.engine.modifiers import apply_modifier, get_active_modifiers
from backend.app.engine.narrative import generate_confessional, generate_narrative
from backend.app.engine.nominations import (
    calculate_veto_decision_probability,
    select_nominees,
    select_replacement_nominee,
)
from backend.app.engine.jury_perception import evolve_jury_perception_week
from backend.app.engine.personality_drift import apply_weekly_personality_drift
from backend.app.engine.probability import weighted_random_select
from backend.app.engine.relationships import apply_event_to_relationships, update_relationship
from backend.app.engine.social import simulate_day
from backend.app.engine.threat_heat import update_threat_heat_for_week
from backend.app.engine.twists import create_twist, resolve_twist_schedule_entries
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


def _build_full_narrative_lookup(
    connection: sqlite3.Connection,
    season_id: int,
    season_houseguests: Sequence[Houseguest],
) -> dict[int, Houseguest]:
    """Build a houseguest lookup that includes ALL season houseguests for narrative use.

    `season_houseguests` comes from `_load_season_model` which loads every
    houseguest row regardless of status (active, evicted, jury).  The connection
    and season_id arguments are accepted for API symmetry and future extension;
    the in-memory list is the authoritative source.

    This is narrative-only: never used for gameplay decisions.
    """
    # Include all houseguests regardless of status so that betrayal, alliance,
    # eviction, and finale narratives can resolve names for non-active players.
    return {hg.id: hg for hg in season_houseguests}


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


# At most this many GENERIC social-beat lines are narrated per week.  Generic
# beats are the DIARY_ROOM social-interaction events emitted for every daily
# pairing (rendered as "share a house moment..." / "Another social beat lands
# as..." filler).  Meaningful beats (ARGUMENT, BONDING) are NOT capped and do
# NOT count against this budget.
_GENERIC_SOCIAL_NARRATE_CAP_PER_WEEK: int = 3


def _generic_social_significance(event: Event) -> float:
    """Rank a generic social beat by relationship impact (higher = more significant).

    Larger swings (positive or negative) are preferred so the few lines that do
    surface are the most consequential.  Falls back to 0.0 when no probability
    data is present.
    """
    data = event.data or {}
    positive = float(data.get("positive_probability", 0.0) or 0.0)
    negative = float(data.get("negative_probability", 0.0) or 0.0)
    # Distance from a flat neutral outcome: bigger means a more decisive beat.
    return abs(positive - negative)


def _emit_social_narrative(
    social_events: Sequence[Event],
    *,
    season_id: int,
    week_number: int,
    houseguest_lookup: Mapping[int, Houseguest],
    connection: sqlite3.Connection,
    generic_budget: list[int] | None = None,
) -> None:
    """Generate narrative lines for social beats without changing callback payloads.

    `generic_budget` is a single-element mutable list carrying the remaining
    number of GENERIC social-beat lines allowed for the current week.  Because
    this function is invoked several times within one week (pre-nom, mid-week,
    campaign), the caller threads the same list through every call so the cap
    persists across them.  ARGUMENT / BONDING beats are always narrated and do
    not draw down the budget.
    """
    # Always-narrate meaningful beats vs. capped generic filler.
    meaningful: list[Event] = []
    generic: list[Event] = []
    for social_event in social_events:
        if social_event.event_type in {EventType.ARGUMENT, EventType.BONDING}:
            meaningful.append(social_event)
        elif social_event.event_type == EventType.DIARY_ROOM:
            generic.append(social_event)
        # Any other event types are not narrated here (unchanged behaviour).

    def _narrate(event: Event) -> None:
        generate_narrative(
            event=event,
            houseguest_lookup=houseguest_lookup,
            connection=connection,
            rng=_narrative_rng(
                season_id=season_id,
                week_number=week_number,
                event_id=event.id,
                channel=5,
            ),
        )

    for event in meaningful:
        _narrate(event)

    # Most significant generic beats first, so the budget is spent on the
    # weightiest moments rather than the first few arbitrary pairings.
    generic.sort(key=_generic_social_significance, reverse=True)
    for event in generic:
        if generic_budget is not None and generic_budget[0] <= 0:
            break
        _narrate(event)
        if generic_budget is not None:
            generic_budget[0] -= 1


# Event types narrated by the dramatic sweep.
# "alliance_exposed" is intentionally excluded: it is internal churn and floods
# the recap feed (~96 events in an 8-houseguest season).  Betrayal and twist are
# always narrated.  Alliance_formed / alliance_dissolved are narrated selectively
# (see _emit_dramatic_narrative for the member-count + per-week cap logic).
_NARRATE_EVENT_TYPES: frozenset[str] = frozenset(
    {
        EventType.BETRAYAL.value,
        EventType.ALLIANCE_FORMED.value,
        EventType.ALLIANCE_DISSOLVED.value,
        EventType.TWIST.value,
    }
)

# Alliance events with fewer than this many members are skipped (not dramatic
# enough to surface in the per-week recap).
_ALLIANCE_NARRATE_MIN_MEMBERS: int = 3

# At most this many alliance-type narrative lines are emitted per week.
# Betrayal and twist do NOT count against this cap.
_ALLIANCE_NARRATE_CAP_PER_WEEK: int = 2

# Alliance event types — used to gate the per-week cap logic.
_ALLIANCE_EVENT_TYPES: frozenset[str] = frozenset(
    {
        EventType.ALLIANCE_FORMED.value,
        EventType.ALLIANCE_DISSOLVED.value,
    }
)


def _emit_dramatic_narrative(
    *,
    season_id: int,
    week_id: int,
    week_number: int,
    houseguest_lookup: Mapping[int, Houseguest],
    connection: sqlite3.Connection,
) -> None:
    """Narrate betrayal/alliance/twist events created during this week.

    These events are inserted as side-effects deep inside alliances.py and
    the twist modules, not returned to the weekly loop's event list.  This
    post-step sweep queries for any un-narrated events of those types that
    belong to the current week OR that have week_id=NULL for this season
    (alliance/betrayal events are written with week_id=None by alliances.py).

    Selectivity rules (senior's decision):
    - BETRAYAL: always narrate (rare, high drama).
    - TWIST: always narrate.
    - alliance_exposed: never narrate — excluded from _NARRATE_EVENT_TYPES.
    - ALLIANCE_FORMED / ALLIANCE_DISSOLVED: narrate only if member count >= 3,
      and cap total alliance narrations at _ALLIANCE_NARRATE_CAP_PER_WEEK per
      week.  Events with the most members are preferred (sorted desc by size).

    It mirrors the _emit_social_narrative isolation pattern: no gameplay RNG
    is touched, no callback payloads are changed, state_changes in those
    templates are [] by contract.
    """
    try:
        type_placeholders = ", ".join("?" for _ in _NARRATE_EVENT_TYPES)
        rows = connection.execute(
            """
            SELECT e.id, e.season_id, e.week_id, e.day_number, e.event_type,
                   e.description, e.involved_houseguests_json, e.data_json
            FROM events e
            WHERE (e.week_id = ? OR (e.week_id IS NULL AND e.season_id = ?))
              AND e.event_type IN ({placeholders})
              AND NOT EXISTS (
                  SELECT 1 FROM narrative_log nl WHERE nl.event_id = e.id
              )
            ORDER BY e.id ASC;
            """.format(placeholders=type_placeholders),
            (week_id, season_id, *list(_NARRATE_EVENT_TYPES)),
        ).fetchall()
    except Exception:  # noqa: BLE001
        return

    # --- selectivity: separate alliance rows from always-narrate rows ----------
    # Alliance rows are sorted by member count descending so the largest /
    # most significant alliances are narrated first when the cap is reached.
    always_rows = []
    alliance_rows = []
    for row in rows:
        if str(row["event_type"]) in _ALLIANCE_EVENT_TYPES:
            alliance_rows.append(row)
        else:
            always_rows.append(row)

    def _member_count(row: Any) -> int:
        """Return member count from data_json or involved_houseguests_json."""
        try:
            data = json.loads(row["data_json"] or "{}")
            member_ids = data.get("member_ids")
            if member_ids:
                return len(member_ids)
        except Exception:  # noqa: BLE001
            pass
        try:
            involved = json.loads(row["involved_houseguests_json"] or "[]")
            return len(involved)
        except Exception:  # noqa: BLE001
            return 0

    # Filter to "major" alliances (>= min members), then take the top-N by size.
    major_alliance_rows = [r for r in alliance_rows if _member_count(r) >= _ALLIANCE_NARRATE_MIN_MEMBERS]
    major_alliance_rows.sort(key=_member_count, reverse=True)
    capped_alliance_rows = major_alliance_rows[:_ALLIANCE_NARRATE_CAP_PER_WEEK]

    rows_to_narrate = always_rows + capped_alliance_rows

    for row in rows_to_narrate:
        try:
            involved_raw = row["involved_houseguests_json"] or "[]"
            data_raw = row["data_json"] or "{}"
            involved_ids = json.loads(involved_raw) if isinstance(involved_raw, str) else []
            data_dict = json.loads(data_raw) if isinstance(data_raw, str) else {}
            event_type_str = str(row["event_type"])
            mapped_event_type = EventType(event_type_str)

            event_obj = Event(
                id=int(row["id"]),
                season_id=int(row["season_id"]),
                week_id=int(row["week_id"]) if row["week_id"] is not None else None,
                day_number=int(row["day_number"]),
                event_type=mapped_event_type,
                description=str(row["description"]),
                involved_houseguests=[int(i) for i in involved_ids],
                data=data_dict,
            )
            generate_narrative(
                event=event_obj,
                houseguest_lookup=houseguest_lookup,
                connection=connection,
                rng=_narrative_rng(
                    season_id=season_id,
                    week_number=week_number,
                    event_id=event_obj.id,
                    channel=9,
                ),
            )
        except Exception:  # noqa: BLE001
            # Individual narrative failures must never abort the weekly loop.
            continue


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


def _narrative_rng(*, season_id: int, week_number: int, event_id: int | None, channel: int) -> Random:
    """Return deterministic narrative RNG isolated from gameplay RNG."""
    event_component = event_id if event_id is not None else 0
    seed = (
        (season_id * 1_000_003)
        + (week_number * 10_007)
        + (event_component * 97)
        + (channel * 13)
    )
    return Random(seed)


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
    event_callback: EventCallback | None = None,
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
    # Build a narrative-purpose lookup that includes ALL houseguests in the season
    # (active, evicted, jury) so that names resolve correctly in betrayal, finale,
    # and other dramatic narration that references non-active houseguests.
    # Gameplay code uses season.houseguests / season.active_houseguests directly.
    houseguest_lookup = _build_full_narrative_lookup(connection, season.id, season.houseguests)
    # Per-week budget for generic social-beat narration (filler).  Threaded
    # through every _emit_social_narrative call this week so the cap persists
    # across the pre-nom, mid-week, and campaign social phases.
    generic_social_budget = [_GENERIC_SOCIAL_NARRATE_CAP_PER_WEEK]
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
    generate_narrative(
        event=hoh_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=_narrative_rng(
            season_id=season.id,
            week_number=week_number,
            event_id=hoh_event.id,
            channel=1,
        ),
    )
    hoh_winner = _get_houseguest_by_id(season.houseguests, week.hoh_id)
    confessional_text = generate_confessional(
        houseguest=hoh_winner,
        event=hoh_event,
        connection=connection,
        rng=_narrative_rng(
            season_id=season.id,
            week_number=week_number,
            event_id=hoh_event.id,
            channel=2,
        ),
    )
    if event_callback is not None:
        event_callback(
            "confessional",
            {
                "season_id": season.id,
                "week_number": week_number,
                "houseguest_id": hoh_winner.id,
                "content": confessional_text,
            },
        )

    # Phase 2: pre-nomination social days (1-2 days).
    pre_nom_days = rng.randint(1, 2)
    for _ in range(pre_nom_days):
        day_cursor += 1
        alliances = _load_active_alliances(connection, season.id)
        modifiers = _load_all_active_modifiers(connection, season.houseguests)
        new_social_events = simulate_day(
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
        events.extend(new_social_events)
        _emit_social_narrative(
            new_social_events,
            season_id=season.id,
            week_number=week_number,
            houseguest_lookup=houseguest_lookup,
            connection=connection,
            generic_budget=generic_social_budget,
        )
        if event_callback is not None:
            for social_event in new_social_events:
                if social_event.event_type not in {EventType.DIARY_ROOM, EventType.ARGUMENT, EventType.BONDING}:
                    continue
                event_callback(
                    "social_event",
                    {
                        "season_id": season.id,
                        "week_number": week_number,
                        "event": social_event.model_dump(mode="json"),
                    },
                )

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
        nominee_1_id, nominee_2_id = forced_nominee_1_id, forced_nominee_2_id
    else:
        nominee_1_id, nominee_2_id = select_nominees(
            hoh=hoh_houseguest,
            houseguests=season.houseguests,
            relationships=relationships,
            alliances=alliances,
            rng=rng,
            current_week=week_number,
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
    generate_narrative(
        event=nomination_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=_narrative_rng(
            season_id=season.id,
            week_number=week_number,
            event_id=nomination_event.id,
            channel=1,
        ),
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
    generate_narrative(
        event=veto_comp_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=_narrative_rng(
            season_id=season.id,
            week_number=week_number,
            event_id=veto_comp_event.id,
            channel=1,
        ),
    )

    # Phase 6: one social day post-veto, pre-ceremony.
    day_cursor += 1
    alliances = _load_active_alliances(connection, season.id)
    modifiers = _load_all_active_modifiers(connection, season.houseguests)
    midweek_social_events = simulate_day(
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
    events.extend(midweek_social_events)
    _emit_social_narrative(
        midweek_social_events,
        season_id=season.id,
        week_number=week_number,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        generic_budget=generic_social_budget,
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
                current_week=week_number,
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
    generate_narrative(
        event=veto_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=_narrative_rng(
            season_id=season.id,
            week_number=week_number,
            event_id=veto_event.id,
            channel=1,
        ),
    )

    # Phase 8: campaign period (1-2 social days).
    campaign_days = rng.randint(1, 2)
    for _ in range(campaign_days):
        day_cursor += 1
        alliances = _load_active_alliances(connection, season.id)
        modifiers = _load_all_active_modifiers(connection, season.houseguests)
        new_social_events = simulate_day(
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
        events.extend(new_social_events)
        _emit_social_narrative(
            new_social_events,
            season_id=season.id,
            week_number=week_number,
            houseguest_lookup=houseguest_lookup,
            connection=connection,
            generic_budget=generic_social_budget,
        )
        if event_callback is not None:
            for social_event in new_social_events:
                if social_event.event_type not in {EventType.DIARY_ROOM, EventType.ARGUMENT, EventType.BONDING}:
                    continue
                event_callback(
                    "social_event",
                    {
                        "season_id": season.id,
                        "week_number": week_number,
                        "event": social_event.model_dump(mode="json"),
                    },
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
    if event_callback is not None:
        for cast_vote_result in vote_result.votes:
            event_callback(
                "vote_cast",
                {
                    "season_id": season.id,
                    "week_number": week_number,
                    "voter_id": cast_vote_result.voter_id,
                    "voted_to_evict_id": cast_vote_result.voted_to_evict_id,
                    "probability_evict_a": cast_vote_result.probability_evict_a,
                    "probability_evict_b": cast_vote_result.probability_evict_b,
                    "roll_value": cast_vote_result.roll_value,
                },
            )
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
        week_number=week_number,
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
    if event_callback is not None:
        event_callback(
            "eviction",
            {
                "season_id": season.id,
                "week_number": week_number,
                "event": eviction_event.model_dump(mode="json"),
            },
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
    apply_event_to_relationships(eviction_event, season.houseguests, relationships, rng=rng, connection=connection)
    generate_narrative(
        event=eviction_event,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
        rng=_narrative_rng(
            season_id=season.id,
            week_number=week_number,
            event_id=eviction_event.id,
            channel=1,
        ),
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
        week_number=week_number,
        hoh_id=week.hoh_id,
        nominee_ids=[week.nominee_1_id, week.nominee_2_id, saved_nominee_id],
        replacement_nominee_id=week.replacement_nominee_id,
        evicted_id=week.evicted_id,
        connection=connection,
        rng=rng,
    )
    jury_perception_summary = evolve_jury_perception_week(
        season.houseguests,
        season_id=season.id,
        week_id=week.id,
        week_number=week_number,
        relationships=relationships,
        connection=connection,
        rng=rng,
    )
    if event_callback is not None:
        event_callback(
            "modifier_applied",
            {
                "season_id": season.id,
                "week_number": week_number,
                "reason": "weekly_modifier_resolution",
                "double_eviction_bonus_applied": is_double,
            },
        )
        if is_double:
            event_callback(
                "twist_activated",
                {
                    "season_id": season.id,
                    "week_number": week_number,
                    "twist_type": "double_eviction",
                },
            )
        event_callback(
            "drift_processed",
            {
                "season_id": season.id,
                "week_number": week_number,
                "houseguest_updates": drift_summary,
            },
        )
        event_callback(
            "jury_perception_updated",
            {
                "season_id": season.id,
                "week_number": week_number,
                "juror_updates": jury_perception_summary,
            },
        )

    if event_callback is not None:
        # This event category is emitted every week so frontend queues stay predictable.
        event_callback(
            "alliance_event",
            {
                "season_id": season.id,
                "week_number": week_number,
                "note": "Alliance checks completed for this week.",
            },
        )

    week.status = WeekStatus.COMPLETE
    _persist_week_state(connection, week)
    week.events = events

    # Phase-2B: narrate betrayal/alliance/twist events created during this week.
    _emit_dramatic_narrative(
        season_id=season.id,
        week_id=week.id,
        week_number=week_number,
        houseguest_lookup=houseguest_lookup,
        connection=connection,
    )

    if event_callback is not None:
        event_callback(
            "week_complete",
            {
                "season_id": season.id,
                "week_number": week_number,
                "evicted_id": week.evicted_id,
                "hoh_id": week.hoh_id,
            },
           )
    return week


__all__ = ["check_double_eviction", "check_jury_phase", "run_week"]
