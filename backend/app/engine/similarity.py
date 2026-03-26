"""Hidden similarity bonus calculations for houseguest pairings."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from pathlib import Path
import sqlite3
from typing import Mapping, Sequence

from backend.app.database import transaction
from backend.app.generation.demographics import load_hometowns, load_occupations
from backend.app.models.houseguest import Houseguest

MAX_TOTAL_SIMILARITY_BONUS: float = 0.45

_RELATED_OCCUPATION_CATEGORY_PAIRS: set[tuple[str, str]] = {
    ("business", "service"),
    ("creative", "entertainment"),
    ("education", "public_service"),
    ("healthcare", "public_service"),
    ("legal", "business"),
    ("legal", "public_service"),
    ("science", "tech"),
}


@dataclass(frozen=True)
class SimilarityBreakdown:
    """Component-level similarity bonuses for one pair."""

    hometown_bonus: float
    age_bonus: float
    occupation_bonus: float
    interest_bonus: float

    @property
    def total_bonus(self) -> float:
        """Return bounded total similarity bonus."""
        total = self.hometown_bonus + self.age_bonus + self.occupation_bonus + self.interest_bonus
        return max(0.0, min(MAX_TOTAL_SIMILARITY_BONUS, total))


@lru_cache(maxsize=1)
def _occupation_category_lookup() -> dict[str, str]:
    """Return occupation-title -> category lookup from content data."""
    records = load_occupations()
    return {record["title"].strip().lower(): record["category"].strip().lower() for record in records}


@lru_cache(maxsize=1)
def _hometown_lookup_maps() -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    """Return hometown lookup maps for region resolution."""
    records = load_hometowns()
    city_state_to_region: dict[tuple[str, str], str] = {}
    state_to_region: dict[str, str] = {}
    for record in records:
        city = record["city"].strip().lower()
        state = record["state"].strip().upper()
        region = record["region"].strip()
        city_state_to_region[(city, state)] = region
        state_to_region[state] = region
    return city_state_to_region, state_to_region


def _normalize_pair_ids(a_id: int, b_id: int) -> tuple[int, int]:
    """Return ordered (smaller_id, larger_id) pair ids."""
    if a_id == b_id:
        raise ValueError("Similarity bonus cannot be computed for the same houseguest id.")
    return (a_id, b_id) if a_id < b_id else (b_id, a_id)


def _split_hometown_label(hometown: str) -> tuple[str, str]:
    """Split a hometown label of format 'City, ST' into normalized components."""
    parts = [part.strip() for part in hometown.split(",", maxsplit=1)]
    if len(parts) == 2:
        return parts[0].lower(), parts[1].upper()
    if len(parts) == 1:
        return parts[0].lower(), ""
    return "", ""


def _resolve_region(city: str, state: str) -> str | None:
    """Resolve region for a city/state pair using content lookups."""
    city_state_to_region, state_to_region = _hometown_lookup_maps()
    if city and state and (city, state) in city_state_to_region:
        return city_state_to_region[(city, state)]
    if state and state in state_to_region:
        return state_to_region[state]
    return None


def _get_occupation_category(houseguest: Houseguest) -> str | None:
    """Resolve occupation category from the configured occupation dataset."""
    lookup = _occupation_category_lookup()
    return lookup.get(houseguest.occupation.strip().lower())


def _get_interest_set(
    houseguest: Houseguest,
    interest_map: Mapping[int, Sequence[str]] | None = None,
) -> set[str]:
    """Extract normalized interests from explicit mapping or model extras."""
    if interest_map is not None and houseguest.id in interest_map:
        return {value.strip().lower() for value in interest_map[houseguest.id] if value.strip()}

    # The Houseguest model does not expose interests publicly by design, but
    # this fallback lets internal workflows pass interest data via extras.
    dynamic_interests = getattr(houseguest, "interests", None)
    if isinstance(dynamic_interests, Sequence):
        return {str(value).strip().lower() for value in dynamic_interests if str(value).strip()}
    return set()


def calculate_hometown_bonus(hg_a: Houseguest, hg_b: Houseguest) -> float:
    """Return hometown similarity bonus based on city/state/region overlap."""
    city_a, state_a = _split_hometown_label(hg_a.hometown)
    city_b, state_b = _split_hometown_label(hg_b.hometown)

    if city_a and state_a and city_a == city_b and state_a == state_b:
        return 0.15
    if state_a and state_a == state_b:
        return 0.10

    region_a = _resolve_region(city_a, state_a)
    region_b = _resolve_region(city_b, state_b)
    if region_a is not None and region_a == region_b:
        return 0.05
    return 0.0


def calculate_age_bonus(hg_a: Houseguest, hg_b: Houseguest) -> float:
    """Return age similarity bonus using absolute age difference thresholds."""
    age_gap = abs(hg_a.age - hg_b.age)
    if age_gap <= 2:
        return 0.12
    if age_gap <= 5:
        return 0.08
    if age_gap <= 10:
        return 0.04
    return 0.0


def calculate_occupation_bonus(hg_a: Houseguest, hg_b: Houseguest) -> float:
    """Return occupation similarity bonus using category and related-category rules."""
    category_a = _get_occupation_category(hg_a)
    category_b = _get_occupation_category(hg_b)
    if category_a is None or category_b is None:
        return 0.0
    if category_a == category_b:
        return 0.10

    pair = tuple(sorted((category_a, category_b)))
    if pair in _RELATED_OCCUPATION_CATEGORY_PAIRS:
        return 0.05
    return 0.0


def calculate_interest_bonus(
    hg_a: Houseguest,
    hg_b: Houseguest,
    interest_map: Mapping[int, Sequence[str]] | None = None,
) -> float:
    """Return shared-interest bonus from overlap count."""
    interest_set_a = _get_interest_set(hg_a, interest_map=interest_map)
    interest_set_b = _get_interest_set(hg_b, interest_map=interest_map)
    shared_count = len(interest_set_a & interest_set_b)

    if shared_count >= 3:
        return 0.08
    if shared_count == 2:
        return 0.05
    if shared_count == 1:
        return 0.02
    return 0.0


def _calculate_similarity_breakdown(
    hg_a: Houseguest,
    hg_b: Houseguest,
    interest_map: Mapping[int, Sequence[str]] | None = None,
) -> SimilarityBreakdown:
    """Return component-level similarity bonuses for one pair."""
    return SimilarityBreakdown(
        hometown_bonus=calculate_hometown_bonus(hg_a, hg_b),
        age_bonus=calculate_age_bonus(hg_a, hg_b),
        occupation_bonus=calculate_occupation_bonus(hg_a, hg_b),
        interest_bonus=calculate_interest_bonus(hg_a, hg_b, interest_map=interest_map),
    )


def _upsert_similarity_row(
    connection: sqlite3.Connection,
    a_id: int,
    b_id: int,
    breakdown: SimilarityBreakdown,
) -> None:
    """Insert or update one similarity bonus row."""
    ordered_a_id, ordered_b_id = _normalize_pair_ids(a_id, b_id)
    connection.execute(
        """
        INSERT INTO similarity_bonuses (
            houseguest_a_id, houseguest_b_id, hometown_bonus, age_bonus,
            occupation_bonus, interest_bonus, total_bonus
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(houseguest_a_id, houseguest_b_id)
        DO UPDATE SET
            hometown_bonus = excluded.hometown_bonus,
            age_bonus = excluded.age_bonus,
            occupation_bonus = excluded.occupation_bonus,
            interest_bonus = excluded.interest_bonus,
            total_bonus = excluded.total_bonus;
        """,
        (
            ordered_a_id,
            ordered_b_id,
            breakdown.hometown_bonus,
            breakdown.age_bonus,
            breakdown.occupation_bonus,
            breakdown.interest_bonus,
            breakdown.total_bonus,
        ),
    )


def calculate_total_similarity(
    hg_a: Houseguest,
    hg_b: Houseguest,
    interest_map: Mapping[int, Sequence[str]] | None = None,
    *,
    connection: sqlite3.Connection | None = None,
    db_path: str | Path | None = None,
) -> float:
    """
    Return total similarity bonus and persist the pair to similarity_bonuses.
    """
    breakdown = _calculate_similarity_breakdown(hg_a, hg_b, interest_map=interest_map)
    if connection is not None:
        _upsert_similarity_row(connection, hg_a.id, hg_b.id, breakdown)
        return breakdown.total_bonus

    with transaction(db_path=db_path) as managed_connection:
        _upsert_similarity_row(managed_connection, hg_a.id, hg_b.id, breakdown)
    return breakdown.total_bonus


def initialize_similarity_bonuses(
    houseguests: Sequence[Houseguest],
    interest_map: Mapping[int, Sequence[str]] | None = None,
    *,
    connection: sqlite3.Connection | None = None,
    db_path: str | Path | None = None,
) -> int:
    """Calculate and persist similarity bonuses for all unique pairs."""
    ordered_houseguests = sorted(houseguests, key=lambda houseguest: houseguest.id)
    pair_count = 0

    if connection is not None:
        for hg_a, hg_b in combinations(ordered_houseguests, 2):
            breakdown = _calculate_similarity_breakdown(hg_a, hg_b, interest_map=interest_map)
            _upsert_similarity_row(connection, hg_a.id, hg_b.id, breakdown)
            pair_count += 1
        return pair_count

    with transaction(db_path=db_path) as managed_connection:
        for hg_a, hg_b in combinations(ordered_houseguests, 2):
            breakdown = _calculate_similarity_breakdown(hg_a, hg_b, interest_map=interest_map)
            _upsert_similarity_row(managed_connection, hg_a.id, hg_b.id, breakdown)
            pair_count += 1
    return pair_count


def get_similarity_bonus(
    a_id: int,
    b_id: int,
    *,
    connection: sqlite3.Connection | None = None,
    db_path: str | Path | None = None,
) -> float:
    """Fetch total similarity bonus for a pair, handling id order symmetry."""
    if a_id == b_id:
        return 0.0
    ordered_a_id, ordered_b_id = _normalize_pair_ids(a_id, b_id)

    def _fetch(active_connection: sqlite3.Connection) -> float:
        row = active_connection.execute(
            """
            SELECT total_bonus
            FROM similarity_bonuses
            WHERE houseguest_a_id = ? AND houseguest_b_id = ?;
            """,
            (ordered_a_id, ordered_b_id),
        ).fetchone()
        if row is None:
            return 0.0
        return float(row["total_bonus"]) if "total_bonus" in row.keys() else float(row[0])

    if connection is not None:
        return _fetch(connection)

    with transaction(db_path=db_path) as managed_connection:
        return _fetch(managed_connection)


__all__ = [
    "MAX_TOTAL_SIMILARITY_BONUS",
    "calculate_age_bonus",
    "calculate_hometown_bonus",
    "calculate_interest_bonus",
    "calculate_occupation_bonus",
    "calculate_total_similarity",
    "get_similarity_bonus",
    "initialize_similarity_bonuses",
]
