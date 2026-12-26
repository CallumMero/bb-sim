"""eventkit.py — Event Template Authoring Toolkit for bb-sim.

Six subcommands:
  validate  — JSON-schema + allowlist checks against the live library.
  preview   — Select + render a template for a given category and context.
  coverage  — Show how many templates match each condition value; flag black holes.
  lint      — Duplicate ids, impossible conditions, near-duplicate text, unused tags.
  stats     — Counts per category, tier, tag; progress toward the release target.
  simulate  — Play seeded seasons and report what was really narrated.

Run from repo root with:
  PYTHONPATH=. python scripts/eventkit.py <subcommand> [args]
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
import re
import sys
import tempfile
import unicodedata
from pathlib import Path
from random import Random
from typing import Any

# ---------------------------------------------------------------------------
# Ensure repo root is on sys.path when run as a script.
# ---------------------------------------------------------------------------
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.app.engine.event_engine import (  # noqa: E402
    _CATEGORY_CONDITION_KEYS,
    _CATEGORY_VARIABLE_KEYS,
    _SHARED_CONDITION_KEYS,
    _SHARED_VARIABLE_KEYS,
    _render_template,
    _select_template,
    load_event_template_library,
    validate_event_templates,
)
from backend.app.database import get_connection  # noqa: E402
from backend.app.engine.event_conditions import conditions_match  # noqa: E402
from backend.app.engine.season_manager import create_season, run_full_season  # noqa: E402
from backend.app.generation.archetypes import ARCHETYPES  # noqa: E402

_SCHEMA_PATH = _REPO_ROOT / "data" / "events" / "_schema.json"
_EVENT_DIR = _REPO_ROOT / "data" / "events"

# Release scope: 330 reachable templates across the nine non-twist categories.
_RELEASE_TARGET = 330
_ARCHETYPES = [name.lower() for name in ARCHETYPES]

# ---------------------------------------------------------------------------
# Allowlist enum values for coverage analysis.
# These are the documented possible values for categorical condition keys.
# ---------------------------------------------------------------------------
_ENUM_VALUES: dict[str, list[Any]] = {
    "vote_style": [
        "blindside", "unanimous", "landslide", "clear", "close", "lone_voter", "hoh_tiebreak", "sole_hoh_vote",
    ],
    "vote_kind": ["house_vote", "hoh_tiebreak", "sole_hoh_vote"],
    "round": ["ordinary", "final_three"],
    "comp_kind": ["hoh", "veto"],
    "outcome": ["departure", "subgroup_split", "confrontation"],
    "dissolve_reason": ["fracture", "eviction"],
    "moment": [
        "won_hoh", "won_final_hoh", "won_veto", "nominated", "final_three_block", "replacement", "saved", "survived",
    ],
    "is_long_shot": [True, False],
    "is_favorite": [True, False],
    "is_payback": [True, False],
    "nominates_ally": [True, False],
    "is_biggest_threat": [True, False],
    "ally_voted_out": [True, False],
    "joins_jury": [True, False],
    "self_save": [True, False],
    "jury_tiebreak": [True, False],
    "season_phase": ["premiere", "early", "mid", "jury", "late", "finale"],
    "nomination_style": ["strategic", "revenge", "alliance_driven", "pawn"],
    "alliance_event": ["formed", "exposed", "dissolved"],
    "twist_type": ["battle_back", "double_eviction", "hacker", "pandoras_box", "secret_power"],
    "is_dominant": [True, False],
    "is_moderate": [True, False],
    "is_upset": [True, False],
    "is_close_finish": [True, False],
    "veto_used": [True, False],
    "is_blindside": [True, False],
    "is_unanimous": [True, False],
    "is_repeat_nominee": [True, False],
    "winner_threat_level": ["low", "medium", "high"],
    "evicted_threat_level": ["low", "medium", "high"],
    "hoh_threat_level": ["low", "medium", "high"],
    "winner_archetype": _ARCHETYPES,
    "runner_up_archetype": _ARCHETYPES,
    "hoh_archetype": _ARCHETYPES,
    "nominee1_archetype": _ARCHETYPES,
    "nominee2_archetype": _ARCHETYPES,
    "evicted_archetype": _ARCHETYPES,
    "archetype": list(ARCHETYPES),
    "event_subtype": ["argument", "bonding", "positive_chat", "neutral_chat", "negative_chat"],
}

# ---------------------------------------------------------------------------
# Presets for `preview` subcommand.
# ---------------------------------------------------------------------------
_PRESETS: dict[str, dict[str, Any]] = {
    "comp_upset": {
        "is_upset": True,
        "is_dominant": False,
        "is_moderate": False,
        "is_close_finish": False,
        "winner_threat_level": "low",
        "winner_archetype": "floater",
        "runner_up_archetype": "comp_beast",
        "season_phase": "mid",
        "house_size": 10,
        "winner_name": "Jordan",
        "runner_up_name": "Milo",
        "winner_prob": 8.0,
        "runner_up_prob": 62.0,
        "comp_type": "HOH",
        "category": "competition",
        "continuity_last_evicted_name": "Bea",
        "continuity_last_hoh_name": "Milo",
        "continuity_previous_event_type": "eviction",
        "continuity_current_week_number": 5,
        "emotion_tension": 0.8,
        "emotion_confidence": 0.3,
        "emotion_momentum": 0.4,
        "emotion_tone": "high-stakes",
    },
    "evict_jury_blindside": {
        "vote_style": "blindside",
        "season_phase": "jury",
        "evicted_archetype": "strategist",
        "evicted_threat_level": "high",
        "is_repeat_nominee": False,
        "times_nominated": 1,
        "house_size": 8,
        "evicted_name": "Remy",
        "vote_count_for": 4,
        "vote_count_against": 2,
        "total_voters": 6,
        "continuity_last_evicted_name": "Noor",
        "continuity_last_hoh_name": "Hugo",
        "continuity_previous_event_type": "veto_ceremony",
        "continuity_current_week_number": 9,
        "emotion_tension": 0.95,
        "emotion_confidence": 0.5,
        "emotion_momentum": 0.6,
        "emotion_tone": "chaotic",
    },
    "finale_unanimous": {
        "is_unanimous": True,
        "season_phase": "finale",
        "house_size": 2,
        "winner_name": "Mateo",
        "runner_up_name": "Jules",
        "winner_votes": 7,
        "runner_up_votes": 0,
        "jury_size": 7,
        "continuity_last_evicted_name": "Ines",
        "continuity_last_hoh_name": "Mateo",
        "continuity_previous_event_type": "eviction",
        "continuity_current_week_number": 14,
        "emotion_tension": 0.7,
        "emotion_confidence": 0.9,
        "emotion_momentum": 0.85,
        "emotion_tone": "triumphant",
    },
    "nom_revenge": {
        "is_payback": True,
        "round": "ordinary",
        "hoh_first": "Noor",
        "payback_name": "Tess",
        "payback_other_name": "Marlow",
        "payback_week": 4,
        "hoh_archetype": "wildcard",
        "nominee1_archetype": "strategist",
        "nominee2_archetype": "social_butterfly",
        "hoh_threat_level": "medium",
        "is_repeat_nominee": False,
        "times_nominated": 1,
        "season_phase": "mid",
        "house_size": 9,
        "hoh_name": "Noor",
        "nominee1_name": "Tess",
        "nominee2_name": "Marlow",
        "continuity_last_evicted_name": "Omar",
        "continuity_last_hoh_name": "Tess",
        "continuity_previous_event_type": "eviction",
        "continuity_current_week_number": 6,
        "emotion_tension": 0.85,
        "emotion_confidence": 0.6,
        "emotion_momentum": 0.5,
        "emotion_tone": "tense",
    },
    "veto_used": {
        "veto_used": True,
        "self_save": False,
        "season_phase": "jury",
        "house_size": 7,
        "veto_winner_name": "Priya",
        "saved_name": "Sam",
        "replacement_name": "Theo",
        "continuity_last_evicted_name": "Wren",
        "continuity_last_hoh_name": "Lena",
        "continuity_previous_event_type": "nomination",
        "continuity_current_week_number": 10,
        "emotion_tension": 0.6,
        "emotion_confidence": 0.7,
        "emotion_momentum": 0.55,
        "emotion_tone": "strategic",
    },
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_library(force_reload: bool = False) -> dict[str, list[dict[str, Any]]]:
    """Load the template library with cache bypass for validate/lint/stats."""
    return load_event_template_library(force_reload=force_reload)


def _allowed_condition_keys(category: str) -> frozenset[str]:
    return _CATEGORY_CONDITION_KEYS.get(category, frozenset()) | _SHARED_CONDITION_KEYS


def _allowed_variable_keys(category: str) -> frozenset[str]:
    return _CATEGORY_VARIABLE_KEYS.get(category, frozenset()) | _SHARED_VARIABLE_KEYS


# ---------------------------------------------------------------------------
# 1. VALIDATE
# ---------------------------------------------------------------------------

def cmd_validate(
    *,
    template_dir: Path | None = None,
    echo: bool = True,
) -> list[str]:
    """Run full validation: JSON schema + engine allowlist/dup/fallback checks.

    Returns the list of error strings. Empty list = clean.
    """
    try:
        import jsonschema  # noqa: PLC0415
    except ImportError:
        msg = "jsonschema not installed. Run: pip install 'jsonschema>=4.0'"
        if echo:
            print(msg, file=sys.stderr)
        return [msg]

    schema_path = _SCHEMA_PATH
    if not schema_path.exists():
        err = f"Schema file not found: {schema_path}"
        if echo:
            print(err, file=sys.stderr)
        return [err]

    raw_schema = json.loads(schema_path.read_text(encoding="utf-8"))
    event_dir = template_dir or _EVENT_DIR
    errors: list[str] = []

    # Phase A: JSON schema validation of each category file.
    json_files = sorted(p for p in event_dir.rglob("*.json") if not p.name.startswith("_"))
    for file_path in json_files:
        try:
            payload = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{file_path.name}: JSON parse error — {exc}")
            continue
        try:
            jsonschema.validate(instance=payload, schema=raw_schema)
        except jsonschema.ValidationError as exc:
            category_label = payload.get("category", file_path.parent.name) if isinstance(payload, dict) else file_path.parent.name
            errors.append(f"{category_label} ({file_path.name}): schema error — {exc.message}")
        except jsonschema.SchemaError as exc:
            errors.append(f"_schema.json is invalid: {exc.message}")

    # Phase B: engine allowlist / duplicate / fallback checks.
    # Force a clean load for validate so we bypass the module-level cache.
    try:
        library = load_event_template_library(
            template_dir=event_dir,
            force_reload=True,
        )
    except ValueError as exc:
        errors.append(f"Library load error: {exc}")
        if echo:
            _print_validation_results(errors)
        return errors

    engine_errors = validate_event_templates(template_library=library)
    errors.extend(engine_errors)

    if echo:
        _print_validation_results(errors)
    return errors


def _print_validation_results(errors: list[str]) -> None:
    if not errors:
        print("validate: OK — library is clean (0 errors).")
    else:
        print(f"validate: FAILED — {len(errors)} error(s):")
        for err in errors:
            print(f"  ERROR: {err}")


# ---------------------------------------------------------------------------
# 2. PREVIEW
# ---------------------------------------------------------------------------

def cmd_preview(
    *,
    category: str,
    context: dict[str, Any] | None = None,
    preset: str | None = None,
    seed: int = 42,
    echo: bool = True,
) -> dict[str, Any]:
    """Select and render a template for the given category and context.

    Returns a dict with keys: template_id, tier, text, warnings.
    """
    library = _load_library()
    templates = library.get(category)
    if templates is None:
        msg = f"Unknown category '{category}'. Available: {sorted(library)}"
        if echo:
            print(msg, file=sys.stderr)
        return {"error": msg}

    # Build merged context from preset and/or inline context.
    merged: dict[str, Any] = {}
    if preset is not None:
        if preset not in _PRESETS:
            msg = f"Unknown preset '{preset}'. Available: {sorted(_PRESETS)}"
            if echo:
                print(msg, file=sys.stderr)
            return {"error": msg}
        merged.update(_PRESETS[preset])
    if context is not None:
        merged.update(context)

    # Warn on unknown context keys.
    allowed_conds = _allowed_condition_keys(category)
    allowed_vars = _allowed_variable_keys(category)
    allowed_all = allowed_conds | allowed_vars
    warnings: list[str] = []
    for key in merged:
        if key not in allowed_all:
            warnings.append(f"Context key '{key}' is not in the allowlist for category '{category}'.")

    rng = Random(seed)
    selected = _select_template(
        season_id=0,
        current_week=0,
        templates=templates,
        context=merged,
        rng=rng,
    )

    text = _render_template(str(selected.get("text", "")), merged)

    result: dict[str, Any] = {
        "template_id": str(selected.get("id", "")),
        "tier": str(selected.get("tier", "")),
        "text": text,
        "warnings": warnings,
    }

    if echo:
        print(f"category : {category}")
        print(f"template : {result['template_id']}")
        print(f"tier     : {result['tier']}")
        print(f"text     : {result['text']}")
        if warnings:
            for w in warnings:
                print(f"WARNING  : {w}")

    return result


# ---------------------------------------------------------------------------
# 3. COVERAGE
# ---------------------------------------------------------------------------

def cmd_coverage(*, echo: bool = True) -> dict[str, Any]:
    """For each category, show per-condition-value template counts. Flag black holes.

    A "black hole" is a condition-value combination where zero specific/standard
    templates match (the only coverage is the fallback tier or nothing).

    Returns a nested dict: {category: {condition_key: {value: {specific, standard, fallback}}}}.
    """
    library = _load_library()
    report: dict[str, Any] = {}

    for category, templates in library.items():
        cat_cond_keys = list(_CATEGORY_CONDITION_KEYS.get(category, frozenset()))
        # Also add shared condition keys that templates in this category actually use.
        shared_used: set[str] = set()
        for t in templates:
            for k in t.get("conditions", {}):
                if k in _SHARED_CONDITION_KEYS:
                    shared_used.add(k)
        all_keys = cat_cond_keys + sorted(shared_used)

        cat_report: dict[str, Any] = {}

        for key in all_keys:
            values = _ENUM_VALUES.get(key, [])
            if not values:
                continue

            key_report: dict[Any, dict[str, int]] = {}
            for val in values:
                probe = {key: val}
                counts = {"specific": 0, "standard": 0, "fallback": 0}
                for t in templates:
                    conds = dict(t.get("conditions", {}))
                    if conditions_match(conds, probe):
                        tier = str(t.get("tier", "fallback"))
                        if tier in counts:
                            counts[tier] += 1
                key_report[str(val)] = counts

            cat_report[key] = key_report

        report[category] = cat_report

    if echo:
        _print_coverage(report)

    return report


def _print_coverage(report: dict[str, Any]) -> None:
    print("=" * 68)
    print("COVERAGE REPORT")
    print("=" * 68)
    for category, cat_report in sorted(report.items()):
        print(f"\n[{category}]")
        if not cat_report:
            print("  (no condition keys tracked)")
            continue
        for key, key_report in sorted(cat_report.items()):
            print(f"  {key}:")
            for val, counts in sorted(key_report.items()):
                specific = counts["specific"]
                standard = counts["standard"]
                fallback = counts["fallback"]
                is_black_hole = (specific + standard) == 0
                flag = "  *** BLACK HOLE ***" if is_black_hole else ""
                print(
                    f"    {str(val):<30}  specific={specific}  standard={standard}  fallback={fallback}{flag}"
                )


# ---------------------------------------------------------------------------
# 4. LINT
# ---------------------------------------------------------------------------

def _normalize_text(text: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace for similarity checks."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"\{[^{}]+\}", " VAR ", text)  # collapse placeholders
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _jaccard(a: str, b: str, n: int = 3) -> float:
    """Character n-gram Jaccard similarity between two strings."""
    if not a or not b:
        return 0.0
    grams_a = {a[i:i+n] for i in range(len(a) - n + 1)}
    grams_b = {b[i:i+n] for i in range(len(b) - n + 1)}
    if not grams_a or not grams_b:
        return 0.0
    intersection = grams_a & grams_b
    union = grams_a | grams_b
    return len(intersection) / len(union)


def _conditions_are_contradictory(conditions: dict[str, Any]) -> bool:
    """Detect conditions where the same key has two contradicting equality constraints."""
    # Check for two entries on the same key that are structurally contradictory.
    # This is possible if a template somehow has the same key twice (JSON objects
    # deduplicate by key, so the only real case is: {"eq": X} on a key that is
    # also constrained by {"neq": X} in the same dict — but since JSON objects
    # can only hold each key once, this only fires if conditions has a mapping
    # with contradicting operators.
    for _key, expected in conditions.items():
        if not isinstance(expected, dict):
            continue
        eq_val = expected.get("eq")
        neq_val = expected.get("neq")
        if eq_val is not None and neq_val is not None and eq_val == neq_val:
            return True
        gt_val = expected.get("gt")
        lt_val = expected.get("lt")
        gte_val = expected.get("gte")
        lte_val = expected.get("lte")
        # Contradictory range: gt X and lt X (or lte X, gte X combos)
        if gt_val is not None and lt_val is not None and gt_val >= lt_val:
            return True
        if gte_val is not None and lte_val is not None and gte_val > lte_val:
            return True
        if gt_val is not None and lte_val is not None and gt_val >= lte_val:
            return True
        if gte_val is not None and lt_val is not None and gte_val >= lt_val:
            return True
    return False


def cmd_lint(*, echo: bool = True) -> dict[str, Any]:
    """Run lint checks across the full library.

    Checks:
      1. Duplicate template ids across ALL files.
      2. Templates whose conditions are impossible (contradictory).
      3. Near-duplicate text within a category (Jaccard > 0.90).
      4. Tags declared in templates but never used across ANY template in the library.

    Returns a dict with keys:
      duplicate_ids, impossible_conditions, near_duplicate_text, unused_tags.
    """
    library = _load_library()

    # 1. Duplicate ids across all files.
    all_ids: dict[str, list[str]] = {}
    for category, templates in library.items():
        for t in templates:
            tid = str(t.get("id", ""))
            all_ids.setdefault(tid, []).append(category)
    duplicate_ids = {tid: cats for tid, cats in all_ids.items() if len(cats) > 1}

    # 2. Impossible conditions.
    impossible: list[dict[str, Any]] = []
    for category, templates in library.items():
        for t in templates:
            conds = dict(t.get("conditions", {}))
            if _conditions_are_contradictory(conds):
                impossible.append({"category": category, "id": str(t.get("id", "")), "conditions": conds})

    # 3. Near-duplicate text within each category.
    near_dupes: list[dict[str, Any]] = []
    for category, templates in library.items():
        normalized = [(t, _normalize_text(str(t.get("text", "")))) for t in templates]
        for i, (ta, na) in enumerate(normalized):
            for tb, nb in normalized[i+1:]:
                sim = _jaccard(na, nb)
                if sim > 0.90:
                    near_dupes.append({
                        "category": category,
                        "id_a": str(ta.get("id", "")),
                        "id_b": str(tb.get("id", "")),
                        "similarity": round(sim, 3),
                    })

    # 4. Unused tags: tags declared in templates but never referenced elsewhere.
    # "Used" means appearing in at least 2 distinct templates (i.e., actually grouping things).
    # Tags that only appear in one template across the entire library are flagged as orphans.
    tag_usage: dict[str, int] = {}
    for _cat, templates in library.items():
        for t in templates:
            for tag in t.get("tags", []):
                tag_usage[str(tag)] = tag_usage.get(str(tag), 0) + 1
    unused_tags = [tag for tag, count in sorted(tag_usage.items()) if count == 1]

    result = {
        "duplicate_ids": duplicate_ids,
        "impossible_conditions": impossible,
        "near_duplicate_text": near_dupes,
        "unused_tags": unused_tags,
    }

    if echo:
        _print_lint(result)

    return result


def _print_lint(result: dict[str, Any]) -> None:
    print("=" * 68)
    print("LINT REPORT")
    print("=" * 68)

    dupes = result["duplicate_ids"]
    print(f"\nDuplicate ids across files: {len(dupes)}")
    for tid, cats in sorted(dupes.items()):
        print(f"  {tid}: appears in {cats}")

    impossible = result["impossible_conditions"]
    print(f"\nImpossible conditions: {len(impossible)}")
    for item in impossible:
        print(f"  [{item['category']}] {item['id']}: {item['conditions']}")

    near_dupes = result["near_duplicate_text"]
    print(f"\nNear-duplicate text (>0.90 Jaccard): {len(near_dupes)}")
    for nd in near_dupes:
        print(f"  [{nd['category']}] '{nd['id_a']}' ~ '{nd['id_b']}' (sim={nd['similarity']})")

    unused_tags = result["unused_tags"]
    print(f"\nSingle-use tags (orphan tags): {len(unused_tags)}")
    if unused_tags:
        print("  " + ", ".join(unused_tags))

    print("\n(lint exits 0 — informational only)")


# ---------------------------------------------------------------------------
# 5. STATS
# ---------------------------------------------------------------------------

def cmd_stats(*, echo: bool = True) -> dict[str, Any]:
    """Print counts per category, tier, tag; total library size; progress to target.

    Returns a dict with keys: per_category, per_tier, per_tag, total, target, progress_pct.
    """
    library = _load_library()

    per_category: dict[str, int] = {cat: len(templates) for cat, templates in sorted(library.items())}
    per_tier: dict[str, int] = {}
    per_tag: dict[str, int] = {}

    for _cat, templates in library.items():
        for t in templates:
            tier = str(t.get("tier", "fallback"))
            per_tier[tier] = per_tier.get(tier, 0) + 1
            for tag in t.get("tags", []):
                per_tag[str(tag)] = per_tag.get(str(tag), 0) + 1

    total = sum(per_category.values())
    # Twists are outside the release, and an unreachable line is not content.
    release_total = sum(
        1
        for category, templates in library.items()
        for template in templates
        if category != "twist" and not template.get("unreachable")
    )
    target = _RELEASE_TARGET
    progress_pct = round(release_total / target * 100, 1)

    result: dict[str, Any] = {
        "per_category": per_category,
        "per_tier": per_tier,
        "per_tag": per_tag,
        "total": total,
        "release_total": release_total,
        "target": target,
        "progress_pct": progress_pct,
    }

    if echo:
        _print_stats(result)

    return result


def _print_stats(result: dict[str, Any]) -> None:
    print("=" * 68)
    print("STATS REPORT")
    print("=" * 68)

    print("\nTemplates per category:")
    for cat, count in sorted(result["per_category"].items()):
        print(f"  {cat:<20} {count:>4}")

    print("\nTemplates per tier:")
    for tier in ("specific", "standard", "fallback"):
        count = result["per_tier"].get(tier, 0)
        print(f"  {tier:<20} {count:>4}")

    print("\nTemplates per tag (top 20):")
    sorted_tags = sorted(result["per_tag"].items(), key=lambda kv: (-kv[1], kv[0]))
    for tag, count in sorted_tags[:20]:
        print(f"  {tag:<30} {count:>4}")

    total = result["total"]
    target = result["target"]
    progress_pct = result["progress_pct"]
    bar_filled = int(progress_pct / 2)
    bar = "#" * bar_filled + "-" * (50 - bar_filled)
    print(f"\nTotal templates : {total}")
    print(f"Release content : {result['release_total']} (reachable, without twists)")
    print(f"Target          : {target}")
    print(f"Progress        : [{bar}] {progress_pct}%")


# ---------------------------------------------------------------------------
# 6. SIMULATE
# ---------------------------------------------------------------------------

def cmd_simulate(*, seasons: int = 10, first_seed: int = 100, echo: bool = True) -> dict[str, Any]:
    """Play whole seasons in a temporary database and report what was narrated.

    Casts cycle through 12 to 18. Returns the fallback share, the share per
    category, the templates used and never used, and the worst repetition.
    """
    lines: list[tuple[int, str, str, str]] = []
    with tempfile.TemporaryDirectory(prefix="eventkit-") as directory:
        for index in range(seasons):
            db_path = Path(directory) / f"season-{index}.db"
            season = create_season({"houseguest_count": 12 + index % 7, "seed": first_seed + index}, db_path=db_path)
            run_full_season(season, db_path=db_path)
            with closing(get_connection(db_path)) as connection:
                rows = connection.execute(
                    "SELECT template_id, template_category, content FROM narrative_log ORDER BY id;"
                ).fetchall()
            lines.extend((index, str(row[0]), str(row[1]), str(row[2])) for row in rows)

    library = _load_library()
    tiers = {str(t["id"]): str(t["tier"]) for templates in library.values() for t in templates}
    used = Counter(template_id for _, template_id, _, _ in lines)
    by_category: dict[str, dict[str, int]] = {}
    for _, template_id, category, _ in lines:
        counts = by_category.setdefault(category, {"lines": 0, "fallback": 0})
        counts["lines"] += 1
        counts["fallback"] += tiers.get(template_id) == "fallback"
    per_season = Counter((index, template_id) for index, template_id, _, _ in lines)
    result: dict[str, Any] = {
        "seasons": seasons,
        "lines": len(lines),
        "fallback_pct": round(100 * sum(c["fallback"] for c in by_category.values()) / max(1, len(lines)), 1),
        "by_category": by_category,
        "templates_used": len(used),
        "never_used": sorted(
            str(t["id"])
            for category, templates in library.items()
            for t in templates
            if category != "twist" and not t.get("unreachable") and str(t["id"]) not in used
        ),
        "unreachable": sorted(str(t["id"]) for ts in library.values() for t in ts if t.get("unreachable")),
        "most_repeated_in_a_season": max(per_season.values(), default=0),
        "adjacent_repeats": sum(
            1 for left, right in zip(lines, lines[1:]) if left[0] == right[0] and left[3] == right[3]
        ),
    }
    if echo:
        _print_simulate(result)
    return result


def _print_simulate(result: dict[str, Any]) -> None:
    print("=" * 68)
    print("SIMULATION REPORT")
    print("=" * 68)
    print(f"\nSeasons: {result['seasons']}   Lines: {result['lines']}   Fallback: {result['fallback_pct']}%")
    for category, counts in sorted(result["by_category"].items()):
        share = round(100 * counts["fallback"] / counts["lines"])
        print(f"  {category:<20} {counts['lines']:>5} lines  {share:>3}% fallback")
    print(f"\nTemplates used                : {result['templates_used']}")
    print(f"Most uses of one in a season  : {result['most_repeated_in_a_season']}")
    print(f"Identical lines side by side  : {result['adjacent_repeats']}")
    print(f"\nReachable but not seen ({len(result['never_used'])}):")
    print("  " + (", ".join(result["never_used"]) or "none"))
    print(f"\nMarked unreachable ({len(result['unreachable'])}):")
    print("  " + (", ".join(result["unreachable"]) or "none"))


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="eventkit",
        description="bb-sim event template authoring toolkit.",
    )
    subparsers = parser.add_subparsers(dest="subcommand", metavar="<subcommand>")
    subparsers.required = True

    # validate
    p_validate = subparsers.add_parser("validate", help="Validate the template library.")
    p_validate.add_argument(
        "--template-dir",
        type=Path,
        default=None,
        help="Override the events directory (default: data/events).",
    )

    # preview
    p_preview = subparsers.add_parser("preview", help="Preview template selection for a category + context.")
    p_preview.add_argument("--category", required=True, help="Category name (e.g. competition).")
    ctx_group = p_preview.add_mutually_exclusive_group()
    ctx_group.add_argument("--context", default=None, help="JSON dict of context key/value pairs.")
    ctx_group.add_argument(
        "--preset",
        default=None,
        choices=sorted(_PRESETS),
        help="Named context preset.",
    )
    p_preview.add_argument("--seed", type=int, default=42, help="RNG seed for deterministic selection (default: 42).")

    # coverage
    subparsers.add_parser("coverage", help="Show per-condition-value template counts; flag black holes.")

    # lint
    subparsers.add_parser("lint", help="Duplicate ids, impossible conditions, near-duplicate text, unused tags.")

    # stats
    subparsers.add_parser("stats", help="Template counts per category, tier, tag; progress toward target.")

    # simulate
    p_simulate = subparsers.add_parser("simulate", help="Play seeded seasons and report real usage.")
    p_simulate.add_argument("--seasons", type=int, default=10, help="Number of seasons (default: 10).")
    p_simulate.add_argument("--seed", type=int, default=100, help="Seed of the first season (default: 100).")

    args = parser.parse_args(argv)

    if args.subcommand == "validate":
        errors = cmd_validate(template_dir=args.template_dir)
        return 1 if errors else 0

    if args.subcommand == "preview":
        inline_ctx: dict[str, Any] | None = None
        if args.context is not None:
            try:
                inline_ctx = json.loads(args.context)
            except json.JSONDecodeError as exc:
                print(f"ERROR: --context is not valid JSON: {exc}", file=sys.stderr)
                return 2
        result = cmd_preview(
            category=args.category,
            context=inline_ctx,
            preset=args.preset,
            seed=args.seed,
        )
        return 0 if "error" not in result else 1

    if args.subcommand == "coverage":
        cmd_coverage()
        return 0

    if args.subcommand == "lint":
        cmd_lint()
        return 0

    if args.subcommand == "stats":
        cmd_stats()
        return 0

    if args.subcommand == "simulate":
        cmd_simulate(seasons=args.seasons, first_seed=args.seed)
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
