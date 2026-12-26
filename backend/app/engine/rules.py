"""Season rules resolved from a saved config.

A save keeps the rules it started with: `rules_version` is stamped when a season
is created, and a config without one is a legacy (version 1) save.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

LEGACY_RULES_VERSION: int = 1
RULES_VERSION: int = 2
_DEFAULT_FINALE_THRESHOLD: int = 2
# Version 1 seats eight jurors, version 2 the Classic seven (places 9 to 3).
_LEGACY_JURY_START: int = 9
_CLASSIC_JURY_START: int = 8


@dataclass(frozen=True)
class SeasonRules:
    """Resolved rules for one season."""

    version: int
    jury_start: int  # An evictee joins the jury when at most this many remain.
    finale_threshold: int
    final_three_single_hoh: bool
    weighted_hoh_tiebreak: bool
    precheck_veto: bool
    fixed_seven_day_week: bool
    prune_evicted_members: bool  # Also keeps evictees out of alliance formation and house-size checks.
    alliance_events_shape_drift: bool

    def joins_jury(self, remaining_active: int) -> bool:
        """Return whether an eviction leaving this many players seats a juror."""
        return 1 < remaining_active <= self.jury_start


def rules_for_config(config: Mapping[str, Any]) -> SeasonRules:
    """Resolve the rules a season was created with."""
    version = int(config.get("rules_version") or LEGACY_RULES_VERSION)
    if version not in {LEGACY_RULES_VERSION, RULES_VERSION}:
        raise ValueError(
            f"This season uses rules version {version}, but this version of BB-Sim supports up to {RULES_VERSION}."
        )
    classic = version == RULES_VERSION
    default_jury_start = _CLASSIC_JURY_START if classic else _LEGACY_JURY_START
    return SeasonRules(
        version=version,
        jury_start=int(config.get("jury_start", default_jury_start)),
        finale_threshold=int(config.get("finale_threshold", _DEFAULT_FINALE_THRESHOLD)),
        final_three_single_hoh=classic,
        weighted_hoh_tiebreak=classic,
        precheck_veto=classic,
        fixed_seven_day_week=classic,
        prune_evicted_members=classic,
        alliance_events_shape_drift=classic,
    )


__all__ = ["LEGACY_RULES_VERSION", "RULES_VERSION", "SeasonRules", "rules_for_config"]
