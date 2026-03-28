"""Attribute correlation rules and per-archetype anchors.

Rules apply after independent per-attribute sampling inside generate_attributes().
Each rule nudges a target attribute based on the normalised deviation of a source
attribute from its archetype midpoint.

Rules are one-directional. Symmetric relationships are listed twice (A->B and
B->A) so both sides of a pair respond to each other during generation.
"""

from __future__ import annotations

from backend.app.engine.correlations import (
    ArchetypeAnchor,
    BellCurveCorrelation,
    CoinFlipCorrelation,
    CorrelationRule,
    StandardCorrelation,
)
from backend.app.models.attributes import AttributeName

# ---------------------------------------------------------------------------
# Correlation rules
# ---------------------------------------------------------------------------

CORRELATION_RULES: list[CorrelationRule] = [
    # --- Physical cluster (Strength / Endurance / Stamina / Agility) ---
    StandardCorrelation(AttributeName.STRENGTH, AttributeName.ENDURANCE, strength=0.65),
    StandardCorrelation(AttributeName.STRENGTH, AttributeName.STAMINA, strength=0.55),
    StandardCorrelation(AttributeName.STRENGTH, AttributeName.AGILITY, strength=0.35),
    StandardCorrelation(AttributeName.ENDURANCE, AttributeName.STRENGTH, strength=0.65),
    StandardCorrelation(AttributeName.ENDURANCE, AttributeName.STAMINA, strength=0.70),
    StandardCorrelation(AttributeName.STAMINA, AttributeName.ENDURANCE, strength=0.70),
    StandardCorrelation(AttributeName.AGILITY, AttributeName.STAMINA, strength=0.40),

    # --- Mental cluster (Intelligence / Memory / Creativity / Focus) ---
    StandardCorrelation(AttributeName.INTELLIGENCE, AttributeName.MEMORY, strength=0.65),
    StandardCorrelation(AttributeName.INTELLIGENCE, AttributeName.CREATIVITY, strength=0.45),
    StandardCorrelation(AttributeName.INTELLIGENCE, AttributeName.FOCUS, strength=0.35),
    StandardCorrelation(AttributeName.MEMORY, AttributeName.INTELLIGENCE, strength=0.65),
    StandardCorrelation(AttributeName.MEMORY, AttributeName.FOCUS, strength=0.45),
    StandardCorrelation(AttributeName.FOCUS, AttributeName.MEMORY, strength=0.45),

    # --- Social cluster (Charisma / Persuasion / Empathy / Loyalty) ---
    StandardCorrelation(AttributeName.CHARISMA, AttributeName.PERSUASION, strength=0.65),
    StandardCorrelation(AttributeName.CHARISMA, AttributeName.EMPATHY, strength=0.45),
    StandardCorrelation(AttributeName.PERSUASION, AttributeName.CHARISMA, strength=0.65),
    StandardCorrelation(AttributeName.EMPATHY, AttributeName.LOYALTY, strength=0.50),
    StandardCorrelation(AttributeName.LOYALTY, AttributeName.EMPATHY, strength=0.50),

    # --- Strategic cluster (Game Awareness / Perceptiveness / Adaptability) ---
    # BellCurve: genius-level intelligence strongly predicts game awareness;
    # average intelligence barely moves it.
    BellCurveCorrelation(
        AttributeName.INTELLIGENCE,
        AttributeName.GAME_AWARENESS,
        strength=0.55,
        peak_deviation=0.60,
        zero_cross_deviation=0.85,
    ),
    BellCurveCorrelation(
        AttributeName.GAME_AWARENESS,
        AttributeName.INTELLIGENCE,
        strength=0.40,
        peak_deviation=0.60,
        zero_cross_deviation=0.85,
    ),
    StandardCorrelation(AttributeName.GAME_AWARENESS, AttributeName.PERCEPTIVENESS, strength=0.55),
    StandardCorrelation(AttributeName.PERCEPTIVENESS, AttributeName.GAME_AWARENESS, strength=0.55),
    StandardCorrelation(AttributeName.PERCEPTIVENESS, AttributeName.EMPATHY, strength=0.35),
    StandardCorrelation(AttributeName.ADAPTABILITY, AttributeName.RISK_TOLERANCE, strength=0.35),

    # --- Cross-cluster negative correlations ---
    # Slight "dumb jock" effect: very high physical investment comes at a small
    # mental cost, but not enough to make comp beasts stupid.
    StandardCorrelation(AttributeName.STRENGTH, AttributeName.INTELLIGENCE, strength=-0.20),
    # Empathy and deceptiveness actively undermine each other.
    StandardCorrelation(AttributeName.EMPATHY, AttributeName.DECEPTIVENESS, strength=-0.50),
    StandardCorrelation(AttributeName.DECEPTIVENESS, AttributeName.EMPATHY, strength=-0.50),
    # Loyalty and deceptiveness are near-incompatible traits.
    StandardCorrelation(AttributeName.LOYALTY, AttributeName.DECEPTIVENESS, strength=-0.45),
    StandardCorrelation(AttributeName.DECEPTIVENESS, AttributeName.LOYALTY, strength=-0.45),
    # Very composed people tend to avoid unnecessary risks.
    StandardCorrelation(AttributeName.COMPOSURE, AttributeName.RISK_TOLERANCE, strength=-0.25),

    # --- Rare talent combinations (CoinFlip) ---
    # Occasionally a physically dominant player also has iron composure.
    CoinFlipCorrelation(
        source=AttributeName.STRENGTH,
        target=AttributeName.COMPOSURE,
        threshold=0.70,
        bonus=10.0,
        probability=0.25,
    ),
    # Occasionally a highly intelligent player is also a skilled deceiver.
    CoinFlipCorrelation(
        source=AttributeName.INTELLIGENCE,
        target=AttributeName.DECEPTIVENESS,
        threshold=0.60,
        bonus=8.0,
        probability=0.30,
    ),
]

# ---------------------------------------------------------------------------
# Archetype anchors
# Scales all correlation nudge magnitudes for houseguests of that archetype.
# Higher = more internally consistent stats within their specialty cluster.
# Lower = more statistical chaos (traits do not reinforce each other as much).
# ---------------------------------------------------------------------------

ARCHETYPE_ANCHORS: dict[str, ArchetypeAnchor] = {
    "COMP_BEAST":       ArchetypeAnchor(correlation_scale=1.45),
    "MANIPULATOR":      ArchetypeAnchor(correlation_scale=1.35),
    "STRATEGIST":       ArchetypeAnchor(correlation_scale=1.35),
    "SOCIAL_BUTTERFLY": ArchetypeAnchor(correlation_scale=1.25),
    "VILLAIN":          ArchetypeAnchor(correlation_scale=1.30),
    "SHOWMANCE":        ArchetypeAnchor(correlation_scale=1.10),
    "UNDERDOG":         ArchetypeAnchor(correlation_scale=1.10),
    "FLOATER":          ArchetypeAnchor(correlation_scale=0.80),
    "WILDCARD":         ArchetypeAnchor(correlation_scale=0.25),  # maximally chaotic
}

__all__ = ["ARCHETYPE_ANCHORS", "CORRELATION_RULES"]
