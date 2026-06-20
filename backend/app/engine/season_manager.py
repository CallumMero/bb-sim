"""Season lifecycle management and configuration orchestration."""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
from random import Random
import sqlite3
from typing import Any, Callable, Mapping, Sequence

from backend.app.database import get_connection, transaction
from backend.app.engine.aging import age_all_houseguests
from backend.app.engine.aging import get_current_age, get_effective_attributes
from backend.app.engine.between_seasons import process_all_between_season, resolve_all_active_showmances_after_season
from backend.app.engine.jury_perception import build_jury_vote_tickets
from backend.app.engine.ticket_calculations import tickets_to_probability_distribution
from backend.app.engine.mortality import run_mortality_check_for_universe
from backend.app.engine.probability import weighted_random_select
from backend.app.engine.personality_drift import load_houseguest_drift_summary_map
from backend.app.engine.reputation import (
    apply_alliance_magnet_effect,
    apply_confidence_modifier,
    apply_reputation_to_initial_relationships,
    load_reputation_for_global_houseguest,
    update_reputation_scores_for_season,
)
from backend.app.engine.relationships import initialize_relationships
from backend.app.engine.roster import register_houseguest, update_post_season
from backend.app.engine.similarity import initialize_similarity_bonuses
from backend.app.engine.event_engine import generate_event_narrative, reset_season_template_state
from backend.app.engine.weekly_loop import run_week
from backend.app.models.event import Event, EventType
from backend.app.generation.generator import generate_cast
from backend.app.models.alliance import Alliance, AllianceStatus
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.app.models.season import Season, SeasonStatus
from backend.app.models.week import Week
from backend.db.migrations import init_database
from backend.db.queries import (
    get_season as get_season_row,
    insert_attribute,
    insert_event,
    insert_houseguest,
    insert_season,
)

DEFAULT_FINALE_THRESHOLD: int = 2
EventCallback = Callable[[str, dict[str, Any]], None]


def _safe_json_object(payload: str | None) -> dict[str, Any]:
    """Decode JSON text into dict form with a safe fallback."""
    if payload is None or payload == "":
        return {}
    try:
        decoded = json.loads(payload)
    except json.JSONDecodeError:
        return {}
    return decoded if isinstance(decoded, dict) else {}


def _load_houseguests(connection: sqlite3.Connection, season_id: int) -> list[Houseguest]:
    """Load all houseguests + attributes for one season."""
    drift_summary_map = load_houseguest_drift_summary_map(connection, season_id=season_id)
    houseguest_rows = connection.execute(
        """
        SELECT *
        FROM houseguests
        WHERE season_id = ?
        ORDER BY id ASC;
        """,
        (season_id,),
    ).fetchall()
    houseguests: list[Houseguest] = []
    for row in houseguest_rows:
        attribute_rows = connection.execute(
            """
            SELECT stat_name, base_value, current_value
            FROM attributes
            WHERE houseguest_id = ?
            ORDER BY stat_name ASC;
            """,
            (row["id"],),
        ).fetchall()
        attributes = {
            AttributeName(str(attribute_row["stat_name"])): Attribute(
                houseguest_id=int(row["id"]),
                stat_name=AttributeName(str(attribute_row["stat_name"])),
                base_value=int(attribute_row["base_value"]),
                current_value=float(attribute_row["current_value"]),
            )
            for attribute_row in attribute_rows
        }
        houseguests.append(
            Houseguest(
                id=int(row["id"]),
                season_id=int(row["season_id"]),
                name=str(row["name"]),
                age=int(row["age"]),
                hometown=str(row["hometown"]),
                occupation=str(row["occupation"]),
                archetype=str(row["archetype"]),
                status=HouseguestStatus(str(row["status"])),
                eviction_week=int(row["eviction_week"]) if row["eviction_week"] is not None else None,
                finish_position=int(row["finish_position"]) if row["finish_position"] is not None else None,
                threat_heat=float(row["threat_heat"]) if row["threat_heat"] is not None else 0.0,
                winning_streak=int(row["winning_streak"]) if row["winning_streak"] is not None else 0,
                streak_last_win_week=(
                    int(row["streak_last_win_week"]) if row["streak_last_win_week"] is not None else None
                ),
                drift_total_delta=float(drift_summary_map.get(int(row["id"]), {}).get("drift_total_delta", 0.0)),
                drift_total_magnitude=float(
                    drift_summary_map.get(int(row["id"]), {}).get("drift_total_magnitude", 0.0)
                ),
                drift_last_week_magnitude=float(
                    drift_summary_map.get(int(row["id"]), {}).get("drift_last_week_magnitude", 0.0)
                ),
                drift_last_week=(
                    int(drift_summary_map.get(int(row["id"]), {}).get("drift_last_week"))
                    if drift_summary_map.get(int(row["id"]), {}).get("drift_last_week") is not None
                    else None
                ),
                attributes=AttributeSet(attributes=attributes),
            )
        )
    return houseguests


def _load_relationship_network(connection: sqlite3.Connection, season_id: int) -> RelationshipNetwork:
    """Load relationship network for one season."""
    relationship_rows = connection.execute(
        """
        SELECT houseguest_a_id, houseguest_b_id, personal_affinity, strategic_assessment, trust
        FROM relationships
        WHERE season_id = ?
        ORDER BY houseguest_a_id ASC, houseguest_b_id ASC;
        """,
        (season_id,),
    ).fetchall()
    relationships = [
        Relationship(
            houseguest_a_id=int(row["houseguest_a_id"]),
            houseguest_b_id=int(row["houseguest_b_id"]),
            personal_affinity=float(row["personal_affinity"]),
            strategic_assessment=float(row["strategic_assessment"]),
            trust=float(row["trust"]),
        )
        for row in relationship_rows
    ]
    return RelationshipNetwork(season_id=season_id, relationships=relationships)


