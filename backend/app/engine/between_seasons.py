"""Between-season relationship decay and showmance-resolution logic."""

from __future__ import annotations

import json
from pathlib import Path
from random import Random
import sqlite3
from typing import Any, Mapping, Sequence

from backend.app.database import transaction
from backend.app.models.houseguest import Houseguest

_REL_MIN = -100.0
_REL_MAX = 100.0


def _clamp_relationship(value: float) -> float:
    """Clamp relationship scales to legal simulation bounds."""
    return max(_REL_MIN, min(_REL_MAX, value))


def _normalized_decay_rate(base_rate: float, years_apart: int) -> float:
    """Return remaining-value multiplier after decay over N years."""
    safe_rate = max(0.0, min(0.95, base_rate))
    safe_years = max(0, int(years_apart))
    return (1.0 - safe_rate) ** safe_years


def decay_relationships(returning_pair: Mapping[str, Any], years_apart: int) -> dict[str, float]:
    """Decay all three relationship scales toward zero with attribute-based modifiers."""
    personal = float(returning_pair.get("personal_affinity", 0.0))
    strategic = float(returning_pair.get("strategic_assessment", 0.0))
    trust = float(returning_pair.get("trust", 0.0))
    empathy_a = float(returning_pair.get("empathy_a", 50.0))
    empathy_b = float(returning_pair.get("empathy_b", 50.0))
    loyalty_a = float(returning_pair.get("loyalty_a", 50.0))
    loyalty_b = float(returning_pair.get("loyalty_b", 50.0))

    base_decay = 0.20

    personal_decay = base_decay
    if max(empathy_a, empathy_b) >= 80:
        personal_decay *= 0.5
    if abs(personal) > 80:
        personal_decay *= 0.5

    trust_decay = base_decay
    if max(loyalty_a, loyalty_b) >= 80:
        trust_decay *= 0.5
    if abs(trust) > 80:
        trust_decay *= 0.5

    strategic_decay = base_decay * 1.5
    if abs(strategic) > 80:
        strategic_decay *= 0.5

    personal_after = personal * _normalized_decay_rate(personal_decay, years_apart)
    strategic_after = strategic * _normalized_decay_rate(strategic_decay, years_apart)
    trust_after = trust * _normalized_decay_rate(trust_decay, years_apart)

    return {
        "personal_affinity": _clamp_relationship(personal_after),
        "strategic_assessment": _clamp_relationship(strategic_after),
        "trust": _clamp_relationship(trust_after),
    }


def apply_marriage_effects(married_pair: Mapping[str, Any], *, rng: Random | None = None) -> dict[str, float]:
    """Apply marriage relationship reinforcement + duo threat bump."""
    random_generator = rng or Random()
    personal_bonus = random_generator.uniform(10.0, 20.0)
    trust_bonus = random_generator.uniform(10.0, 20.0)
    threat_bonus = random_generator.uniform(10.0, 15.0)
    return {
        "personal_affinity": _clamp_relationship(float(married_pair.get("personal_affinity", 0.0)) + personal_bonus),
        "trust": _clamp_relationship(float(married_pair.get("trust", 0.0)) + trust_bonus),
        "threat_bonus": threat_bonus,
        "argument_probability_bonus": 0.0,
    }


def apply_bad_breakup_effects(pair: Mapping[str, Any], *, rng: Random | None = None) -> dict[str, float]:
    """Apply severe post-breakup hostility modifiers."""
    random_generator = rng or Random()
    personal_drop = random_generator.uniform(20.0, 40.0)
    trust_drop = random_generator.uniform(30.0, 50.0)
    return {
        "personal_affinity": _clamp_relationship(float(pair.get("personal_affinity", 0.0)) - personal_drop),
        "trust": _clamp_relationship(float(pair.get("trust", 0.0)) - trust_drop),
        "threat_bonus": 0.0,
        "argument_probability_bonus": 0.35,
    }


def _normalize_probabilities(raw: Mapping[str, float]) -> dict[str, float]:
    """Normalize a probability map to sum exactly to 1."""
    total = sum(max(0.0, value) for value in raw.values())
    if total <= 0:
        return {"married": 0.20, "still_dating": 0.35, "broken_up_amicable": 0.25, "broken_up_badly": 0.20}
    return {key: max(0.0, value) / total for key, value in raw.items()}


