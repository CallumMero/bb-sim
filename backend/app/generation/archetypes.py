"""Descriptive labels for completed profiles. No gameplay or randomness lives here."""

from collections.abc import Mapping

from backend.app.models.attributes import AttributeName as A

# Presentation weights total ten absolute points per label. Positive weights reward
# above-average traits, negative weights reward below-average traits. Rank by the
# weighted sum of deviations from 50, breaking ties alphabetically by label ID.
ARCHETYPES: dict[str, dict[A, int]] = {
    "COMP_BEAST": {A.STRENGTH: 3, A.ENDURANCE: 3, A.AGILITY: 2, A.STAMINA: 2},
    "MANIPULATOR": {A.DECEPTIVENESS: 3, A.PERSUASION: 3, A.GAME_AWARENESS: 2, A.PERCEPTIVENESS: 2},
    "FLOATER": {A.ADAPTABILITY: 4, A.COMPOSURE: 2, A.CHARISMA: 2, A.RISK_TOLERANCE: -2},
    "STRATEGIST": {A.GAME_AWARENESS: 3, A.INTELLIGENCE: 3, A.MEMORY: 1, A.FOCUS: 1, A.PERCEPTIVENESS: 2},
    "SOCIAL_BUTTERFLY": {A.CHARISMA: 4, A.PERSUASION: 3, A.EMPATHY: 3},
    "WILDCARD": {A.RISK_TOLERANCE: 4, A.CREATIVITY: 3, A.COMPOSURE: -3},
    "SHOWMANCE": {A.EMPATHY: 4, A.LOYALTY: 3, A.CHARISMA: 3},
    "UNDERDOG": {A.ADAPTABILITY: 3, A.COMPOSURE: 3, A.LOYALTY: 2, A.STRENGTH: -1, A.ENDURANCE: -1},
    "VILLAIN": {A.DECEPTIVENESS: 3, A.RISK_TOLERANCE: 3, A.LOYALTY: -2, A.EMPATHY: -2},
}


def classify(scores: Mapping[A, float]) -> tuple[str, str]:
    """Rank all nine labels using a complete, final set of scores."""
    if len(scores) != len(A) or any(name not in scores for name in A):
        raise ValueError("Classification requires all 18 attributes.")
    compatibility = {
        label: sum(weight * (scores[name] - 50) for name, weight in weights.items())
        for label, weights in ARCHETYPES.items()
    }
    ranked = sorted(compatibility, key=lambda label: (-compatibility[label], label))
    return ranked[0], ranked[1]


def secondary_label(scores: Mapping[A, float], primary: str) -> str:
    """Keep the saved primary and take the best other label, including for veterans."""
    first, second = classify(scores)
    return second if first == primary.strip().upper() else first
