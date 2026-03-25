"""Demographic content loading and generation helpers."""

from __future__ import annotations

import json
from pathlib import Path
import random

NamePools = dict[str, list[str]]
HometownRecord = dict[str, str]
OccupationRecord = dict[str, str]

INTEREST_POOL: tuple[str, ...] = (
    "fitness",
    "cooking",
    "music",
    "travel",
    "gaming",
    "reading",
    "sports",
    "art",
    "technology",
    "nature",
    "hiking",
    "photography",
    "fashion",
    "dance",
    "film",
    "podcasts",
    "board_games",
    "volunteering",
    "camping",
    "yoga",
    "coffee",
    "dogs",
    "cats",
    "baking",
    "gardening",
    "running",
)


def _get_data_dir(data_dir: Path | None = None) -> Path:
    """Return the content data directory path."""
    if data_dir is not None:
        return data_dir.resolve()
    return Path(__file__).resolve().parents[3] / "data"


def _load_json(path: Path) -> object:
    """Load JSON data from disk."""
    with path.open("r", encoding="utf-8") as file_handle:
        return json.load(file_handle)


def load_name_pools(data_dir: Path | None = None) -> NamePools:
    """Load first-name and last-name pools from data/names.json."""
    file_path = _get_data_dir(data_dir) / "names.json"
    payload = _load_json(file_path)
    if not isinstance(payload, dict):
        raise ValueError("names.json must contain an object.")

    required_keys = ("male_first_names", "female_first_names", "last_names")
    for key in required_keys:
        if key not in payload or not isinstance(payload[key], list):
            raise ValueError(f"names.json missing list key: {key}")

    return {
        "male_first_names": [str(name) for name in payload["male_first_names"]],
        "female_first_names": [str(name) for name in payload["female_first_names"]],
        "last_names": [str(name) for name in payload["last_names"]],
    }


def load_hometowns(data_dir: Path | None = None) -> list[HometownRecord]:
    """Load hometown records from data/hometowns.json."""
    file_path = _get_data_dir(data_dir) / "hometowns.json"
    payload = _load_json(file_path)
    if not isinstance(payload, list):
        raise ValueError("hometowns.json must contain a list.")

    hometowns: list[HometownRecord] = []
    for record in payload:
        if not isinstance(record, dict):
            raise ValueError("Each hometown record must be an object.")
        city = str(record.get("city", "")).strip()
        state = str(record.get("state", "")).strip()
        region = str(record.get("region", "")).strip()
        if not city or not state or not region:
            raise ValueError("Each hometown record must include city, state, and region.")
        hometowns.append({"city": city, "state": state, "region": region})

    return hometowns


def load_occupations(data_dir: Path | None = None) -> list[OccupationRecord]:
    """Load occupation records from data/occupations.json."""
    file_path = _get_data_dir(data_dir) / "occupations.json"
    payload = _load_json(file_path)
    if not isinstance(payload, list):
        raise ValueError("occupations.json must contain a list.")

    occupations: list[OccupationRecord] = []
    for record in payload:
        if not isinstance(record, dict):
            raise ValueError("Each occupation record must be an object.")
        title = str(record.get("title", "")).strip()
        category = str(record.get("category", "")).strip()
        if not title or not category:
            raise ValueError("Each occupation record must include title and category.")
        occupations.append({"title": title, "category": category})

    return occupations


def generate_name(
    rng: random.Random, used_names: set[str], name_pools: NamePools | None = None
) -> str:
    """Generate a unique full name and track it in used_names."""
    pools = name_pools or load_name_pools()
    first_name_pool_keys = ("male_first_names", "female_first_names")
    max_attempts = len(pools["last_names"]) * (
        len(pools["male_first_names"]) + len(pools["female_first_names"])
    )

    for _ in range(max_attempts):
        selected_pool_key = rng.choice(first_name_pool_keys)
        first_name = rng.choice(pools[selected_pool_key])
        last_name = rng.choice(pools["last_names"])
        full_name = f"{first_name} {last_name}"
        if full_name not in used_names:
            used_names.add(full_name)
            return full_name

    raise ValueError("Unable to generate a unique houseguest name from available pools.")


def generate_age(rng: random.Random) -> int:
    """Generate an age in [21, 45] with emphasis on 24-35."""
    ages = list(range(21, 46))
    weights = [5 if 24 <= age <= 35 else 1 for age in ages]
    return rng.choices(ages, weights=weights, k=1)[0]


def generate_hometown(
    rng: random.Random, hometowns: list[HometownRecord] | None = None
) -> HometownRecord:
    """Generate one hometown record from loaded hometowns."""
    records = hometowns or load_hometowns()
    return dict(rng.choice(records))


def generate_occupation(
    rng: random.Random, occupations: list[OccupationRecord] | None = None
) -> OccupationRecord:
    """Generate one occupation record from loaded occupations."""
    records = occupations or load_occupations()
    return dict(rng.choice(records))


def generate_interests(rng: random.Random, minimum_count: int = 3, maximum_count: int = 5) -> list[str]:
    """Generate 3-5 unique hobby interests."""
    if minimum_count < 1 or maximum_count < minimum_count:
        raise ValueError("Invalid interest count bounds.")
    selected_count = rng.randint(minimum_count, maximum_count)
    return rng.sample(list(INTEREST_POOL), k=selected_count)