def resolve_showmance(
    pair: Mapping[str, Any],
    *,
    rng: Random | None = None,
    connection: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Resolve off-season showmance outcome and update persistent records when possible."""
    random_generator = rng or Random()
    personal_affinity = float(pair.get("personal_affinity", 0.0))
    trust = float(pair.get("trust", 0.0))
    empathy_a = float(pair.get("empathy_a", 50.0))
    empathy_b = float(pair.get("empathy_b", 50.0))
    loyalty_a = float(pair.get("loyalty_a", 50.0))
    loyalty_b = float(pair.get("loyalty_b", 50.0))
    global_a_id = int(pair.get("global_a_id", 0))
    global_b_id = int(pair.get("global_b_id", 0))

    if personal_affinity <= 75.0 or trust <= 60.0:
        return {
            "outcome": "not_showmance",
            "personal_affinity": personal_affinity,
            "trust": trust,
            "threat_bonus": 0.0,
            "argument_probability_bonus": 0.0,
        }

    probabilities = {
        "married": 0.20,
        "still_dating": 0.35,
        "broken_up_amicable": 0.25,
        "broken_up_badly": 0.20,
    }
    if min(empathy_a, empathy_b) > 70 and min(loyalty_a, loyalty_b) > 70:
        probabilities["married"] += 0.10
        probabilities["still_dating"] -= 0.05
        probabilities["broken_up_badly"] -= 0.05
    if min(loyalty_a, loyalty_b) < 40:
        probabilities["broken_up_badly"] += 0.10
        probabilities["still_dating"] -= 0.10
    probabilities = _normalize_probabilities(probabilities)

    roll = random_generator.random()
    cumulative = 0.0
    outcome = "still_dating"
    for key in ("married", "still_dating", "broken_up_amicable", "broken_up_badly"):
        cumulative += probabilities[key]
        if roll <= cumulative:
            outcome = key
            break

    outcome_payload: dict[str, Any] = {
        "outcome": outcome,
        "personal_affinity": personal_affinity,
        "trust": trust,
        "threat_bonus": 0.0,
        "argument_probability_bonus": 0.0,
        "probabilities": probabilities,
        "roll": roll,
    }

    if outcome == "married":
        marriage_effects = apply_marriage_effects(outcome_payload, rng=random_generator)
        outcome_payload.update(marriage_effects)
    elif outcome == "still_dating":
        outcome_payload["personal_affinity"] = _clamp_relationship(personal_affinity + random_generator.uniform(5.0, 10.0))
        outcome_payload["trust"] = _clamp_relationship(trust + random_generator.uniform(5.0, 10.0))
    elif outcome == "broken_up_badly":
        breakup_effects = apply_bad_breakup_effects(outcome_payload, rng=random_generator)
        outcome_payload.update(breakup_effects)

    if connection is not None and global_a_id > 0 and global_b_id > 0:
        if outcome in {"married", "still_dating"}:
            status_value = "married" if outcome == "married" else "dating"
            connection.execute(
                """
                UPDATE global_houseguests
                SET showmance_partner_id = ?, showmance_status = ?
                WHERE id = ?;
                """,
                (global_b_id, status_value, global_a_id),
            )
            connection.execute(
                """
                UPDATE global_houseguests
                SET showmance_partner_id = ?, showmance_status = ?
                WHERE id = ?;
                """,
                (global_a_id, status_value, global_b_id),
            )
        elif outcome == "broken_up_amicable":
            connection.execute(
                """
                UPDATE global_houseguests
                SET showmance_partner_id = NULL, showmance_status = 'broken_up_amicable'
                WHERE id IN (?, ?);
                """,
                (global_a_id, global_b_id),
            )
        elif outcome == "broken_up_badly":
            connection.execute(
                """
                UPDATE global_houseguests
                SET showmance_partner_id = NULL, showmance_status = 'broken_up_badly'
                WHERE id IN (?, ?);
                """,
                (global_a_id, global_b_id),
            )

    return outcome_payload


def _read_final_relationship_snapshot(appearance_row: sqlite3.Row, target_global_id: int) -> dict[str, float] | None:
    """Extract one target-directed final relationship snapshot from an appearance row."""
    try:
        payload = json.loads(str(appearance_row["final_relationships_json"]))
    except json.JSONDecodeError:
        return None
    relationships = payload.get("relationships", []) if isinstance(payload, Mapping) else []
    if not isinstance(relationships, list):
        return None
    for item in relationships:
        if not isinstance(item, Mapping):
            continue
        if item.get("target_global_houseguest_id") != target_global_id:
            continue
        return {
            "personal_affinity": float(item.get("personal_affinity", 0.0)),
            "strategic_assessment": float(item.get("strategic_assessment", 0.0)),
            "trust": float(item.get("trust", 0.0)),
        }
    return None


def _load_loyalty_empathy(connection: sqlite3.Connection, houseguest_id: int) -> tuple[float, float]:
    """Load loyalty/empathy values for one season houseguest."""
    rows = connection.execute(
        """
        SELECT stat_name, current_value
        FROM attributes
        WHERE houseguest_id = ? AND stat_name IN ('loyalty', 'empathy');
        """,
        (houseguest_id,),
    ).fetchall()
    by_name = {str(row["stat_name"]): float(row["current_value"]) for row in rows}
    return float(by_name.get("empathy", 50.0)), float(by_name.get("loyalty", 50.0))


def _latest_shared_relationship(
    connection: sqlite3.Connection,
    global_a_id: int,
    global_b_id: int,
) -> tuple[int, dict[str, float]] | None:
    """Return latest shared-season relationship snapshot between two globals."""
    appearance_rows = connection.execute(
        """
        SELECT season_id, final_relationships_json
        FROM season_appearances
        WHERE global_houseguest_id = ?
        ORDER BY season_id DESC;
        """,
        (global_a_id,),
    ).fetchall()
    for appearance_row in appearance_rows:
        snapshot = _read_final_relationship_snapshot(appearance_row, global_b_id)
        if snapshot is None:
            continue
        return int(appearance_row["season_id"]), snapshot
    return None


def _apply_pair_relationship_values(
    connection: sqlite3.Connection,
    *,
    season_id: int,
    houseguest_a_id: int,
    houseguest_b_id: int,
    values: Mapping[str, float],
) -> None:
    """Persist bidirectional relationship values for one season pair."""
    for source_id, target_id in ((houseguest_a_id, houseguest_b_id), (houseguest_b_id, houseguest_a_id)):
        updated = connection.execute(
            """
            UPDATE relationships
            SET personal_affinity = ?,
                strategic_assessment = ?,
                trust = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE season_id = ? AND houseguest_a_id = ? AND houseguest_b_id = ?;
            """,
            (
                float(values["personal_affinity"]),
                float(values["strategic_assessment"]),
                float(values["trust"]),
                season_id,
                source_id,
                target_id,
            ),
        ).rowcount
        if updated == 0:
            connection.execute(
                """
                INSERT INTO relationships (
                    season_id,
                    houseguest_a_id,
                    houseguest_b_id,
                    personal_affinity,
                    strategic_assessment,
                    trust
                )
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (
                    season_id,
                    source_id,
                    target_id,
                    float(values["personal_affinity"]),
                    float(values["strategic_assessment"]),
                    float(values["trust"]),
                ),
            )