def _load_similarity_map(connection: sqlite3.Connection, season_id: int) -> dict[tuple[int, int], float]:
    """Load pair similarity bonuses for season houseguest ids."""
    rows = connection.execute(
        """
        SELECT sb.houseguest_a_id, sb.houseguest_b_id, sb.total_bonus
        FROM similarity_bonuses sb
        INNER JOIN houseguests hga ON hga.id = sb.houseguest_a_id
        INNER JOIN houseguests hgb ON hgb.id = sb.houseguest_b_id
        WHERE hga.season_id = ? AND hgb.season_id = ?;
        """,
        (season_id, season_id),
    ).fetchall()
    return {
        (int(row["houseguest_a_id"]), int(row["houseguest_b_id"])): float(row["total_bonus"])
        for row in rows
    }


def _load_alliances(connection: sqlite3.Connection, season_id: int) -> list[Alliance]:
    """Load all alliances for season state responses."""
    rows = connection.execute(
        """
        SELECT *
        FROM alliances
        WHERE season_id = ?
        ORDER BY id ASC;
        """,
        (season_id,),
    ).fetchall()
    alliances: list[Alliance] = []
    for row in rows:
        member_rows = connection.execute(
            """
            SELECT houseguest_id
            FROM alliance_members
            WHERE alliance_id = ?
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


def _load_weeks(connection: sqlite3.Connection, season_id: int) -> list[Week]:
    """Load all week rows for season state responses."""
    rows = connection.execute(
        """
        SELECT *
        FROM weeks
        WHERE season_id = ?
        ORDER BY week_number ASC;
        """,
        (season_id,),
    ).fetchall()
    return [
        Week(
            id=int(row["id"]),
            season_id=int(row["season_id"]),
            week_number=int(row["week_number"]),
            hoh_id=int(row["hoh_id"]) if row["hoh_id"] is not None else None,
            nominee_1_id=int(row["nominee_1_id"]) if row["nominee_1_id"] is not None else None,
            nominee_2_id=int(row["nominee_2_id"]) if row["nominee_2_id"] is not None else None,
            veto_winner_id=int(row["veto_winner_id"]) if row["veto_winner_id"] is not None else None,
            veto_used=bool(row["veto_used"]),
            replacement_nominee_id=(
                int(row["replacement_nominee_id"]) if row["replacement_nominee_id"] is not None else None
            ),
            evicted_id=int(row["evicted_id"]) if row["evicted_id"] is not None else None,
            is_double_eviction=bool(row["is_double_eviction"]),
            status=row["status"],
            events=[],
        )
        for row in rows
    ]


def _count_active_houseguests(connection: sqlite3.Connection, season_id: int) -> int:
    """Return active houseguest count for season."""
    row = connection.execute(
        """
        SELECT COUNT(*) AS c
        FROM houseguests
        WHERE season_id = ? AND status = ?;
        """,
        (season_id, HouseguestStatus.ACTIVE.value),
    ).fetchone()
    return int(row["c"])


def _load_season_model(connection: sqlite3.Connection, season_id: int) -> Season:
    """Load season row + cast into a Season model."""
    row = get_season_row(connection, season_id)
    if row is None:
        raise ValueError(f"Season id {season_id} not found.")
    config = _safe_json_object(row["config_json"])
    if row["rng_seed"] is not None:
        config.setdefault("seed", int(row["rng_seed"]))
        config.setdefault("rng_seed", int(row["rng_seed"]))
    houseguests = _load_houseguests(connection, season_id)
    return Season(
        id=int(row["id"]),
        name=str(row["name"]),
        status=SeasonStatus(str(row["status"])),
        houseguest_count=int(row["houseguest_count"]),
        current_week=int(row["current_week"]),
        config=config,
        houseguests=houseguests,
    )


def _resolve_master_seed(config: Mapping[str, Any], fallback_rng: Random) -> int:
    """Resolve deterministic season RNG seed from config or generate one."""
    if "seed" in config and config["seed"] is not None:
        return int(config["seed"])
    if "rng_seed" in config and config["rng_seed"] is not None:
        return int(config["rng_seed"])
    return int(fallback_rng.randint(1, 2_147_483_647))


def _resolve_season_seed(season: Season) -> int:
    """Resolve the persisted deterministic seed for an existing season."""
    if season.config.get("seed") is not None:
        return int(season.config["seed"])
    if season.config.get("rng_seed") is not None:
        return int(season.config["rng_seed"])
    return int(season.id)


def _derive_week_rng(season: Season, week_number: int) -> Random:
    """Return deterministic RNG for a given season/week."""
    seed = _resolve_season_seed(season)
    return Random((seed * 1_000_003) + int(week_number))


def _derive_finale_rng(season: Season) -> Random:
    """Return deterministic RNG stream for finale resolution."""
    seed = _resolve_season_seed(season)
    return Random((seed * 1_000_003) + 999_983 + int(season.current_week))


def _finale_narrative_rng(season_id: int, event_id: int | None) -> Random:
    """Return deterministic narrative RNG for the finale, isolated from gameplay RNG."""
    event_component = event_id if event_id is not None else 0
    seed = (season_id * 1_000_003) + (event_component * 97) + 77
    return Random(seed)


def _strongest_relationship_amplifier(
    *,
    juror: Houseguest,
    finalist: Houseguest,
    relationships: RelationshipNetwork,
) -> float:
    """
    Return tie-break amplifier for the juror's strongest relationship factor.

    Spec target: x1.5 amplifier on strongest relationship factor.
    We map strongest signed relationship value in [-100, 100] to [0.5, 1.5].
    """
    relationship = relationships.get_relationship(juror.id, finalist.id)
    if relationship is None:
        return 1.0
    strongest_raw = relationship.personal_affinity
    if abs(float(relationship.trust)) > abs(float(strongest_raw)):
        strongest_raw = relationship.trust
    multiplier = 1.0 + ((float(strongest_raw) / 100.0) * 0.5)
    return max(0.5, min(1.5, multiplier))


def _resolve_jury_tie_with_last_juror(
    *,
    jurors: Sequence[Houseguest],
    finalists: Sequence[Houseguest],
    tied_finalist_ids: set[int],
    season_id: int,
    week_number: int,
    relationships: RelationshipNetwork,
    comp_wins: dict[int, int],
    connection: sqlite3.Connection,
    rng: Random,
) -> tuple[int, dict[str, Any] | None]:
    """Resolve jury tie using last-juror deciding vote with relationship amplification."""
    tie_finalists = [finalist for finalist in finalists if finalist.id in tied_finalist_ids]
    if len(tie_finalists) < 2 or not jurors:
        return tie_finalists[0].id if tie_finalists else finalists[0].id, None

    last_juror = max(
        jurors,
        key=lambda juror: (
            int(juror.eviction_week) if juror.eviction_week is not None else -1,
            juror.id,
        ),
    )

    base_distribution, _ = build_jury_vote_tickets(
        last_juror,
        tie_finalists,
        season_id=season_id,
        week_number=week_number,
        relationships=relationships,
        comp_wins=comp_wins,
        connection=connection,
    )
    adjusted_ticket_pool: dict[int, float] = {}
    amplifiers: dict[int, float] = {}
    for finalist_id, probability in base_distribution:
        finalist = next(finalist for finalist in tie_finalists if finalist.id == finalist_id)
        amplifier = _strongest_relationship_amplifier(
            juror=last_juror,
            finalist=finalist,
            relationships=relationships,
        )
        amplifiers[finalist_id] = amplifier
        # Probability is proportional to tickets, so this is safe to re-weight.
        adjusted_ticket_pool[finalist_id] = max(1.0, float(probability) * 1000.0 * amplifier)

    deciding_distribution = tickets_to_probability_distribution(adjusted_ticket_pool)
    deciding_vote_id, deciding_roll = weighted_random_select(deciding_distribution, rng=rng)
    debug_payload = {
        "juror_id": last_juror.id,
        "base_distribution": base_distribution,
        "amplifiers": amplifiers,
        "deciding_distribution": deciding_distribution,
        "roll_value": deciding_roll,
        "voted_for_id": deciding_vote_id,
    }
    return deciding_vote_id, debug_payload


def _extract_draft_global_ids(config: Mapping[str, Any]) -> list[int]:
    """Extract unique draft global ids from season config."""
    draft_entries = config.get("draft", [])
    if not isinstance(draft_entries, list):
        return []
    seen: set[int] = set()
    ordered_ids: list[int] = []
    for entry in draft_entries:
        if not isinstance(entry, Mapping):
            continue
        if entry.get("global_houseguest_id") is None:
            continue
        global_id = int(entry["global_houseguest_id"])
        if global_id in seen:
            continue
        seen.add(global_id)
        ordered_ids.append(global_id)
    return ordered_ids


def _resolve_rookie_count(config: Mapping[str, Any], cast_count: int, draft_count: int) -> int:
    """Resolve rookie generation count from config while respecting total cast count."""
    generate_config = config.get("generate")
    default_count = max(0, cast_count - draft_count)
    if not isinstance(generate_config, Mapping):
        return default_count
    if not bool(generate_config.get("generate", True)):
        return 0
    if generate_config.get("count") is None:
        return default_count
    return max(0, int(generate_config["count"]))


def _extract_custom_rookie_names(config: Mapping[str, Any], rookie_count: int) -> list[str]:
    """Extract optional rookie name overrides from config."""
    if rookie_count <= 0:
        return []
    raw_names = config.get("custom_rookie_names")
    if not isinstance(raw_names, list):
        return []
    cleaned_names: list[str] = []
    for raw_name in raw_names[:rookie_count]:
        cleaned_names.append(str(raw_name).strip() if raw_name is not None else "")
    return cleaned_names


def _load_season_appearances_for_global(
    connection: sqlite3.Connection,
    global_houseguest_id: int,
) -> list[sqlite3.Row]:
    """Load all prior season appearances for one global houseguest."""
    return connection.execute(
        """
        SELECT *
        FROM season_appearances
        WHERE global_houseguest_id = ?
        ORDER BY season_id ASC;
        """,
        (global_houseguest_id,),
    ).fetchall()


def _draft_veteran_houseguests(
    connection: sqlite3.Connection,
    *,
    season_id: int,
    draft_global_ids: Sequence[int],
    current_season_number: int,
) -> list[Houseguest]:
    """Create season instances for drafted veterans from global roster ids."""
    drafted: list[Houseguest] = []
    for global_houseguest_id in draft_global_ids:
        global_row = connection.execute(
            """
            SELECT *
            FROM global_houseguests
            WHERE id = ?;
            """,
            (global_houseguest_id,),
        ).fetchone()
        if global_row is None:
            raise ValueError(f"Drafted global_houseguest_id {global_houseguest_id} was not found.")
        if str(global_row["status"]) == "deceased":
            raise ValueError(f"Drafted global_houseguest_id {global_houseguest_id} is deceased and cannot be drafted.")
        if str(global_row["status"]) == "active_in_season":
            raise ValueError(
                f"Drafted global_houseguest_id {global_houseguest_id} is already active in another season."
            )

        age_at_entry = get_current_age(global_row, current_season_number)
        effective_attributes = get_effective_attributes(
            global_houseguest_id,
            connection=connection,
            current_season_number=current_season_number,
        )
        houseguest_id = insert_houseguest(
            connection=connection,
            season_id=season_id,
            global_houseguest_id=global_houseguest_id,
            name=str(global_row["name"]),
            age=age_at_entry,
            hometown=str(global_row["hometown"]),
            occupation=str(global_row["occupation"]),
            archetype=str(global_row["archetype"]),
            status=HouseguestStatus.ACTIVE.value,
            eviction_week=None,
            finish_position=None,
        )
        attributes: dict[AttributeName, Attribute] = {}
        for attribute_name in AttributeName:
            value = int(effective_attributes.get(attribute_name.value, 50))
            insert_attribute(
                connection=connection,
                houseguest_id=houseguest_id,
                stat_name=attribute_name.value,
                base_value=value,
                current_value=float(value),
            )
            attributes[attribute_name] = Attribute(
                houseguest_id=houseguest_id,
                stat_name=attribute_name,
                base_value=value,
                current_value=float(value),
            )
        drafted.append(
            Houseguest(
                id=houseguest_id,
                season_id=season_id,
                name=str(global_row["name"]),
                age=age_at_entry,
                hometown=str(global_row["hometown"]),
                occupation=str(global_row["occupation"]),
                archetype=str(global_row["archetype"]),
                status=HouseguestStatus.ACTIVE,
                eviction_week=None,
                finish_position=None,
                attributes=AttributeSet(attributes=attributes),
            )
        )
    return drafted


def _apply_preseason_veteran_effects(
    connection: sqlite3.Connection,
    *,
    season_id: int,
    cast: Sequence[Houseguest],
    drafted_veterans: Sequence[Houseguest],
    rng: Random,
) -> None:
    """Apply veteran reputation/confidence/relationship carryover for a new season cast."""
    if not drafted_veterans:
        return

    relationship_network = _load_relationship_network(connection, season_id)
    houseguest_to_global = {
        int(row["id"]): int(row["global_houseguest_id"])
        for row in connection.execute(
            """
            SELECT id, global_houseguest_id
            FROM houseguests
            WHERE season_id = ? AND global_houseguest_id IS NOT NULL;
            """,
            (season_id,),
        ).fetchall()
    }
    drafted_ids = {houseguest.id for houseguest in drafted_veterans}
    rookies = [houseguest for houseguest in cast if houseguest.id not in drafted_ids]
    cast_veterans_count = len(drafted_veterans)

    for veteran in drafted_veterans:
        global_houseguest_id = houseguest_to_global.get(veteran.id)
        if global_houseguest_id is None:
            continue
        reputation = load_reputation_for_global_houseguest(global_houseguest_id, connection=connection)
        apply_reputation_to_initial_relationships(
            veteran,
            cast,
            relationship_network,
            cast_veterans_count=cast_veterans_count,
            veteran_reputation=reputation,
            connection=connection,
            season_id=season_id,
            day_number=1,
        )
        apply_alliance_magnet_effect(
            veteran,
            rookies,
            relationships=relationship_network,
            connection=connection,
            season_id=season_id,
            day_number=1,
        )
        season_appearances = _load_season_appearances_for_global(connection, global_houseguest_id)
        apply_confidence_modifier(
            veteran,
            season_appearances=season_appearances,
            connection=connection,
        )

    process_all_between_season(
        season_id=season_id,
        new_cast=cast,
        connection=connection,
        rng=rng,
    )


def create_season(
    config: Mapping[str, Any],
    *,
    db_path: str | Path | None = None,
    rng: Random | None = None,
) -> Season:
    """
    Create and initialize a full season state (cast + relationships + similarities).
    """
    seed_source_rng = rng or Random()
    cast_count = int(config.get("houseguest_count", 14))
    season_name = str(config.get("name", "Big Brother Season"))
    season_config = dict(config)
    season_config.setdefault("jury_start", 9)
    season_config.setdefault("double_eviction_weeks", [])
    season_config.setdefault("animation_enabled", True)
    # Deprecated: LLM track removed; retained for schema compatibility, no effect.
    season_config.setdefault("llm_enabled", False)
    season_config.setdefault("finale_threshold", DEFAULT_FINALE_THRESHOLD)
    season_config.setdefault("twist_schedule", [])
    season_config.setdefault("forced_nominations", {})
    master_seed = _resolve_master_seed(season_config, seed_source_rng)
    random_generator = Random(master_seed)
    season_config["seed"] = master_seed
    season_config["rng_seed"] = master_seed

    draft_global_ids = _extract_draft_global_ids(season_config)
    rookie_count = _resolve_rookie_count(season_config, cast_count, len(draft_global_ids))
    custom_rookie_names = _extract_custom_rookie_names(season_config, rookie_count)
    if custom_rookie_names:
        season_config["custom_rookie_names"] = custom_rookie_names
    if draft_global_ids or "generate" in season_config:
        cast_count = len(draft_global_ids) + rookie_count
        season_config["houseguest_count"] = cast_count

    if cast_count < 4:
        raise ValueError(f"Cast size must be at least 4 (got {cast_count}).")

    if db_path is None:
        from backend.app.database import get_db_path

        resolved_db_path = get_db_path()
    else:
        resolved_db_path = Path(db_path).expanduser().resolve()
    init_database(str(resolved_db_path))

    with transaction(db_path=resolved_db_path) as connection:
        season_id = insert_season(
            connection=connection,
            name=season_name,
            status=SeasonStatus.ACTIVE.value,
            houseguest_count=cast_count,
            config_json=json.dumps(season_config),
            current_week=0,
            rng_seed=master_seed,
        )

    # Reset per-season template state so a new season starts with clean
    # freshness penalties and cooldowns and never bleeds from a prior season.
    reset_season_template_state(season_id)

    cast: list[Houseguest] = []
    if rookie_count > 0:
        cast.extend(
            generate_cast(
                season_id=season_id,
                count=rookie_count,
                rng=random_generator,
                db_path=resolved_db_path,
                preferred_names=custom_rookie_names,
            )
        )

    drafted_veterans: list[Houseguest] = []
    if draft_global_ids:
        with transaction(db_path=resolved_db_path) as connection:
            drafted_veterans = _draft_veteran_houseguests(
                connection,
                season_id=season_id,
                draft_global_ids=draft_global_ids,
                current_season_number=season_id,
            )
        cast.extend(drafted_veterans)

    if len(cast) != cast_count:
        raise ValueError(
            f"Season cast size mismatch: expected {cast_count}, built {len(cast)} "
            f"(drafted={len(draft_global_ids)}, generated={rookie_count})."
        )

    with transaction(db_path=resolved_db_path) as connection:
        initialize_relationships(
            houseguests=cast,
            rng=random_generator,
            connection=connection,
            season_id=season_id,
        )
        initialize_similarity_bonuses(cast, connection=connection)
        for houseguest in cast:
            register_houseguest(
                houseguest=houseguest,
                season_id=season_id,
                connection=connection,
            )
        if drafted_veterans:
            _apply_preseason_veteran_effects(
                connection,
                season_id=season_id,
                cast=cast,
                drafted_veterans=drafted_veterans,
                rng=random_generator,
            )
        cast = _load_houseguests(connection, season_id)

    return Season(
        id=season_id,
        name=season_name,
        status=SeasonStatus.ACTIVE,
        houseguest_count=cast_count,
        current_week=0,
        config=season_config,
        houseguests=cast,
    )


def run_next_week(
    season: Season,
    *,
    db_path: str | Path | None = None,
    rng: Random | None = None,
    event_callback: EventCallback | None = None,
) -> Week:
    """Advance one week and return the completed Week model."""
    week_number = season.current_week + 1
    random_generator = rng or _derive_week_rng(season, week_number)

    with transaction(db_path=db_path) as connection:
        season_state = _load_season_model(connection, season.id)
        if season_state.status == SeasonStatus.COMPLETE:
            raise ValueError(f"Season {season.id} is already complete.")
        active_count = len(
            [houseguest for houseguest in season_state.houseguests if houseguest.status == HouseguestStatus.ACTIVE]
        )
        finale_threshold = int(season_state.config.get("finale_threshold", DEFAULT_FINALE_THRESHOLD))
        if active_count <= finale_threshold:
            raise ValueError(
                f"Season {season.id} has reached finale threshold ({finale_threshold}) and cannot advance weekly."
            )
        relationships = _load_relationship_network(connection, season.id)
        similarity_map = _load_similarity_map(connection, season.id)
        completed_week = run_week(
            season=season_state,
            week_number=week_number,
            relationships=relationships,
            connection=connection,
            rng=random_generator,
            similarity_bonuses=similarity_map,
            event_callback=event_callback,
        )
        season.current_week = week_number
        season.houseguests = season_state.houseguests
        connection.execute(
            """
            UPDATE seasons
            SET current_week = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (week_number, season.id),
        )
    create_snapshot(season.id, week_number, db_path=db_path)
    return completed_week


