"""Archetype definitions and selection helpers."""

from __future__ import annotations

from dataclasses import dataclass
import random

from backend.app.models.attributes import AttributeName

AttributeRange = tuple[int, int]
AttributeRanges = dict[AttributeName, AttributeRange]

MIN_ATTRIBUTE_VALUE = 1
MAX_ATTRIBUTE_VALUE = 100


@dataclass(frozen=True)
class ArchetypeDefinition:
    """Configuration for one houseguest archetype."""

    name: str
    attribute_ranges: AttributeRanges
    selection_weight: float = 1.0


_BASELINE_RANGES: AttributeRanges = {
    attribute_name: (40, 60) for attribute_name in AttributeName
}


def _build_ranges(overrides: AttributeRanges) -> AttributeRanges:
    """Return complete archetype ranges by applying overrides on baseline."""
    ranges: AttributeRanges = dict(_BASELINE_RANGES)
    ranges.update(overrides)

    for attribute_name, (minimum_value, maximum_value) in ranges.items():
        if minimum_value < MIN_ATTRIBUTE_VALUE or maximum_value > MAX_ATTRIBUTE_VALUE:
            raise ValueError(
                f"Invalid range for {attribute_name.value}: {(minimum_value, maximum_value)}"
            )
        if minimum_value > maximum_value:
            raise ValueError(
                f"Invalid range ordering for {attribute_name.value}: {(minimum_value, maximum_value)}"
            )

    return ranges