def _process_all_between_season_with_connection(
    connection: sqlite3.Connection,
    season_id: int,
    new_cast: Sequence[Houseguest] | None,
    *,
    rng: Random | None = None,
) -> dict[str, int]:
    """Apply between-season decay + showmance resolution for veteran pairs."""
    random_generator = rng or Random()

    if new_cast:
        cast_ids = [houseguest.id for houseguest in new_cast]
        placeholders = ", ".join("?" for _ in cast_ids)
        cast_rows = connection.execute(
            f"""
            SELECT h.id AS season_houseguest_id,
                   h.global_houseguest_id,
                   gh.seasons_played
            FROM houseguests h
            INNER JOIN global_houseguests gh ON gh.id = h.global_houseguest_id
            WHERE h.season_id = ?
              AND h.id IN ({placeholders})
              AND h.global_houseguest_id IS NOT NULL
              AND gh.seasons_played > 0;
            """,
            (season_id, *cast_ids),
        ).fetchall()
    else:
        cast_rows = connection.execute(
            """
            SELECT h.id AS season_houseguest_id,
                   h.global_houseguest_id,
                   gh.seasons_played
            FROM houseguests h
            INNER JOIN global_houseguests gh ON gh.id = h.global_houseguest_id
            WHERE h.season_id = ?
              AND h.global_houseguest_id IS NOT NULL
              AND gh.seasons_played > 0;
            """,
            (season_id,),
        ).fetchall()

    veterans = [
        {
            "season_houseguest_id": int(row["season_houseguest_id"]),
            "global_houseguest_id": int(row["global_houseguest_id"]),
        }
        for row in cast_rows
    ]

    decayed_pairs = 0
    showmance_resolutions = 0
    for i in range(len(veterans)):
        veteran_a = veterans[i]
        for j in range(i + 1, len(veterans)):
            veteran_b = veterans[j]
            snapshot_row = _latest_shared_relationship(
                connection,
                veteran_a["global_houseguest_id"],
                veteran_b["global_houseguest_id"],
            )
            if snapshot_row is None:
                continue
            last_shared_season, last_snapshot = snapshot_row
            years_apart = max(0, int(season_id) - int(last_shared_season))

            empathy_a, loyalty_a = _load_loyalty_empathy(connection, veteran_a["season_houseguest_id"])
            empathy_b, loyalty_b = _load_loyalty_empathy(connection, veteran_b["season_houseguest_id"])
            pair_payload = {
                **last_snapshot,
                "empathy_a": empathy_a,
                "loyalty_a": loyalty_a,
                "empathy_b": empathy_b,
                "loyalty_b": loyalty_b,
                "global_a_id": veteran_a["global_houseguest_id"],
                "global_b_id": veteran_b["global_houseguest_id"],
            }

            decayed_values = decay_relationships(pair_payload, years_apart)
            _apply_pair_relationship_values(
                connection,
                season_id=season_id,
                houseguest_a_id=veteran_a["season_houseguest_id"],
                houseguest_b_id=veteran_b["season_houseguest_id"],
                values=decayed_values,
            )
            decayed_pairs += 1

            showmance_result = resolve_showmance(
                {
                    **pair_payload,
                    **decayed_values,
                },
                rng=random_generator,
                connection=connection,
            )
            if showmance_result["outcome"] == "not_showmance":
                continue

            showmance_resolutions += 1
            _apply_pair_relationship_values(
                connection,
                season_id=season_id,
                houseguest_a_id=veteran_a["season_houseguest_id"],
                houseguest_b_id=veteran_b["season_houseguest_id"],
                values={
                    "personal_affinity": float(showmance_result["personal_affinity"]),
                    "strategic_assessment": float(decayed_values["strategic_assessment"]),
                    "trust": float(showmance_result["trust"]),
                },
            )

            threat_bonus = float(showmance_result.get("threat_bonus", 0.0))
            if threat_bonus > 0:
                for veteran in (veteran_a, veteran_b):
                    connection.execute(
                        """
                        UPDATE relationships
                        SET strategic_assessment = MIN(100, strategic_assessment + ?),
                            updated_at = CURRENT_TIMESTAMP
                        WHERE season_id = ?
                          AND houseguest_b_id = ?
                          AND houseguest_a_id NOT IN (?, ?);
                        """,
                        (
                            threat_bonus,
                            season_id,
                            veteran["season_houseguest_id"],
                            veteran_a["season_houseguest_id"],
                            veteran_b["season_houseguest_id"],
                        ),
                    )

    return {
        "decayed_pairs": decayed_pairs,
        "showmance_resolutions": showmance_resolutions,
    }


