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
from backend.app.engine.probability import calculate_probability_distribution, weighted_random_select
from backend.app.engine.relationships import initialize_relationships
from backend.app.engine.roster import register_houseguest, update_post_season
from backend.app.engine.similarity import initialize_similarity_bonuses
from backend.app.engine.weekly_loop import run_week
from backend.app.generation.generator import generate_cast
from backend.app.models.alliance import Alliance, AllianceStatus
from backend.app.models.attributes import Attribute, AttributeName, AttributeSet
from backend.app.models.houseguest import Houseguest, HouseguestStatus
from backend.app.models.relationship import Relationship, RelationshipNetwork
from backend.app.models.season import Season, SeasonStatus
from backend.app.models.week import Week
from backend.db.migrations import init_database
from backend.db.queries import get_season as get_season_row, insert_season

DEFAULT_FINALE_THRESHOLD: int = 2
EventCallback = Callable[[str, dict[str, Any]], None]


def _load_houseguests(connection: sqlite3.Connection, season_id: int) -> list[Houseguest]:
    """Load all houseguests + attributes for one season."""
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
    config = json.loads(row["config_json"]) if row["config_json"] else {}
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


def create_season(
    config: Mapping[str, Any],
    *,
    db_path: str | Path | None = None,
    rng: Random | None = None,
) -> Season:
    """
    Create and initialize a full season state (cast + relationships + similarities).
    """
    random_generator = rng or Random()
    cast_count = int(config.get("houseguest_count", 14))
    season_name = str(config.get("name", "Big Brother Season"))
    season_config = dict(config)
    season_config.setdefault("jury_start", 9)
    season_config.setdefault("double_eviction_weeks", [])
    season_config.setdefault("animation_enabled", True)
    season_config.setdefault("llm_enabled", False)
    season_config.setdefault("finale_threshold", DEFAULT_FINALE_THRESHOLD)
    season_config.setdefault("twist_schedule", [])
    season_config.setdefault("forced_nominations", {})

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
        )

    cast = generate_cast(
        season_id=season_id,
        count=cast_count,
        rng=random_generator,
        db_path=resolved_db_path,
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
    random_generator = rng or Random()
    week_number = season.current_week + 1

    with transaction(db_path=db_path) as connection:
        season_state = _load_season_model(connection, season.id)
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
    return completed_week


def _jury_vote_scores(
    juror: Houseguest,
    finalists: Sequence[Houseguest],
    *,
    relationships: RelationshipNetwork,
    comp_wins: Mapping[int, int],
) -> list[tuple[int, float]]:
    """Build jury vote scores for one juror over finalists."""
    scores: list[tuple[int, float]] = []
    for finalist in finalists:
        relationship = relationships.get_relationship(juror.id, finalist.id)
        affinity = ((relationship.personal_affinity if relationship is not None else 0.0) + 100.0) / 2.0
        trust = ((relationship.trust if relationship is not None else 0.0) + 100.0) / 2.0
        strategic = ((relationship.strategic_assessment if relationship is not None else 0.0) + 100.0) / 2.0
        comp_score = float(comp_wins.get(finalist.id, 0))
        score = (strategic * 0.45) + (affinity * 0.25) + (trust * 0.20) + (comp_score * 2.0)
        scores.append((finalist.id, max(0.1, score)))
    return scores


def run_finale(
    season: Season,
    *,
    db_path: str | Path | None = None,
    rng: Random | None = None,
    event_callback: EventCallback | None = None,
) -> dict[str, Any]:
    """Resolve jury vote and declare winner."""
    random_generator = rng or Random()
    with transaction(db_path=db_path) as connection:
        season_state = _load_season_model(connection, season.id)
        relationships = _load_relationship_network(connection, season.id)
        finalists = [houseguest for houseguest in season_state.houseguests if houseguest.status == HouseguestStatus.ACTIVE]
        finale_threshold = int(season_state.config.get("finale_threshold", DEFAULT_FINALE_THRESHOLD))
        finalists = finalists[:finale_threshold]
        if len(finalists) < 2:
            raise ValueError("Finale requires at least two finalists.")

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
            scores = _jury_vote_scores(juror, finalists, relationships=relationships, comp_wins=comp_wins)
            distribution, _ = calculate_probability_distribution(scores, minimum_floor=0.01)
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
                    "roll_value": roll_value,
                }
            )

        winner_id = max(jury_tally, key=jury_tally.get)
        if len({jury_tally.get(finalist.id, 0) for finalist in finalists}) == 1:
            # Tie fallback: finalist with better comp record.
            finalists_sorted = sorted(finalists, key=lambda finalist: comp_wins.get(finalist.id, 0), reverse=True)
            winner_id = finalists_sorted[0].id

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
        age_all_houseguests(
            connection=connection,
            current_season_number=season.id + 1,
        )

    result = {
        "winner_id": winner_id,
        "runner_up_id": runner_up_id,
        "jury_tally": dict(jury_tally),
        "jury_votes": jury_vote_rows,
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
    random_generator = rng or Random()
    finale_threshold = int(season.config.get("finale_threshold", DEFAULT_FINALE_THRESHOLD))

    while True:
        connection = get_connection(db_path=db_path)
        try:
            active_count = _count_active_houseguests(connection, season.id)
        finally:
            connection.close()
        if active_count <= finale_threshold:
            break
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


__all__ = [
    "create_season",
    "create_snapshot",
    "get_season_state",
    "run_finale",
    "run_full_season",
    "run_next_week",
]