ARCHETYPES: dict[str, ArchetypeDefinition] = {
    "COMP_BEAST": ArchetypeDefinition(
        name="COMP_BEAST",
        selection_weight=1.0,
        attribute_ranges=_build_ranges(
            {
                AttributeName.STRENGTH: (75, 95),
                AttributeName.ENDURANCE: (70, 90),
                AttributeName.AGILITY: (68, 90),
                AttributeName.STAMINA: (70, 92),
                AttributeName.INTELLIGENCE: (35, 60),
                AttributeName.MEMORY: (35, 60),
                AttributeName.CREATIVITY: (30, 55),
                AttributeName.FOCUS: (55, 80),
                AttributeName.CHARISMA: (35, 60),
                AttributeName.PERSUASION: (30, 55),
                AttributeName.DECEPTIVENESS: (30, 60),
                AttributeName.PERCEPTIVENESS: (45, 70),
                AttributeName.EMPATHY: (30, 55),
                AttributeName.GAME_AWARENESS: (45, 75),
                AttributeName.ADAPTABILITY: (45, 75),
                AttributeName.RISK_TOLERANCE: (55, 80),
                AttributeName.LOYALTY: (35, 70),
                AttributeName.COMPOSURE: (55, 85),
            }
        ),
    ),
    "MANIPULATOR": ArchetypeDefinition(
        name="MANIPULATOR",
        selection_weight=1.0,
        attribute_ranges=_build_ranges(
            {
                AttributeName.STRENGTH: (30, 55),
                AttributeName.ENDURANCE: (30, 60),
                AttributeName.AGILITY: (35, 65),
                AttributeName.STAMINA: (35, 65),
                AttributeName.INTELLIGENCE: (65, 90),
                AttributeName.MEMORY: (60, 88),
                AttributeName.CREATIVITY: (60, 85),
                AttributeName.FOCUS: (58, 86),
                AttributeName.CHARISMA: (65, 92),
                AttributeName.PERSUASION: (72, 96),
                AttributeName.DECEPTIVENESS: (78, 98),
                AttributeName.PERCEPTIVENESS: (60, 85),
                AttributeName.EMPATHY: (20, 50),
                AttributeName.GAME_AWARENESS: (70, 95),
                AttributeName.ADAPTABILITY: (55, 85),
                AttributeName.RISK_TOLERANCE: (55, 85),
                AttributeName.LOYALTY: (15, 45),
                AttributeName.COMPOSURE: (60, 90),
            }
        ),
    ),
    "FLOATER": ArchetypeDefinition(
        name="FLOATER",
        selection_weight=1.0,
        attribute_ranges=_build_ranges(
            {
                AttributeName.STRENGTH: (30, 60),
                AttributeName.ENDURANCE: (30, 60),
                AttributeName.AGILITY: (35, 65),
                AttributeName.STAMINA: (35, 65),
                AttributeName.INTELLIGENCE: (45, 75),
                AttributeName.MEMORY: (45, 75),
                AttributeName.CREATIVITY: (45, 75),
                AttributeName.FOCUS: (45, 72),
                AttributeName.CHARISMA: (55, 80),
                AttributeName.PERSUASION: (50, 78),
                AttributeName.DECEPTIVENESS: (45, 75),
                AttributeName.PERCEPTIVENESS: (50, 78),
                AttributeName.EMPATHY: (55, 82),
                AttributeName.GAME_AWARENESS: (45, 75),
                AttributeName.ADAPTABILITY: (60, 88),
                AttributeName.RISK_TOLERANCE: (35, 65),
                AttributeName.LOYALTY: (50, 78),
                AttributeName.COMPOSURE: (50, 80),
            }
        ),
    ),
    "STRATEGIST": ArchetypeDefinition(
        name="STRATEGIST",
        selection_weight=1.0,
        attribute_ranges=_build_ranges(
            {
                AttributeName.STRENGTH: (30, 58),
                AttributeName.ENDURANCE: (30, 58),
                AttributeName.AGILITY: (35, 62),
                AttributeName.STAMINA: (35, 62),
                AttributeName.INTELLIGENCE: (72, 96),
                AttributeName.MEMORY: (68, 92),
                AttributeName.CREATIVITY: (60, 88),
                AttributeName.FOCUS: (68, 93),
                AttributeName.CHARISMA: (45, 75),
                AttributeName.PERSUASION: (55, 82),
                AttributeName.DECEPTIVENESS: (50, 82),
                AttributeName.PERCEPTIVENESS: (62, 90),
                AttributeName.EMPATHY: (45, 75),
                AttributeName.GAME_AWARENESS: (78, 98),
                AttributeName.ADAPTABILITY: (58, 88),
                AttributeName.RISK_TOLERANCE: (40, 70),
                AttributeName.LOYALTY: (40, 72),
                AttributeName.COMPOSURE: (60, 88),
            }
        ),
    ),
    "SOCIAL_BUTTERFLY": ArchetypeDefinition(
        name="SOCIAL_BUTTERFLY",
        selection_weight=1.0,
        attribute_ranges=_build_ranges(
            {
                AttributeName.STRENGTH: (30, 60),
                AttributeName.ENDURANCE: (30, 62),
                AttributeName.AGILITY: (35, 65),
                AttributeName.STAMINA: (35, 68),
                AttributeName.INTELLIGENCE: (45, 75),
                AttributeName.MEMORY: (45, 75),
                AttributeName.CREATIVITY: (55, 85),
                AttributeName.FOCUS: (45, 75),
                AttributeName.CHARISMA: (75, 98),
                AttributeName.PERSUASION: (72, 96),
                AttributeName.DECEPTIVENESS: (45, 78),
                AttributeName.PERCEPTIVENESS: (60, 90),
                AttributeName.EMPATHY: (72, 98),
                AttributeName.GAME_AWARENESS: (55, 82),
                AttributeName.ADAPTABILITY: (62, 90),
                AttributeName.RISK_TOLERANCE: (35, 65),
                AttributeName.LOYALTY: (45, 78),
                AttributeName.COMPOSURE: (50, 80),
            }
        ),
    ),
    "WILDCARD": ArchetypeDefinition(
        name="WILDCARD",
        selection_weight=1.0,
        attribute_ranges=_build_ranges(
            {
                AttributeName.STRENGTH: (25, 88),
                AttributeName.ENDURANCE: (25, 88),
                AttributeName.AGILITY: (25, 88),
                AttributeName.STAMINA: (25, 88),
                AttributeName.INTELLIGENCE: (25, 90),
                AttributeName.MEMORY: (25, 90),
                AttributeName.CREATIVITY: (40, 95),
                AttributeName.FOCUS: (20, 85),
                AttributeName.CHARISMA: (30, 95),
                AttributeName.PERSUASION: (25, 90),
                AttributeName.DECEPTIVENESS: (20, 95),
                AttributeName.PERCEPTIVENESS: (25, 90),
                AttributeName.EMPATHY: (20, 90),
                AttributeName.GAME_AWARENESS: (25, 92),
                AttributeName.ADAPTABILITY: (35, 95),
                AttributeName.RISK_TOLERANCE: (45, 98),
                AttributeName.LOYALTY: (10, 85),
                AttributeName.COMPOSURE: (15, 90),
            }
        ),
    ),
    "SHOWMANCE": ArchetypeDefinition(
        name="SHOWMANCE",
        selection_weight=0.8,
        attribute_ranges=_build_ranges(
            {
                AttributeName.STRENGTH: (35, 70),
                AttributeName.ENDURANCE: (35, 70),
                AttributeName.AGILITY: (35, 72),
                AttributeName.STAMINA: (35, 72),
                AttributeName.INTELLIGENCE: (40, 75),
                AttributeName.MEMORY: (40, 75),
                AttributeName.CREATIVITY: (50, 82),
                AttributeName.FOCUS: (35, 70),
                AttributeName.CHARISMA: (65, 95),
                AttributeName.PERSUASION: (60, 90),
                AttributeName.DECEPTIVENESS: (35, 72),
                AttributeName.PERCEPTIVENESS: (50, 82),
                AttributeName.EMPATHY: (75, 98),
                AttributeName.GAME_AWARENESS: (35, 70),
                AttributeName.ADAPTABILITY: (55, 88),
                AttributeName.RISK_TOLERANCE: (30, 65),
                AttributeName.LOYALTY: (60, 92),
                AttributeName.COMPOSURE: (45, 78),
            }
        ),
    ),
    "UNDERDOG": ArchetypeDefinition(
        name="UNDERDOG",
        selection_weight=0.9,
        attribute_ranges=_build_ranges(
            {
                AttributeName.STRENGTH: (25, 55),
                AttributeName.ENDURANCE: (25, 55),
                AttributeName.AGILITY: (25, 58),
                AttributeName.STAMINA: (25, 58),
                AttributeName.INTELLIGENCE: (45, 75),
                AttributeName.MEMORY: (45, 75),
                AttributeName.CREATIVITY: (45, 78),
                AttributeName.FOCUS: (45, 78),
                AttributeName.CHARISMA: (45, 78),
                AttributeName.PERSUASION: (45, 78),
                AttributeName.DECEPTIVENESS: (35, 68),
                AttributeName.PERCEPTIVENESS: (50, 82),
                AttributeName.EMPATHY: (55, 88),
                AttributeName.GAME_AWARENESS: (50, 82),
                AttributeName.ADAPTABILITY: (75, 98),
                AttributeName.RISK_TOLERANCE: (35, 70),
                AttributeName.LOYALTY: (55, 88),
                AttributeName.COMPOSURE: (72, 96),
            }
        ),
    ),
    "VILLAIN": ArchetypeDefinition(
        name="VILLAIN",
        selection_weight=0.8,
        attribute_ranges=_build_ranges(
            {
                AttributeName.STRENGTH: (40, 75),
                AttributeName.ENDURANCE: (40, 75),
                AttributeName.AGILITY: (40, 78),
                AttributeName.STAMINA: (40, 78),
                AttributeName.INTELLIGENCE: (60, 90),
                AttributeName.MEMORY: (58, 88),
                AttributeName.CREATIVITY: (55, 90),
                AttributeName.FOCUS: (55, 88),
                AttributeName.CHARISMA: (55, 90),
                AttributeName.PERSUASION: (60, 92),
                AttributeName.DECEPTIVENESS: (78, 98),
                AttributeName.PERCEPTIVENESS: (55, 88),
                AttributeName.EMPATHY: (10, 40),
                AttributeName.GAME_AWARENESS: (62, 92),
                AttributeName.ADAPTABILITY: (50, 85),
                AttributeName.RISK_TOLERANCE: (75, 98),
                AttributeName.LOYALTY: (10, 40),
                AttributeName.COMPOSURE: (45, 82),
            }
        ),
    ),
}