def process_all_between_season(
    season_id: int,
    new_cast: Sequence[Houseguest] | None = None,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
    rng: Random | None = None,
) -> dict[str, int]:
    """Public entrypoint for between-season veteran relationship processing."""
    if connection is not None:
        return _process_all_between_season_with_connection(
            connection,
            season_id,
            new_cast,
            rng=rng,
        )
    with transaction(db_path=db_path) as managed_connection:
        return _process_all_between_season_with_connection(
            managed_connection,
            season_id,
            new_cast,
            rng=rng,
        )


def resolve_all_active_showmances_after_season(
    season_id: int,
    *,
    db_path: str | Path | None = None,
    connection: sqlite3.Connection | None = None,
    rng: Random | None = None,
) -> int:
    """Resolve all currently active global showmances after a completed season."""
    random_generator = rng or Random()

    def _run(managed_connection: sqlite3.Connection) -> int:
        rows = managed_connection.execute(
            """
            SELECT a.id AS global_a_id,
                   b.id AS global_b_id
            FROM global_houseguests a
            INNER JOIN global_houseguests b
                ON b.id = a.showmance_partner_id
            WHERE a.showmance_partner_id IS NOT NULL
              AND a.id < b.id
              AND a.status <> 'deceased'
              AND b.status <> 'deceased';
            """
        ).fetchall()
        resolved = 0
        for row in rows:
            resolve_showmance(
                {
                    "global_a_id": int(row["global_a_id"]),
                    "global_b_id": int(row["global_b_id"]),
                    "personal_affinity": 80.0,
                    "trust": 70.0,
                    "empathy_a": 60.0,
                    "empathy_b": 60.0,
                    "loyalty_a": 60.0,
                    "loyalty_b": 60.0,
                },
                rng=random_generator,
                connection=managed_connection,
            )
            resolved += 1
        return resolved

    if connection is not None:
        return _run(connection)
    with transaction(db_path=db_path) as managed_connection:
        return _run(managed_connection)


__all__ = [
    "apply_bad_breakup_effects",
    "apply_marriage_effects",
    "decay_relationships",
    "process_all_between_season",
    "resolve_all_active_showmances_after_season",
    "resolve_showmance",
]