def run_finale(
    season: Season,
    *,
    db_path: str | Path | None = None,
    rng: Random | None = None,
    event_callback: EventCallback | None = None,
) -> dict[str, Any]:
    """Resolve jury vote and declare winner."""
    random_generator = rng or _derive_finale_rng(season)
    with transaction(db_path=db_path) as connection:
        season_state = _load_season_model(connection, season.id)
        if season_state.status == SeasonStatus.COMPLETE:
            raise ValueError(f"Season {season.id} is already complete.")
        relationships = _load_relationship_network(connection, season.id)
        finalists = [houseguest for houseguest in season_state.houseguests if houseguest.status == HouseguestStatus.ACTIVE]
        finale_threshold = int(season_state.config.get("finale_threshold", DEFAULT_FINALE_THRESHOLD))
        finalists = finalists[:finale_threshold]
        if len(finalists) < 2:
            raise ValueError("Finale requires at least two finalists.")
        if int(season_state.current_week) <= 0:
            raise ValueError(
                "Finale requires at least one completed week before a winner can be crowned."
            )

        jurors = [
            houseguest
            for houseguest in season_state.houseguests
            if houseguest.status == HouseguestStatus.JURY
        ]
        if not jurors:
            # Fallback protects custom configs that never toggle jury status.
            jurors = [
                houseguest
                for houseguest in season_state.houseguests
                if houseguest.id not in {finalist.id for finalist in finalists}
                and houseguest.eviction_week is not None
            ]
        comp_win_rows = connection.execute(
            """
            SELECT winner_id, COUNT(*) AS wins
            FROM competitions c
            INNER JOIN weeks w ON w.id = c.week_id
            WHERE w.season_id = ?
            GROUP BY winner_id;
            """,
            (season.id,),
        ).fetchall()
        comp_wins = {int(row["winner_id"]): int(row["wins"]) for row in comp_win_rows if row["winner_id"] is not None}

        jury_tally: dict[int, int] = defaultdict(int)
        jury_vote_rows: list[dict[str, Any]] = []
        for juror in jurors:
            distribution, factor_debug = build_jury_vote_tickets(
                juror,
                finalists,
                season_id=season.id,
                week_number=max(1, int(season_state.current_week)),
                relationships=relationships,
                comp_wins=comp_wins,
                connection=connection,
            )
            voted_for_id, roll_value = weighted_random_select(distribution, rng=random_generator)
            jury_tally[voted_for_id] += 1
            connection.execute(
                """
                INSERT INTO jury_votes (season_id, juror_id, voted_for_id, probability_distribution_json, roll_value)
                VALUES (?, ?, ?, ?, ?);
                """,
                (
                    season.id,
                    juror.id,
                    voted_for_id,
                    json.dumps([{"houseguest_id": hg_id, "probability": prob} for hg_id, prob in distribution]),
                    roll_value,
                ),
            )
            jury_vote_rows.append(
                {
                    "juror_id": juror.id,
                    "voted_for_id": voted_for_id,
                    "distribution": distribution,
                    "factors": factor_debug,
                    "roll_value": roll_value,
                }
            )

        jury_tie_break: dict[str, Any] | None = None
        if not jury_tally:
            # No jury votes recorded; fall back to comp record.
            finalists_sorted = sorted(finalists, key=lambda finalist: comp_wins.get(finalist.id, 0), reverse=True)
            winner_id = finalists_sorted[0].id
        else:
            vote_counts = {finalist.id: jury_tally.get(finalist.id, 0) for finalist in finalists}
            top_count = max(vote_counts.values())
            tied_finalist_ids = {finalist_id for finalist_id, count in vote_counts.items() if count == top_count}
            if len(tied_finalist_ids) == 1:
                winner_id = next(iter(tied_finalist_ids))
            else:
                deciding_vote_id, tie_debug = _resolve_jury_tie_with_last_juror(
                    jurors=jurors,
                    finalists=finalists,
                    tied_finalist_ids=tied_finalist_ids,
                    season_id=season.id,
                    week_number=max(1, int(season_state.current_week)),
                    relationships=relationships,
                    comp_wins=comp_wins,
                    connection=connection,
                    rng=random_generator,
                )
                jury_tally[deciding_vote_id] += 1
                winner_id = deciding_vote_id
                jury_tie_break = tie_debug

        runner_up_ids = [finalist.id for finalist in finalists if finalist.id != winner_id]
        runner_up_id = runner_up_ids[0] if runner_up_ids else None
        connection.execute(
            "UPDATE houseguests SET finish_position = 1 WHERE id = ?;",
            (winner_id,),
        )
        if runner_up_id is not None:
            connection.execute(
                "UPDATE houseguests SET finish_position = 2 WHERE id = ?;",
                (runner_up_id,),
            )

        # Ensure all evictees have finish positions assigned.
        placement_cursor = 3
        evictee_rows = connection.execute(
            """
            SELECT id
            FROM houseguests
            WHERE season_id = ?
              AND id NOT IN ({placeholders})
            ORDER BY eviction_week DESC, id ASC;
            """.format(placeholders=", ".join("?" for _ in finalists)),
            (season.id, *[finalist.id for finalist in finalists]),
        ).fetchall()
        for row in evictee_rows:
            connection.execute(
                """
                UPDATE houseguests
                SET finish_position = COALESCE(finish_position, ?)
                WHERE id = ?;
                """,
                (placement_cursor, int(row["id"])),
            )
            placement_cursor += 1

        # Phase-2B: emit a FINALE event and generate a narrative line for it.
        winner_votes_count = int(jury_tally.get(winner_id, 0))
        runner_up_votes_count = int(jury_tally.get(runner_up_id, 0)) if runner_up_id is not None else 0
        jury_size_count = len(jurors)
        is_unanimous_result = runner_up_votes_count == 0 and jury_size_count > 0

        finale_involved = [winner_id] + ([runner_up_id] if runner_up_id is not None else [])
        # Attach the finale to the final week so it appears in week recaps.
        final_week_row = connection.execute(
            "SELECT id FROM weeks WHERE season_id = ? ORDER BY week_number DESC LIMIT 1;",
            (season.id,),
        ).fetchone()
        final_week_id = int(final_week_row["id"]) if final_week_row is not None else None
        finale_event_id = insert_event(
            connection=connection,
            season_id=season.id,
            week_id=final_week_id,
            day_number=max(1, int(season_state.current_week) * 3),
            event_type=EventType.FINALE.value,
            description=f"Season finale: {winner_id} wins",
            involved_houseguests_json=json.dumps(finale_involved),
            data_json=json.dumps(
                {
                    "winner_id": winner_id,
                    "runner_up_id": runner_up_id,
                    "winner_votes": winner_votes_count,
                    "runner_up_votes": runner_up_votes_count,
                    "jury_size": jury_size_count,
                    "is_unanimous": is_unanimous_result,
                }
            ),
        )
        # Build a houseguest lookup for narrative resolution — include ALL
        # houseguests (active, evicted, jury) so finale and betrayal narration
        # can resolve every name referenced in templates.
        # season_state is freshly loaded via _load_season_model which queries ALL
        # houseguest rows without a status filter, so this dict is always complete.
        _hg_lookup = {houseguest.id: houseguest for houseguest in season_state.houseguests}
        finale_event_obj = Event(
            id=finale_event_id,
            season_id=season.id,
            week_id=final_week_id,
            day_number=max(1, int(season_state.current_week) * 3),
            event_type=EventType.FINALE,
            description=f"Season finale: {winner_id} wins",
            involved_houseguests=finale_involved,
            data={
                "winner_id": winner_id,
                "runner_up_id": runner_up_id,
                "winner_votes": winner_votes_count,
                "runner_up_votes": runner_up_votes_count,
                "jury_size": jury_size_count,
                "is_unanimous": is_unanimous_result,
            },
        )
        # With zero jurors there is no jury vote, so the jury-vote finale
        # narrative ("wins X to Y ... closer than the house expected") would be
        # nonsensical. Skip narrative emission entirely in that degenerate case.
        if jury_size_count > 0:
            try:
                generate_event_narrative(
                    finale_event_obj,
                    houseguest_lookup=_hg_lookup,
                    connection=connection,
                    rng=_finale_narrative_rng(season.id, finale_event_id),
                    persist=True,
                )
            except ValueError:
                # Narrative templates may not be available in all test configurations; swallow gracefully.
                pass

        season.status = SeasonStatus.COMPLETE
        connection.execute(
            """
            UPDATE seasons
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (SeasonStatus.COMPLETE.value, season.id),
        )
        update_post_season(season.id, connection=connection)
        update_reputation_scores_for_season(season.id, connection=connection)
        age_all_houseguests(
            connection=connection,
            current_season_number=season.id + 1,
        )
        run_mortality_check_for_universe(
            current_season_number=season.id + 1,
            connection=connection,
            rng=random_generator,
        )
        resolve_all_active_showmances_after_season(
            season_id=season.id,
            connection=connection,
            rng=random_generator,
        )

    result = {
        "winner_id": winner_id,
        "runner_up_id": runner_up_id,
        "jury_tally": dict(jury_tally),
        "jury_votes": jury_vote_rows,
        "jury_tie_break": jury_tie_break,
    }
    if event_callback is not None:
        event_callback(
            "season_complete",
            {"season_id": season.id, **result},
        )
    return result


def run_full_season(
    season: Season,
    *,
    db_path: str | Path | None = None,
    rng: Random | None = None,
    event_callback: EventCallback | None = None,
) -> dict[str, Any]:
    """Run weeks until finale threshold is reached, then resolve finale."""
    finale_threshold = int(season.config.get("finale_threshold", DEFAULT_FINALE_THRESHOLD))
    random_generator = rng

    # Safety ceiling: a healthy season removes at least one houseguest per week,
    # so the loop must terminate well within this bound. If the active count
    # ever stops decreasing we break with a clear error instead of spinning
    # forever.
    max_iterations = int(season.houseguest_count) * 2 + 5
    iteration_count = 0

    while True:
        connection = get_connection(db_path=db_path)
        try:
            active_count = _count_active_houseguests(connection, season.id)
        finally:
            connection.close()
        if active_count <= finale_threshold:
            break
        iteration_count += 1
        if iteration_count > max_iterations:
            raise RuntimeError(
                "run_full_season exceeded its maximum iteration ceiling "
                f"({max_iterations}); active houseguest count is not decreasing "
                f"(stuck at {active_count})."
            )
        run_next_week(
            season,
            db_path=db_path,
            rng=random_generator,
            event_callback=event_callback,
        )

    finale_result = run_finale(
        season,
        db_path=db_path,
        rng=random_generator,
        event_callback=event_callback,
    )
    return finale_result


def get_season_state(
    season_id: int,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return full persisted state snapshot for one season."""
    connection = get_connection(db_path=db_path)
    try:
        season = _load_season_model(connection, season_id)
        relationships = _load_relationship_network(connection, season_id)
        alliances = _load_alliances(connection, season_id)
        weeks = _load_weeks(connection, season_id)
        event_rows = connection.execute(
            """
            SELECT *
            FROM events
            WHERE season_id = ?
            ORDER BY week_id ASC, day_number ASC, id ASC;
            """,
            (season_id,),
        ).fetchall()
        return {
            "season": season.model_dump(mode="json"),
            "houseguests": [houseguest.model_dump(mode="json") for houseguest in season.houseguests],
            "relationships": [relationship.model_dump(mode="json") for relationship in relationships.relationships],
            "alliances": [alliance.model_dump(mode="json") for alliance in alliances],
            "weeks": [week.model_dump(mode="json") for week in weeks],
            "events": [dict(row) for row in event_rows],
        }
    finally:
        connection.close()


def create_snapshot(
    season_id: int,
    week_number: int,
    *,
    db_path: str | Path | None = None,
) -> int:
    """Serialize season state to snapshots table for rewind support."""
    state = get_season_state(season_id, db_path=db_path)
    serialized = json.dumps(state).encode("utf-8")
    with transaction(db_path=db_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO snapshots (season_id, week_number, snapshot_blob)
            VALUES (?, ?, ?)
            ON CONFLICT(season_id, week_number)
            DO UPDATE SET snapshot_blob = excluded.snapshot_blob, created_at = CURRENT_TIMESTAMP;
            """,
            (season_id, week_number, serialized),
        )
        return int(cursor.lastrowid) if cursor.lastrowid else 0


def restore_snapshot(
    season_id: int,
    week_number: int,
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Restore a previously saved snapshot and remove all future season data."""
    with transaction(db_path=db_path) as connection:
        snapshot_row = connection.execute(
            """
            SELECT snapshot_blob
            FROM snapshots
            WHERE season_id = ? AND week_number = ?;
            """,
            (season_id, week_number),
        ).fetchone()
        if snapshot_row is None:
            raise ValueError(f"Snapshot for season {season_id} week {week_number} not found.")

        snapshot_blob = snapshot_row["snapshot_blob"]
        if isinstance(snapshot_blob, bytes):
            snapshot_payload = json.loads(snapshot_blob.decode("utf-8"))
        elif isinstance(snapshot_blob, str):
            snapshot_payload = json.loads(snapshot_blob)
        else:
            raise ValueError("Snapshot payload format is invalid.")

        future_week_ids = [
            int(row["id"])
            for row in connection.execute(
                """
                SELECT id
                FROM weeks
                WHERE season_id = ? AND week_number > ?;
                """,
                (season_id, week_number),
            ).fetchall()
        ]
        if future_week_ids:
            placeholders = ", ".join("?" for _ in future_week_ids)
            future_event_ids = [
                int(row["id"])
                for row in connection.execute(
                    f"SELECT id FROM events WHERE week_id IN ({placeholders});",
                    future_week_ids,
                ).fetchall()
            ]
            if future_event_ids:
                event_placeholders = ", ".join("?" for _ in future_event_ids)
                connection.execute(
                    f"DELETE FROM modifiers WHERE source_event_id IN ({event_placeholders});",
                    future_event_ids,
                )
                connection.execute(
                    f"DELETE FROM narrative_log WHERE event_id IN ({event_placeholders});",
                    future_event_ids,
                )
            connection.execute(
                f"DELETE FROM narrative_log WHERE week_id IN ({placeholders});",
                future_week_ids,
            )
            connection.execute(
                f"DELETE FROM events WHERE week_id IN ({placeholders});",
                future_week_ids,
            )
            connection.execute(
                f"DELETE FROM votes WHERE week_id IN ({placeholders});",
                future_week_ids,
            )
            connection.execute(
                f"DELETE FROM competitions WHERE week_id IN ({placeholders});",
                future_week_ids,
            )
            connection.execute(
                f"DELETE FROM weeks WHERE id IN ({placeholders});",
                future_week_ids,
            )
            connection.execute(
                "DELETE FROM snapshots WHERE season_id = ? AND week_number > ?;",
                (season_id, week_number),
            )

        # Finale data must be cleared when rewinding into an active season.
        connection.execute("DELETE FROM jury_votes WHERE season_id = ?;", (season_id,))
        connection.execute("DELETE FROM jury_respect WHERE season_id = ?;", (season_id,))
        connection.execute("DELETE FROM jury_bitterness WHERE season_id = ?;", (season_id,))

        season_payload = snapshot_payload.get("season", {})
        connection.execute(
            """
            UPDATE seasons
            SET status = ?,
                current_week = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (
                str(season_payload.get("status", SeasonStatus.ACTIVE.value)),
                int(season_payload.get("current_week", week_number)),
                season_id,
            ),
        )

        for houseguest_payload in snapshot_payload.get("houseguests", []):
            connection.execute(
                """
                UPDATE houseguests
                SET age = ?,
                    status = ?,
                    eviction_week = ?,
                    finish_position = ?,
                    threat_heat = ?,
                    winning_streak = ?,
                    streak_last_win_week = ?
                WHERE id = ? AND season_id = ?;
                """,
                (
                    int(houseguest_payload.get("age", 1)),
                    str(houseguest_payload.get("status", HouseguestStatus.ACTIVE.value)),
                    houseguest_payload.get("eviction_week"),
                    houseguest_payload.get("finish_position"),
                    float(houseguest_payload.get("threat_heat", 0.0)),
                    int(houseguest_payload.get("winning_streak", 0)),
                    houseguest_payload.get("streak_last_win_week"),
                    int(houseguest_payload["id"]),
                    season_id,
                ),
            )
            attributes_payload = houseguest_payload.get("attributes", {})
            if isinstance(attributes_payload, Mapping) and "attributes" in attributes_payload:
                attributes_payload = attributes_payload.get("attributes", {})
            if isinstance(attributes_payload, Mapping):
                for stat_name, attribute_payload in attributes_payload.items():
                    if not isinstance(attribute_payload, Mapping):
                        continue
                    connection.execute(
                        """
                        UPDATE attributes
                        SET base_value = ?,
                            current_value = ?
                        WHERE houseguest_id = ? AND stat_name = ?;
                        """,
                        (
                            int(attribute_payload.get("base_value", 50)),
                            float(attribute_payload.get("current_value", 50.0)),
                            int(houseguest_payload["id"]),
                            str(stat_name),
                        ),
                    )

        for relationship_payload in snapshot_payload.get("relationships", []):
            connection.execute(
                """
                UPDATE relationships
                SET personal_affinity = ?,
                    strategic_assessment = ?,
                    trust = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE season_id = ? AND houseguest_a_id = ? AND houseguest_b_id = ?;
                """,
                (
                    float(relationship_payload.get("personal_affinity", 0.0)),
                    float(relationship_payload.get("strategic_assessment", 0.0)),
                    float(relationship_payload.get("trust", 0.0)),
                    season_id,
                    int(relationship_payload["houseguest_a_id"]),
                    int(relationship_payload["houseguest_b_id"]),
                ),
            )

        connection.execute("DELETE FROM alliance_members WHERE alliance_id IN (SELECT id FROM alliances WHERE season_id = ?);", (season_id,))
        connection.execute("DELETE FROM alliances WHERE season_id = ?;", (season_id,))
        for alliance_payload in snapshot_payload.get("alliances", []):
            cursor = connection.execute(
                """
                INSERT INTO alliances (
                    id,
                    season_id,
                    name,
                    formation_week,
                    strength,
                    secrecy,
                    integrity,
                    fracture_risk,
                    stability,
                    last_fracture_week,
                    last_fracture_outcome,
                    status,
                    dissolved_week
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    int(alliance_payload["id"]),
                    season_id,
                    str(alliance_payload.get("name", "Alliance")),
                    int(alliance_payload.get("formation_week", 1)),
                    float(alliance_payload.get("strength", 50.0)),
                    float(alliance_payload.get("secrecy", 50.0)),
                    float(alliance_payload.get("integrity", 75.0)),
                    float(alliance_payload.get("fracture_risk", 0.0)),
                    float(alliance_payload.get("stability", 50.0)),
                    alliance_payload.get("last_fracture_week"),
                    alliance_payload.get("last_fracture_outcome"),
                    str(alliance_payload.get("status", AllianceStatus.ACTIVE.value)),
                    alliance_payload.get("dissolved_week"),
                ),
            )
            alliance_id = int(alliance_payload.get("id", cursor.lastrowid))
            member_ids = alliance_payload.get("member_ids", [])
            if isinstance(member_ids, list):
                for member_id in member_ids:
                    connection.execute(
                        """
                        INSERT INTO alliance_members (
                            alliance_id,
                            houseguest_id,
                            joined_week,
                            left_week,
                            role
                        )
                        VALUES (?, ?, ?, NULL, 'member');
                        """,
                        (
                            alliance_id,
                            int(member_id),
                            int(alliance_payload.get("formation_week", 1)),
                        ),
                    )

    return get_season_state(season_id, db_path=db_path)


__all__ = [
    "create_season",
    "create_snapshot",
    "get_season_state",
    "restore_snapshot",
    "run_finale",
    "run_full_season",
    "run_next_week",
]