def get_archetype(name: str) -> ArchetypeDefinition:
    """Return an archetype definition by name."""
    normalized_name = name.strip().upper()
    if normalized_name not in ARCHETYPES:
        valid_names = ", ".join(sorted(ARCHETYPES.keys()))
        raise KeyError(f"Unknown archetype '{name}'. Valid archetypes: {valid_names}")
    return ARCHETYPES[normalized_name]


def get_random_archetype(
    rng: random.Random | None = None, allowed_names: list[str] | None = None
) -> ArchetypeDefinition:
    """Return a weighted random archetype definition."""
    random_generator = rng or random.Random()
    names = allowed_names or list(ARCHETYPES.keys())
    definitions = [get_archetype(name) for name in names]
    weights = [definition.selection_weight for definition in definitions]
    return random_generator.choices(definitions, weights=weights, k=1)[0]


# Compare the pattern of deviations from 50. Normalising each template
# avoids favouring profiles whose midpoints happen to be close to average.
def _label_weights(profile: ArchetypeDefinition) -> dict[AttributeName, float]:
    direction = {stat: (low + high) / 2 - 50 for stat, (low, high) in profile.attribute_ranges.items()}
    length = sum(value**2 for value in direction.values()) ** 0.5
    return {stat: value / length for stat, value in direction.items()}


_LABEL_WEIGHTS = {name: _label_weights(profile) for name, profile in ARCHETYPES.items()}


def rank_labels(scores: dict[AttributeName, int]) -> list[str]:
    """Rank by projection onto each profile direction, then alphabetically."""
    def alignment(name: str) -> tuple[float, str]:
        total = sum(weight * (scores[stat] - 50) for stat, weight in _LABEL_WEIGHTS[name].items())
        return -total, name

    return sorted(_LABEL_WEIGHTS, key=alignment)
