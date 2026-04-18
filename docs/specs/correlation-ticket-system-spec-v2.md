# Big Brother Simulation — Attribute Correlation & Ticket System Specification

**Version 2.0 | March 2026**

*This document defines the mathematical systems for attribute generation (correlations) and all probability resolution (ticket system). It is a companion to the Development Roadmap and Implementation Game Plan.*

*Version 2.0 changes: Fixed blended competition scaling, replaced additive/subtractive nominations with multiplier system, smoothed bell-curve thresholds, added character-driven coin-flip weighting, normalized campaign formulas, capped hinky vote stacking, added alliance age scaling, added pawn nomination logic, added tiebreaker rules, added second-pass fixes for edge cases and missing mechanics.*

---

## Table of Contents

1. Attribute Correlation System
2. Correlation Type Definitions
3. Full Correlation Matrix
4. Attribute Generation Pipeline
5. The Ticket System (Universal Probability Model)
6. Competition Ticket Calculation
7. Nomination Ticket Calculation
8. Voting Ticket Calculation
9. Veto Decision Ticket Calculation
10. Lobbying & Campaign Mechanics
11. Threat Heat System
12. Alliance Integrity & Dynamic Fracturing
13. Personality Drift Over Time
14. Jury Perception Evolution
15. Tiebreaker Rules
16. Edge Cases & Safety Valves
17. Ticket System Constants & Tuning Guide

---

## 1. Attribute Correlation System

### 1.1 The Problem with Independent Generation

If each of the 18 attributes is generated independently within an archetype's range, the system produces unrealistic houseguests — physically strong people with zero stamina, deeply empathetic master manipulators with no internal tension, brainiacs who are also Olympic athletes. While exceptions should exist, they should be rare and intentional, not the default.

### 1.2 The Solution: Correlated Generation

When generating a houseguest's attributes, certain stats influence others. The system generates "anchor" stats first (the primary stats for the houseguest's archetype), then uses those values to pull related stats in a direction — positive, negative, or determined by a per-houseguest coin flip.

### 1.3 Attribute Scale Reference

All 18 attributes use a **1 to 100** integer scale. This is universal across the entire simulation — competitions, nominations, votes, relationships, and all probability calculations operate on this scale.

**What the scale means:**
- **1–15:** Severely below average. A genuine weakness that will be exploited.
- **16–35:** Below average. Noticeable disadvantage but not crippling.
- **36–50:** Average. Unremarkable — blends into the middle of most casts.
- **51–65:** Above average. Competent, gives a noticeable edge in relevant contexts.
- **66–80:** Strong. Clearly talented. Will perform well consistently.
- **81–90:** Elite. Among the best in any given cast. Dominant in their area.
- **91–100:** Exceptional. Rare, generational-level ability. These values should be uncommon even among specialized archetypes.

**Hard boundaries:** No attribute can ever drop below 1 or exceed 100, regardless of modifiers, age decline, or correlation pulls. All calculations clamp to this range as a final step.

### 1.4 Key Design Principle: Correlation Ranges

No correlation is a fixed value. Every correlation has a **range of intensity** that is itself randomized per houseguest. A "strong positive" correlation between Charisma and Persuasion might manifest as a very strong pull for one houseguest and a moderate pull for another. This ensures variety even within the same archetype.

---

## 2. Correlation Type Definitions

The system uses three distinct correlation types. Each behaves differently during attribute generation.

### Type 1: Standard Correlation

A linear pull in one direction (positive or negative) with a randomized intensity.

**How it works:**
- When the anchor stat is generated, the correlated stat is pulled toward a value proportional to the anchor.
- The pull intensity is randomized within a defined range (e.g., 0.4 to 0.8 for a "strong positive").
- The correlated stat's final value = its independent roll adjusted by (anchor_deviation × pull_intensity), where anchor_deviation is how far the anchor is above or below the midpoint (50).

**Example:** Charisma (anchor) = 85 (high). Persuasion has a strong positive correlation (intensity range 0.4–0.8). System rolls intensity = 0.6. Charisma is 35 points above midpoint (50). Persuasion pull = 35 × 0.6 = +21. Persuasion's independent roll of 55 becomes 76.

**Intensity Ranges:**
- Strong positive: 0.4 to 0.8
- Moderate positive: 0.2 to 0.5
- Weak positive: 0.05 to 0.2
- Weak negative: -0.05 to -0.2
- Moderate negative: -0.2 to -0.5
- Strong negative: -0.4 to -0.8
- No connection: 0 (no pull applied)

### Type 2: Bell-Curve Correlation (Smooth Transition)

Positive correlation that weakens as the anchor approaches a peak zone, then smoothly inverts into negative territory at extreme values. This models situations where moderate-to-high values in one stat help another, but extreme values hurt it.

**How it works (smooth curve, NOT a hard threshold):**
- The correlation uses a parabolic function centered on the peak zone.
- Below the peak zone: positive pull that strengthens as the anchor increases.
- Within the peak zone: maximum positive pull (the sweet spot).
- Above the peak zone: the pull weakens, passes through zero, then becomes increasingly negative.
- The transition is gradual — there is no cliff edge where the correlation suddenly flips.

**Mathematical model:**

```
peak_center = 78 (configurable per pairing)
peak_width = 10 (how wide the "sweet spot" is)

if anchor <= peak_center:
    # Positive region: pull increases linearly toward peak
    pull_factor = (anchor - 50) / (peak_center - 50)  # 0 at midpoint, 1 at peak
    pull = pull_factor * max_positive_intensity
elif anchor <= peak_center + peak_width:
    # Transition zone: pull smoothly decreases from max positive to zero
    transition_progress = (anchor - peak_center) / peak_width  # 0 at peak, 1 at edge
    pull = max_positive_intensity * (1 - transition_progress)
else:
    # Inversion zone: pull becomes negative, increasing with distance past the transition edge
    overshoot = anchor - (peak_center + peak_width)
    pull = -overshoot * inversion_rate
```

**Key detail:** The transition zone smoothly reduces the pull from max_positive_intensity down to exactly zero at the boundary (peak_center + peak_width). The inversion zone then takes over from zero and grows increasingly negative. There is no overlap or double-counting — the pull at the boundary between zones is exactly zero in both formulas, ensuring a seamless handoff.

**Example:** Strength → Endurance. Peak center = 78, peak width = 10.
- Strength = 60: Moderate positive pull on Endurance (rising athlete).
- Strength = 78: Maximum positive pull (peak athlete, excellent endurance).
- Strength = 83: Weakening positive pull (transitioning toward bulk).
- Strength = 88: Near zero pull (the inflection point).
- Strength = 93: Moderate negative pull (heavy muscle mass, reduced cardio).
- Strength = 98: Strong negative pull (extreme bodybuilder, poor sustained endurance).

**Parameters per pairing:**
- peak_center: The anchor value with maximum positive correlation (e.g., 78)
- peak_width: How wide the sweet spot is before inversion begins (e.g., 10)
- max_positive_intensity: The strongest positive pull at the peak (e.g., 0.5, randomized within a range of 0.3–0.7)
- inversion_rate: How quickly the negative pull grows above the peak zone (e.g., 0.04 per point)

### Type 3: Coin-Flip Correlation (Character-Driven)

The system determines the direction of the correlation per houseguest based on other already-generated attributes, then applies it with significant intensity. This creates distinct personality subtypes that feel character-driven rather than arbitrary.

**How it works:**
- When generating the correlated stat, check other already-generated attributes to weight the coin flip.
- The weighted coin determines the direction (positive or negative).
- Whichever direction wins, apply a strong pull in that direction.
- This creates two distinct "subtypes" within the same archetype, with the subtype feeling consistent with the rest of the character's profile.

**Example: Empathy → Deceptiveness.**

Base coin: 50/50. But modified by already-generated stats:
- If Intelligence > 65: Shift +15% toward positive direction (dark empath — smart enough to weaponize empathy). New odds: 65/35 positive.
- If Loyalty > 70: Shift +20% toward negative direction (honest empath — loyal people don't use empathy to deceive). New odds: 45/55 if only Loyalty applies, or 45/55 net if both apply.
- If Game Awareness > 60: Shift +10% toward positive (strategically savvy).
- Final probability is clamped to 20%/80% at the extremes (never fully deterministic).

Coin flip result:
- Positive (dark empath): High Empathy moderately increases Deceptiveness. Intensity range: 0.3 to 0.6.
- Negative (honest empath): High Empathy strongly decreases Deceptiveness. Intensity range: -0.4 to -0.8.

**Example: Intelligence → Physical Stats.**

Base coin: 50% no impact / 50% negative. Modified by:
- If archetype is Comp Beast or Wildcard: Shift +25% toward "no impact" (athletic smart person more likely).
- If age < 28: Shift +10% toward "no impact" (young, more likely to be physically active).
- If archetype is Strategist and age > 35: Shift +20% toward "negative" (older intellectual, less physical).

Coin flip result:
- No impact: Intelligence has zero correlation with physical stats.
- Negative: High Intelligence applies a moderate negative pull on physical stats. Intensity range: -0.2 to -0.4.

---

## 3. Full Correlation Matrix

Below is every significant attribute pairing and its correlation type. Pairings not listed have no meaningful correlation (no pull applied).

### Physical Cluster

| Anchor | Target | Type | Parameters | Notes |
|--------|--------|------|------------|-------|
| Strength | Endurance | Bell-Curve | Peak 78, width 10, max positive 0.3–0.7, inversion rate 0.04 | Bodybuilder vs athlete |
| Strength | Agility | Bell-Curve | Peak 75, width 8, max positive 0.3–0.6, inversion rate 0.05 | Heavy muscle reduces agility faster |
| Strength | Stamina | Standard | Strong positive (0.4–0.8) | Strong people recover well |
| Endurance | Stamina | Standard | Strong positive (0.5–0.8) | Closely linked traits |
| Endurance | Agility | Standard | Moderate positive (0.2–0.5) | Cardio fitness helps coordination |
| Agility | Stamina | Standard | Moderate positive (0.2–0.4) | Related but distinct |

### Mental Cluster

| Anchor | Target | Type | Parameters | Notes |
|--------|--------|------|------------|-------|
| Intelligence | Memory | Standard | Strong positive (0.4–0.7) | Smart people tend to remember well |
| Intelligence | Focus | Standard | Moderate positive (0.2–0.5) | Helps but not guaranteed |
| Intelligence | Creativity | Standard | Weak positive (0.05–0.2) | Loosely connected |
| Memory | Focus | Standard | Moderate positive (0.2–0.4) | Recall requires concentration |

### Social-Emotional Cluster

| Anchor | Target | Type | Parameters | Notes |
|--------|--------|------|------------|-------|
| Charisma | Persuasion | Standard | Strong positive (0.4–0.8) | Usually connected, range ensures variety |
| Charisma | Empathy | Standard | Moderate positive (0.2–0.5) | Likable people often care |
| Empathy | Loyalty | Standard | Moderate positive (0.3–0.6) | Caring people tend to be loyal |
| Persuasion | Deceptiveness | Standard | Moderate positive (0.2–0.5) | Persuasive people can often lie well |

### Strategic Cluster

| Anchor | Target | Type | Parameters | Notes |
|--------|--------|------|------------|-------|
| Game Awareness | Risk Tolerance | Standard | Moderate negative (-0.2 to -0.5) | Strategic players are cautious |
| Game Awareness | Adaptability | Standard | Moderate positive (0.2–0.5) | Good readers of the game can pivot |
| Deceptiveness | Composure | Standard | Moderate positive (0.2–0.5) | Liars need a poker face |

### Cross-Cluster Correlations

| Anchor | Target | Type | Parameters | Notes |
|--------|--------|------|------------|-------|
| Empathy | Deceptiveness | Coin-Flip | Base 50/50, modified by Intelligence (+15% pos), Loyalty (+20% neg), Game Awareness (+10% pos) | Dark empath vs honest empath |
| Intelligence | Physical (all 4) | Coin-Flip | Base 50/50, modified by archetype (Comp Beast +25% no-impact), age (<28 +10% no-impact, >35 Strategist +20% neg) | Smart athlete vs bookworm |
| Intelligence | Game Awareness | Standard | Moderate positive (0.2–0.5) | Helps but isn't the same skill |
| Intelligence | Composure | None | No connection | Smart people can crumble too |
| Perceptiveness | Intelligence | Standard | Strong positive (0.4–0.7) | Reading people requires analytical skill |
| Perceptiveness | Empathy | Standard | Weak-to-moderate positive (0.1–0.3) | Perceptive people are attuned to emotional states |
| Perceptiveness | Focus | Standard | Moderate positive (0.2–0.5) | Observation requires concentration |
| Creativity | Adaptability | None | No connection | Different skills |
| Loyalty | Risk Tolerance | None | No connection | Independent traits |

---

## 4. Attribute Generation Pipeline

When generating a houseguest, follow this sequence:

### Step 1: Select Archetype
Choose the archetype (Comp Beast, Manipulator, Floater, etc.). This defines the base range (min, max) for each attribute.

### Step 2: Generate Anchor Stats
Each archetype has 3–4 "anchor" stats — the stats most central to that archetype's identity. Generate these first using a normal distribution within the archetype's range.

**Normal Distribution Parameters:**

All attribute generation (anchor and non-anchor) uses a normal (Gaussian) distribution with:
- **Mean:** The midpoint of the archetype's range for that stat. E.g., range 75–95 → mean = 85.
- **Standard deviation:** 50% of the range span. E.g., range 75–95 → span = 20 → SD = 10.

This produces a population-level distribution where:
- ~53% of all generated stats land in the broad middle zone (35–65 on the 1–100 scale)
- ~6% of all stats fall in the extreme zones (1–15 or 91–100)
- Anchor stats on specialized archetypes regularly reach 85–95+ (their range supports it)
- Non-anchor stats occasionally produce genuine surprises (a Comp Beast with 15 Intelligence)
- The spread is wide enough for meaningful variety but archetypes still feel distinct

**Why 50% of range?** Lower standard deviations (20–30%) produce houseguests that are too predictable — every Comp Beast looks the same. Higher deviations (60%+) produce too many outliers that undermine the archetype identity. 50% is the sweet spot where archetypes are recognizable but every individual within an archetype has unique strengths and weaknesses.

**After the normal distribution roll, values are clamped to 1–100.** Values that roll below 1 or above 100 are brought to the boundary. This clamping is rare at 50% SD but does occur, which naturally creates a small concentration of values at the extreme edges — realistic for "this person has maxed-out natural talent" or "this person has a genuine deficit."

**Anchor stats by archetype:**
- Comp Beast: Strength, Endurance, Agility
- Manipulator: Deceptiveness, Persuasion, Game Awareness
- Floater: Adaptability, Composure (all others are moderate anchors)
- Strategist: Intelligence, Game Awareness, Perceptiveness
- Social Butterfly: Charisma, Empathy, Persuasion
- Wildcard: Risk Tolerance, Creativity, (low) Composure

### Step 3: Apply Correlations (Order Matters)

For each non-anchor stat, check the correlation matrix for any relationship with already-generated stats. Process correlations in this order to ensure character-driven coin flips have access to the stats they need:

1. **First pass — Standard and Bell-Curve correlations** from anchor stats to remaining stats within the same cluster. (Physical anchors pull other physical stats, etc.)
2. **Second pass — Cross-cluster Standard correlations.** (Intelligence → Game Awareness, Perceptiveness → Intelligence, etc.)
3. **Third pass — Coin-Flip correlations.** These come last because they reference other already-generated stats to weight their coin. (Empathy → Deceptiveness checks Intelligence and Loyalty, which should already be generated.)

For each correlation:
1. Determine the correlation type (Standard, Bell-Curve, or Coin-Flip).
2. For Standard: Roll the intensity within the defined range.
3. For Bell-Curve: Calculate the pull using the smooth parabolic function.
4. For Coin-Flip: Weight the coin using already-generated stats, flip, then apply intensity.
5. Calculate the pull: varies by type (see Section 2).
6. Generate the stat's independent value within its archetype range.
7. Apply the pull: `final_value = independent_value + pull`.
8. Clamp to 1–100.

**If multiple correlations target the same stat:** Use the strongest pull (by absolute value), not the average. This prevents multiple weak pulls from washing each other out, and ensures the dominant relationship is respected.

### Step 4: Apply Demographics Influence (Optional)
Age can have a subtle influence on physical stats at generation time:
- Age 21–25: No modification (peak years)
- Age 26–30: Very slight random reduction on physical stats (0 to -3)
- Age 31–40: Slight reduction on physical stats (-2 to -8), slight boost on Game Awareness/Perceptiveness (+1 to +5)
- Age 41+: Moderate reduction on physical stats (-5 to -15), moderate boost on strategic/social stats (+2 to +8)

### Step 5: Validate and Persist
Clamp all final values to 1–100. Verify that no attribute is exactly 0 (minimum is 1). Persist to database with both base_value (the generated value) and current_value (same as base initially).

---

## 5. The Ticket System (Universal Probability Model)

### IMPLEMENTATION STRUCTURAL NOTE — The Three-File Separation Rule

All ticket system math described in Sections 5–14 must be implemented across three strictly separated file layers. This is a hard rule — violations will create maintenance nightmares when the mechanics are evolved later.

**Layer A — Attribute Definitions** (`models/attributes.py`, `engine/constants.py`, config JSON files): Define WHAT attributes exist, their ranges, their categories, and context weight tables (which attributes apply to which competition type). No math.

**Layer B — Ticket Math** (`engine/probability.py`, `engine/ticket_calculations.py`): Define HOW tickets are calculated from attribute values, HOW multipliers stack, HOW probability distributions are built, and HOW outcomes are rolled. Takes numbers in, returns numbers out. No awareness of what a "competition" or "nomination" is.

**Layer C — Game Events** (`engine/competitions.py`, `engine/nominations.py`, `engine/voting.py`, etc.): Define WHEN and WHY to calculate. Orchestrate game flow, call Layer B for math, record results. Contains NO direct arithmetic on attributes, NO probability formulas, NO multiplier logic.

**The test:** If you see `strength * 0.5 + agility * 0.5` inside `competitions.py`, it's wrong. That formula belongs in `ticket_calculations.py`. `competitions.py` should call `calculate_blended_tickets(attributes, weights)` and receive the result.

This separation ensures that when the ticket math evolves (new modifier types, changed formulas, additional factors), only Layer B files change. The dozens of game event files that call Layer B remain untouched.

### 5.1 Core Concept

Every probability-driven outcome in the simulation uses the same underlying mechanism: the **ticket pool**. Participants receive tickets based on their attributes, relationships, and situational modifiers. More tickets = higher probability of that outcome. The wheel visualization directly represents the ticket distribution.

### 5.2 How It Works

1. **Build the ticket pool:** Calculate each participant's ticket count based on the context (competition, nomination, vote, etc.). The calculation method varies by context (see Sections 6–9) but always produces a positive ticket count per participant.
2. **Apply modifiers:** Situational factors multiply or adjust ticket counts (Have-Not penalty, confidence boost, alliance protection, etc.). Modifiers are applied as multipliers, not raw additions/subtractions, to maintain proportional balance.
3. **Apply minimum floor:** Every participant's tickets are raised to at least `floor_tickets` if they fall below it. Floor tickets = `max(total_tickets × MIN_TICKET_FLOOR_PERCENTAGE, ABSOLUTE_MIN_TICKETS)`.
4. **Calculate probabilities:** Each participant's probability = their tickets ÷ total tickets in the pool. Verify sum = 1.0 (within floating-point tolerance of 1e-9).
5. **Spin the wheel:** Weighted random selection from the distribution using the season's seeded RNG.
6. **Log everything:** Store the full ticket breakdown per participant, final probabilities, the roll value, and the outcome.

### 5.3 Minimum Floor

No participant should ever have 0 tickets. The floor guarantees everyone has at least a slim chance:

- **Proportional floor:** `total_pool_tickets × 0.02` (2% of the pool).
- **Absolute floor:** 3 tickets minimum regardless of pool size.
- **Whichever is higher** is used as the floor for any participant who would otherwise fall below it.
- **Floor redistribution:** When a participant is raised to the floor, the excess tickets are proportionally deducted from participants above the floor. This preserves the total pool size and keeps probabilities summing to 1.0.

### 5.4 Ticket Scale Normalization for Blended Contexts

**CRITICAL:** When multiple attributes contribute tickets to the same context (e.g., a Strength + Agility competition), raw attribute values are NOT summed. Instead, they are combined using a **weighted average** that produces a single score in the 1–100 range.

**Formula for blended tickets:**
```
blended_score = (attribute_1 × weight_1) + (attribute_2 × weight_2) + ... + (attribute_n × weight_n)
where weight_1 + weight_2 + ... + weight_n = 1.0
```

**Why:** If we summed raw values, a Strength + Agility comp would produce tickets in the 2–200 range, while a pure Strength comp produces 1–100. This breaks modifier proportionality (a 10% reduction removes different absolute amounts depending on comp type) and compresses the competitive spread in blended comps (everyone regresses toward the mean because highs and lows cancel out).

**The weighted average keeps all ticket pools on the same 1–100 scale** regardless of how many attributes contribute. Modifiers remain proportionally consistent, and the competitive spread is preserved.

**When attributes are equally important** in a blended comp, they get equal weights (e.g., Obstacle Course: Strength × 0.5 + Agility × 0.5). When one attribute dominates, it gets a higher weight (e.g., Endurance + Mental: Endurance × 0.65 + Intelligence × 0.35).

---

## 6. Competition Ticket Calculation

### 6.1 Base Tickets (Weighted Average Method)

Each competition defines which attributes contribute and their relative weights. The houseguest's blended score = the weighted average of their contributing attributes, producing a value in the 1–100 range. This blended score IS their base ticket count.

**Competition types, contributing attributes, and weights:**

| Competition Type | Attribute Weights | Description |
|-----------------|-------------------|-------------|
| Pure Strength | Strength (1.0) | Raw power contests |
| Pure Endurance | Endurance (1.0) | Wall comps, hanging challenges |
| Pure Mental | Intelligence (0.55) + Memory (0.45) | Trivia, recall, puzzles |
| Obstacle Course | Strength (0.50) + Agility (0.50) | Physical + coordination |
| Precision/Skill | Focus (0.40) + Agility (0.35) + Composure (0.25) | Shooting, stacking, balance |
| Endurance + Mental | Endurance (0.60) + Intelligence (0.40) | "Trivia while hanging from a wall" |
| Physical + Mental | Strength (0.40) + Agility (0.25) + Intelligence (0.35) | Complex physical puzzles |
| Social/Persuasion | Charisma (0.45) + Persuasion (0.55) | Jury-style, vote-based comps |
| Crapshoot/Luck | Flat base (see 6.4) | Dice rolls, coin flips, random draw |
| Full Blend | Strength (0.20) + Endurance (0.20) + Agility (0.15) + Intelligence (0.20) + Focus (0.15) + Composure (0.10) | Decathlon-style multi-stage |

**Example:** Obstacle Course. Mark has Strength 85 and Agility 60.
- Mark's base tickets = (85 × 0.50) + (60 × 0.50) = 42.5 + 30 = 72.5
- Lisa has Strength 40 and Agility 75: (40 × 0.50) + (75 × 0.50) = 20 + 37.5 = 57.5
- Mark is favored but Lisa is competitive. In a 6-person comp, these differences produce meaningful but not overwhelming edges.

### 6.2 Modifier Tickets (Multipliers, Not Raw Add/Subtract)

After base tickets are calculated, situational modifiers are applied as **multipliers** to maintain proportional consistency:

| Modifier | Multiplier | Source |
|----------|-----------|--------|
| Have-Not status | ×0.85 to ×0.95 (5–15% reduction) | Weekly Have-Not selection |
| Emotional distress | ×0.88 to ×0.95 (5–12% reduction) | Low Composure + recent blindside |
| Confidence boost | ×1.03 to ×1.08 (3–8% boost) | Recent comp win |
| Strategic comp throw | ×0.40 to ×0.70 (30–60% reduction) | High Game Awareness + Intelligence choosing to lose |
| On the block (desperate) | ×1.03 to ×1.05 (3–5% boost) | Adrenaline factor for nominees |
| Injury/fatigue | ×0.80 to ×0.95 (5–20% reduction) | Cumulative from recent physical comps |

**Multipliers stack multiplicatively:** A Have-Not (×0.90) who is also emotionally distressed (×0.92) gets ×0.90 × 0.92 = ×0.828, an effective 17.2% reduction. This prevents modifier stacking from becoming absurdly punitive (additive stacking of -15% + -12% = -27% would be harsher).

### 6.3 Comp Throwing Logic

A houseguest may choose to throw a competition (intentionally perform poorly). The decision to throw is itself a probability roll:

**Throw consideration triggers:**
- Game Awareness > 65 AND Intelligence > 55
- Won HoH within the last 2 weeks (threat level is elevated)
- Strategic Assessment indicates winning would increase their target profile

**Throw probability:** Based on Game Awareness. A HG with GA of 80 has a ~60% chance of deciding to throw when the triggers are met. GA of 65 = ~30% chance. This means even smart players sometimes can't resist competing.

**When throwing:** Apply a ×0.40 to ×0.70 multiplier to their base tickets. The exact multiplier is randomized — some people throw subtly (×0.70, still might accidentally win) while others throw obviously (×0.40, nearly zero chance). Composure affects throw quality: high Composure = more subtle throw.

### 6.4 Crapshoot Competitions

In pure luck comps, every houseguest gets a flat base ticket count of 50. Composure adds a very small bonus: `bonus = Composure ÷ 20` (max +5 tickets). This means luck comps are nearly equal but a highly composed houseguest has a ~5% edge.

---

## 7. Nomination Ticket Calculation

### 7.1 Overview (Multiplier System)

The HoH builds a nomination ticket pool using a **base-and-multiplier system**. Every eligible houseguest starts with the same base ticket count (50 tickets). Factors then apply multipliers that increase or decrease tickets. This approach prevents negative/zero tickets and maintains meaningful proportions.

### 7.2 Threat Multipliers (Increase Nomination Tickets)

| Factor | Multiplier | How It's Calculated |
|--------|-----------|-------------------|
| HoH views target as a rival | ×1.2 to ×2.5 | Formula: `1.0 + (abs(SA) / 80)` when SA is negative. At SA = 0: ×1.0 (no effect). At SA = -40: ×1.5. At SA = -80: ×2.0. At SA = -100: ×2.25. The multiplier IS the result of the formula — not added to a separate base. |
| HoH dislikes target personally | ×1.1 to ×1.8 | Formula: `1.0 + (abs(PA) / 125)` when PA is negative. At PA = 0: ×1.0. At PA = -50: ×1.4. At PA = -100: ×1.8. |
| HoH distrusts target | ×1.1 to ×1.6 | Formula: `1.0 + (abs(Trust) / 170)` when Trust is negative. At Trust = 0: ×1.0. At Trust = -50: ×1.29. At Trust = -100: ×1.59. |
| Target's comp win record | ×1.05 per win this season | Visible threat, caps at ×1.30 |
| Target's visible high stats | ×1.0 to ×1.2 | Average of visible stats ÷ 100, so a 90-average HG gets ×1.18 |
| Resentment/grudge | ×1.2 to ×2.0 | From relationship history. Amplified by low HoH Composure (see 7.4) |
| Successful offensive lobbying | ×1.1 to ×1.3 | Another HG planted seeds (see Section 10) |

### 7.3 Protection Multipliers (Decrease Nomination Tickets)

| Factor | Multiplier | How It's Calculated |
|--------|-----------|-------------------|
| Alliance membership | ×0.15 to ×0.50 | Base protection. Scaled by alliance age and trust (see 7.5) |
| HoH likes target personally | ×0.6 to ×0.9 | Personal Affinity ÷ 110, minimum ×0.6 |
| HoH trusts target | ×0.7 to ×0.9 | Trust ÷ 100, minimum ×0.7 |
| Successful self-lobbying | ×0.75 to ×0.90 | Target persuaded HoH (see Section 10) |

### 7.4 HoH Attribute Modifiers on the Multipliers

The HoH's own personality changes the intensity of certain multipliers:

| HoH Attribute | Effect |
|--------------|--------|
| High Deceptiveness (>70) | Alliance protection multiplier is weakened: shift toward ×0.35–×0.65 instead of ×0.15–×0.50. The deceptive HoH is willing to betray allies. |
| High Game Awareness (>65) | Threat multipliers amplified ×1.2–1.4 (applied on top). The HoH identifies and targets real threats more accurately. |
| Low Game Awareness (<40) | Threat multipliers get random noise: ±20% variance. They might target the wrong person. |
| Low Composure (<40) | Resentment/grudge multiplier amplified ×1.4–1.8. Emotional HoH makes emotional nominations. |
| High Composure (>70) | Resentment multiplier dampened ×0.5–0.7. Composed HoH separates feelings from strategy. |
| High Risk Tolerance (>70) | Alliance protection weakened by an additional 15–25% shift. Bold HoH makes "big moves." |
| Low Loyalty (<35) | Alliance protection weakened by an additional 20–35% shift. Disloyal HoH doesn't honor deals. |

### 7.5 Alliance Protection Scaling (Age + Trust)

Alliance protection is NOT a flat value. It scales based on the alliance's maturity and the quality of the relationship:

**Formula:**
```
age_factor = min(alliance_weeks_active / 8, 1.0)
trust_factor = min(average_mutual_trust / 70, 1.0)
affinity_factor = min(personal_affinity / 60, 1.0)
effective_protection = base_protection × age_factor × trust_factor × affinity_factor
```

**What this means:**
- A brand new alliance (week 1) with moderate trust (40) and neutral affinity (30): age 1/8 = 0.125, trust 40/70 = 0.57, affinity 30/60 = 0.50. Effective protection = base × 0.036 = nearly zero protection. The alliance hasn't proven itself yet.
- A 4-week alliance with good trust (60) and positive affinity (50): age 4/8 = 0.50, trust 60/70 = 0.86, affinity 50/60 = 0.83. Effective protection = base × 0.36 = moderate protection. Getting there.
- An 8-week alliance with high trust (80) and high affinity (70+): age 1.0, trust 1.0, affinity 1.0. Effective protection = full base protection (×0.15–0.50). Rock solid.

### 7.6 Pawn Nomination Logic

When the HoH has high Game Awareness (>65), the second nominee selection uses modified logic:

**Standard HoH (low-moderate GA):** Both nominations are drawn from the same threat-based pool. The HoH is simply trying to put up the two people they want out most.

**Strategic HoH (high GA):** The first nominee is drawn from the threat pool (the target). The second nominee pool is then **inverted** — the HoH looks for someone the house is LEAST likely to evict, creating a "pawn" who sits safely next to the real target.

**Pawn pool calculation:** For each remaining houseguest, calculate their "safety score" — how likely the house would be to keep them over the first nominee. Factors: low threat level across the house, high average Personal Affinity from voters, alliance membership with multiple voters. High safety score = more pawn tickets.

**Pawn risk awareness:** The pawn selection is weighted by the HoH's Game Awareness. A very high GA HoH (85+) selects excellent pawns. A moderate GA HoH (65-75) sometimes misjudges and picks a "pawn" who actually gets evicted — the dreaded pawn-goes-home scenario.

### 7.7 Two-Pick Process

1. Draw the first nominee from the full nomination ticket pool (threat-based).
2. Remove the first nominee from the pool.
3. If HoH Game Awareness > 65: Generate the pawn pool for the second draw.
4. If HoH Game Awareness ≤ 65: Re-use the threat pool (minus first nominee) for the second draw.
5. Draw the second nominee.

### 7.8 Replacement Nominee (After Veto Use)

When the Veto is used and the HoH must name a replacement nominee, the replacement pool is generated fresh — excluding the saved houseguest, the remaining nominee, and the Veto winner.

**Target-escaped frustration modifier:** If the HoH's primary target (first nominee) wins the Veto and saves themselves, the HoH experiences frustration. This affects the replacement nomination:

- **All HoHs:** Threat multipliers for the replacement pool are amplified by ×1.15 (the HoH is now more aggressive in targeting).
- **Low Composure HoH (<45):** Additional amplification of ×1.2 on top. The HoH is flustered and may lash out, targeting their second-biggest threat rather than finding a strategic pawn. Resentment/grudge multipliers are also amplified.
- **High Composure HoH (>70):** The frustration modifier is dampened to ×1.05. A composed HoH recalculates calmly and may still find a pawn.
- **If the HoH's original target was an alliance member they were backstabbing:** The HoH's Deceptiveness is tested — if low (<50), the failed backstab attempt becomes public knowledge, and the HoH's Trust score with their alliance drops significantly (this feeds into the relationship/modifier system).

---

## 8. Voting Ticket Calculation

### 8.1 Overview

Each voter builds their own ticket pool with two buckets: "Evict Nominee A" tickets and "Evict Nominee B" tickets. The vote is resolved by a ticket draw from this two-bucket pool.

### 8.2 Base Ticket Calculation Per Nominee

Each voter starts with a base of 50 tickets in each bucket (equal starting point — no inherent bias). Then multipliers adjust each bucket based on the voter's relationships and strategic position:

**"Evict This Nominee" multipliers (increase eviction tickets):**

| Factor | Multiplier on This Nominee's Eviction Bucket | Notes |
|--------|----------------------------------------------|-------|
| Alliance directive targeting this nominee | ×1.5 to ×2.0 | Significant but not automatic |
| Voter views nominee as a rival/threat | ×1.2 to ×2.0 | Based on negative Strategic Assessment |
| Voter dislikes nominee personally | ×1.1 to ×1.6 | Based on negative Personal Affinity |
| Voter distrusts nominee | ×1.1 to ×1.5 | Based on negative Trust |
| Nominee's failed campaign vs this voter | ×1.05 to ×1.15 | Weak campaigner adds slight pressure |
| HoH pressure toward this target | ×1.05 to ×1.15 | HoH's wish has mild influence |

**"Protect This Nominee" multipliers (decrease eviction tickets):**

| Factor | Multiplier on This Nominee's Eviction Bucket | Notes |
|--------|----------------------------------------------|-------|
| Alliance membership with nominee | ×0.40 to ×0.65 | Protecting your ally |
| Voter likes nominee personally | ×0.6 to ×0.9 | Hard to vote out someone you like |
| Voter trusts nominee | ×0.7 to ×0.9 | Trust protects |
| Nominee's successful campaign vs this voter | ×0.70 to ×0.85 | Persuasion vs Perceptiveness (see 8.4) |
| Strategic value of keeping nominee | ×0.80 to ×0.95 | Game Awareness: nominee is useful as a shield |

### 8.3 Campaign Effectiveness as Ticket Modification

When a nominee campaigns to a specific voter:

**Campaign strength** = (Nominee's Persuasion × 0.65) + (Nominee's Charisma × 0.35)

**Voter resistance** = (Voter's Perceptiveness × 0.65) + (Voter's Intelligence × 0.35)

Both values are on a 1–100 scale (normalized).

**Campaign result:**
- If campaign strength exceeds voter resistance by 15+: Strong success. Eviction tickets for this nominee multiplied by ×0.70–0.80 (significant reduction).
- If campaign strength exceeds resistance by 1–14: Moderate success. ×0.80–0.90.
- If roughly equal (within ±5): Neutral. ×0.90–0.95.
- If voter resistance exceeds campaign by 1–14: Weak failure. ×0.95–1.00 (no real change).
- If voter resistance exceeds campaign by 15+: Strong failure. ×1.05–1.15 (backfire — the voter sees through the campaign and is annoyed, increasing eviction likelihood).

**Charisma sympathy bonus:** A nominee with Charisma > 80 gets an additional ×0.95 multiplier on their eviction tickets from ALL voters regardless of campaign strength. Pure likability creates passive protection.

**Blindside penalty:** A nominee who was blindsided (didn't expect nomination, based on their Perceptiveness vs the actual threat level) has their campaign strength reduced by 15–25% due to emotional distress modifiers.

### 8.4 The Hinky Vote (Capped)

Every individual vote has a probability of going against the voter's "rational" ticket pool result. This models real Big Brother behavior where people occasionally throw random votes.

**Base probability:** 12%

**Modifiers (additive but with diminishing returns toward the cap):**
- Low Loyalty (<35): +5%
- High Risk Tolerance (>70): +3%
- High Composure (>70): -3%
- Lopsided predicted vote (7-2 or worse): +4%

**HARD CAP: 20% maximum.** Regardless of how many modifiers stack, the hinky vote probability never exceeds 20%. This prevents chaotic outcomes where a third of votes go rogue.

**Diminishing returns formula (applied to bonus above base only):**
```
bonus = sum_of_modifiers  (can be positive or negative)
max_bonus = cap - base    (0.20 - 0.12 = 0.08)
if bonus <= 0:
    final_probability = base + bonus  (negative modifiers like Composure reduce linearly)
else:
    diminished_bonus = max_bonus × (1 - e^(-bonus / max_bonus))
    final_probability = base + diminished_bonus
```
This produces: base 12% with no modifiers stays 12%. A +5% bonus becomes ~15.7%. A +8% bonus becomes ~17.1%. A +12% bonus becomes ~18.2%. Even extreme stacking of +18% only reaches ~19.2%. The cap is approached but never breached, and the base rate is never reduced by the formula itself.

When a hinky vote triggers, the voter votes opposite to what their ticket pool indicated.

---

## 9. Veto Decision Ticket Calculation

### 9.1 Overview

The Veto winner builds a ticket pool with three buckets: "Use on Nominee A," "Use on Nominee B," and "Don't Use."

### 9.2 Self-Veto (Winner Is a Nominee)

If the Veto winner is themselves on the block:
- "Use on Self" tickets: 95–97% of the total pool
- "Don't Use" tickets: 3–5% of the pool

The only scenario where "Don't Use" increases slightly is if the houseguest has Loyalty > 90 AND their closest ally is the OTHER nominee AND using the veto on themselves would guarantee the ally goes home (replacement nominee would be safe). Even then, self-veto probability stays above 85%.

### 9.3 Standard Veto Decision (Winner Is NOT a Nominee)

Each bucket gets base tickets, then multipliers apply:

**"Use on Nominee A" bucket:**
- Base: 20 tickets
- Alliance membership with A: ×2.0 to ×3.5
- High Personal Affinity with A: multiply by (1 + Affinity/100)
- High Trust with A: multiply by (1 + Trust/120)
- A is strategically valuable to keep: ×1.2 to ×1.5 (Game Awareness driven)

**"Use on Nominee B" bucket:** Same factors as above for Nominee B.

**"Don't Use" bucket:**
- Base: 40 tickets (higher base than Use buckets — inertia against using the veto)
- High Game Awareness adds tickets if using it would anger the HoH: ×1.3 to ×1.8
- Low relationship with BOTH nominees: ×1.3 to ×1.6
- Risk Tolerance REDUCES this bucket: multiply by (1 - Risk_Tolerance/200). A high RT houseguest is more willing to make a move.
- Low Trust with HoH increases this bucket: ×1.2 to ×1.5 (using it makes a powerful enemy)
- High Trust with HoH decreases this bucket: ×0.7 to ×0.9 (HoH will forgive them)

**Replacement nominee risk awareness (Game Awareness > 60):**
A strategically aware Veto winner considers not just the current nominees but who the HoH would likely put up as a replacement. If saving Nominee A would likely result in the HoH targeting someone the Veto winner cares about (an ally, a close personal bond), the "Use on A" bucket is penalized:
- The system estimates the most likely replacement nominee by running the nomination ticket calculation (Section 7) on the remaining pool, excluding the saved nominee and Veto winner.
- If the most likely replacement is someone the Veto winner has positive Strategic Assessment or high Personal Affinity toward, the "Use on A" bucket is multiplied by ×0.5 to ×0.8 (significant deterrent — saving one ally might doom another).
- If Game Awareness < 60, this forward-thinking calculation is skipped — the Veto winner only considers their direct relationships with the current nominees. Less strategic players don't think two moves ahead.

---

## 10. Lobbying & Campaign Mechanics

### 10.1 Pre-Nomination Lobbying

During the lobbying phase, houseguests can attempt to influence the HoH's nomination pool. The system first determines WHO chooses to lobby and WHAT type of lobbying they attempt, then resolves the lobbying interaction.

**Who lobbies? (Decision to lobby is a probability roll per houseguest)**

Not every houseguest lobbies every week. The probability of attempting a lobby is driven by:

- **Self-protection lobbying probability:** Increases when the houseguest suspects they might be nominated. Formula: base 30% chance, increased by +20% if they have low Trust with the HoH, +15% if they have negative Strategic Assessment from the HoH, +10% if they were nominated recently. Decreased by -20% if they are in a strong alliance with the HoH. Capped at 80%.
- **Offensive lobbying probability:** Only considered if Deceptiveness > 55 AND Game Awareness > 50. Base 20% chance, increased by +15% if they have a specific rival they want targeted (Strategic Assessment < -40 toward someone), +10% if their alliance has discussed a target. Capped at 60%. The target chosen is the houseguest toward whom the lobbyist has the most negative Strategic Assessment (their biggest rival).

**Self-protection lobbying (reducing your own nomination multipliers):**
- Campaign strength = (Persuasion × 0.65) + (Charisma × 0.35). Scale: 1–100.
- HoH resistance = (Perceptiveness × 0.60) + (Game Awareness × 0.40). Scale: 1–100.
- If campaign > resistance: Reduce the lobbyist's threat multipliers by ×0.75 to ×0.90 (making them less likely to be nominated).
- If roughly equal: Minimal effect (×0.90 to ×0.95).
- If resistance > campaign: No effect.

**Offensive lobbying (increasing someone else's nomination multipliers):**
- Requires: Deceptiveness > 55 AND Game Awareness > 50
- Campaign strength = (Deceptiveness × 0.60) + (Persuasion × 0.40). Scale: 1–100.
- HoH resistance = (Perceptiveness × 0.60) + (Intelligence × 0.40). Scale: 1–100.
- If campaign > resistance: Target's threat multiplier increased by ×1.1 to ×1.3 (HoH now sees them as more threatening).
- **Backfire risk:** If HoH resistance exceeds campaign by 20+ points, the HoH sees through it. The LOBBYIST's threat multiplier increases by ×1.15 to ×1.30 instead (HoH now distrusts them). This is a real risk that deters low-Deceptiveness houseguests from attempting offensive lobbying.

**Coordinated alliance lobbying:**
When multiple houseguests from the same alliance all target the same person with offensive lobbying, their effects stack multiplicatively — but capped at 3 successful lobbies. If 4 alliance members all successfully lobby against the same target, only the 3 strongest effects apply. This means a united alliance can significantly amplify a target's threat multiplier (e.g., ×1.2 × ×1.15 × ×1.25 = ×1.73), making coordinated campaigns a powerful tool. However, each individual lobby still carries its own backfire risk.

### 10.2 Eviction Campaigning

Nominees campaign to individual voters during the campaign period:

- Each nominee can campaign to each voter once
- Effectiveness calculated per Section 8.3 (normalized formulas)
- A nominee with very high Charisma (80+) gets the passive sympathy bonus regardless of campaign
- A blindsided nominee campaigns with 15–25% reduced strength due to emotional distress
- A nominee who has been on the block multiple times this season gains a small "veteran campaigner" bonus: +5% campaign strength per previous time on the block (familiarity with the process)

---

## 11. Threat Heat System

### 15.1 Overview

Threat Heat is a **cumulative, house-wide perception score** (0–100) tracked per houseguest. It represents how dangerous the house collectively perceives someone to be, independent of any one person's individual Strategic Assessment. It builds over time based on visible actions and social buzz, and directly feeds into nomination and voting ticket multipliers.

Threat Heat is distinct from Strategic Assessment in a critical way: Strategic Assessment is pairwise ("how I personally view you"), while Threat Heat is collective ("how the house as a whole views you"). A houseguest might have low Strategic Assessment from their allies but high Threat Heat because the entire house is talking about them.

### 15.2 Threat Heat Sources (What Increases It)

| Event | Heat Added | Notes |
|-------|-----------|-------|
| Winning a competition | +5 base, scaling with streak (see 11.3) | Visible display of ability |
| Surviving an eviction vote as nominee | +4 per survival | "They keep surviving — they're dangerous" |
| Being discussed as a target (lobbying) | +2 per lobbying instance targeting them | Buzz builds even if they're not nominated |
| Winning HoH | +6 | Holding power raises profile |
| Making a visible strategic move (blindside, betrayal) | +8 to +12 | "They're playing hard" |
| Having a known showmance | +3 per week while active | Power couples draw attention |
| Being identified as part of a large alliance | +3 when alliance is exposed | Perceived as having too many numbers |

### 15.3 Winning Streak Momentum (Exponential Heat)

When a houseguest wins competitions in consecutive weeks or near-consecutive weeks, the Threat Heat doesn't just add — it **escalates exponentially**:

| Streak Length | Heat per Win | Cumulative Heat from Streak | Description |
|--------------|-------------|---------------------------|-------------|
| 1 win (no streak) | +5 | 5 | Normal comp win |
| 2 wins in 3 weeks | +8 | 13 | "They're getting hot" |
| 3 wins in 4 weeks | +12 | 25 | "They need to go NOW" |
| 4 wins in 5 weeks | +18 | 43 | Full house panic mode |
| 5+ wins in 6 weeks | +25 | 68+ | Legendary threat — everyone targets them |

**Streak formula:** `heat_per_win = 5 × (1.6 ^ (streak_length - 1))`

The streak counter resets when the houseguest goes 2 consecutive weeks without winning a competition. A single off-week does NOT reset it — they're still perceived as dangerous after one quiet week. But two quiet weeks and the house starts to relax.

### 15.4 Threat Heat Decay

Threat Heat decays naturally each week if no new heat-generating events occur:

- **Base decay:** -5 per week with no new heat events
- **Decay acceleration:** If a houseguest goes 3+ weeks without winning a comp or being discussed as a target, decay doubles to -10 per week. The house forgets.
- **Decay floor:** Threat Heat never drops below 0.

Decay is also modified by the houseguest's Game Awareness: a high-GA houseguest who recognizes their heat is high can "lay low" — their decay rate increases by 20–40% because they actively reduce their profile. A low-GA houseguest doesn't realize they're being targeted and keeps playing aggressively, slowing decay.

### 15.5 How Threat Heat Feeds Into Tickets

**Nominations:** Threat Heat is an additional multiplier in the nomination ticket pool. Formula: `threat_heat_multiplier = 1.0 + (threat_heat / 80)`. A houseguest with Threat Heat of 40 gets a ×1.5 nomination multiplier. Heat of 80 gets ×2.0. This stacks with the individual Strategic Assessment multiplier — they compound.

**Voting:** Threat Heat adds a secondary multiplier to the eviction bucket. Higher heat = slightly more eviction tickets from all voters, even those who personally like the nominee. Formula: `heat_vote_multiplier = 1.0 + (threat_heat / 150)`. More subtle than nominations — the house collectively leans toward evicting the hotter player, but personal bonds can still override.

**Alliance formation:** Very high Threat Heat (60+) makes it harder for the houseguest to form new alliances — potential allies perceive aligning with them as painting a target on their own back. Alliance formation probability reduced by `threat_heat / 200` (max 50% reduction at heat 100).

### 15.6 Threat Heat Visibility

Threat Heat is **not visible to the observer by default** in TV Viewer mode (it's a behind-the-scenes mechanic). In Feedster mode, it appears as a "buzz meter" on each houseguest's profile. In Production mode, the exact numeric value and all contributing events are visible.

---

## 12. Alliance Integrity & Dynamic Fracturing

### 16.1 Alliance Integrity Score

Every alliance tracks an **Integrity Score** (0–100) that measures how stable the alliance is. Unlike alliance strength (which is the average trust between members), Integrity measures the **variance** — how evenly trust is distributed.

**Formula:**
```
trust_values = [trust between every pair of members]
average_trust = mean(trust_values)
trust_variance = standard_deviation(trust_values)
integrity = max(0, average_trust - (trust_variance × 2))
```

**What this means:**
- An alliance where all 4 members trust each other at 60–65: average 62, variance ~2, integrity = 62 - 4 = 58. Solid.
- An alliance where two members trust at 85 but distrust the third at 20: average 50, variance ~30, integrity = 50 - 60 = 0. Powder keg — technically an alliance but about to explode.
- High integrity (60+): Alliance votes together reliably. Low fracture chance.
- Low integrity (below 30): Alliance is held together by convenience. High fracture chance. Subgroups likely to form.

### 16.2 Weekly Fracture Check

Each week, every active alliance runs a fracture probability roll:

**Base fracture probability:** `max(0, (50 - integrity) / 100)`. An integrity of 50 = 0% fracture chance. Integrity of 30 = 20% chance. Integrity of 10 = 40% chance.

**Fracture triggers that add probability:**
- A member voted against an alliance directive: +15%
- A member was caught in a side-alliance: +20%
- A member won too many comps (high individual Threat Heat): +10%
- An external houseguest successfully exposed the alliance: +10%
- Two members had a major argument this week: +12%

**Fracture results:**
When the fracture roll succeeds, the alliance doesn't necessarily dissolve. Instead, one of these outcomes is selected (weighted by context):

1. **Member departure (40%):** The member with the lowest trust toward the rest quietly leaves the alliance. They're no longer protected and may flip to another group.
2. **Subgroup formation (35%):** The alliance splits into two subgroups based on the trust clusters within it. Members who trust each other most form one subgroup; the remaining members form the other. Both subgroups become separate alliances with their own tracking. They may work together or against each other.
3. **Full dissolution (15%):** The alliance collapses entirely. All members become independent. Trust between former allies drops by -10 to -20 from the betrayal feeling.
4. **Confrontation (10%):** The fracture becomes public — members have an open argument about loyalty. This doesn't dissolve the alliance but creates relationship damage and modifiers. The alliance survives but is wounded.

### 16.3 Subgroup Detection

The system identifies natural subgroups within alliances by analyzing the trust graph:

- If member A trusts B at 75 and C at 25, and B trusts A at 70 and C at 30, there's a clear A–B subgroup that doesn't include C.
- Subgroups are detected using a simple clustering algorithm: partition members into groups that maximize within-group trust and minimize between-group trust.
- Subgroups can form side alliances with members outside the original alliance — the classic "alliance within an alliance" that drives Big Brother drama.

---

## 13. Personality Drift Over Time

### 13.1 Overview

Attributes are not permanently fixed after generation. Over the course of a season, a houseguest's experiences cause small, permanent shifts in their base stats. This models the reality that BB players evolve — they get savvier, more paranoid, bolder, or more broken down as the weeks pass.

### 13.2 Weekly Drift Rules

At the end of each week, the system applies micro-drifts to base attribute values based on what the houseguest experienced that week. These are small (typically ±1 to ±3 per stat per week) but compound over a full season.

**Positive drifts (stats that improve through experience):**

| Condition | Stat Affected | Drift Amount | Notes |
|-----------|--------------|-------------|-------|
| Survived a week without being nominated | Game Awareness | +0.5 to +1.5 | Learning by observation |
| Survived on the block | Composure | +1 to +2 | Stress inoculation — you get used to it |
| Survived on the block | Adaptability | +0.5 to +1.5 | Learning to fight from the bottom |
| Won a competition | Focus | +0.5 to +1.0 | Confidence in clutch moments |
| Successfully lobbied the HoH | Persuasion | +0.5 to +1.5 | Practicing the skill |
| Maintained an alliance for 3+ weeks | Loyalty | +0.5 to +1.0 | Habits reinforce themselves |
| Detected a lie or saw through deception | Perceptiveness | +0.5 to +1.5 | Pattern recognition improves |
| Made a strategic move that worked | Game Awareness | +1 to +2 | Validation reinforces game sense |

**Negative drifts (stats that erode under pressure):**

| Condition | Stat Affected | Drift Amount | Notes |
|-----------|--------------|-------------|-------|
| Blindsided or betrayed | Composure | -1 to -3 | Accumulating emotional damage |
| Blindsided or betrayed | Trust (as a base personality trait) | -0.5 to -1.5 | Becoming more paranoid — harder to trust anyone |
| Nominated multiple times | Composure | -0.5 to -2 | Chronic stress wears you down |
| Alliance dissolved or betrayed | Loyalty | -1 to -2 | "Why bother being loyal?" |
| Failed campaign (couldn't save themselves) | Persuasion | -0.5 to -1.0 | Confidence erosion |
| Isolated with no alliance for 2+ weeks | Empathy | -0.5 to -1.5 | Emotional withdrawal |
| Witnessed a close ally evicted | Composure | -1 to -2 | Grief and fear |

### 13.3 Drift Caps

To prevent attributes from drifting unrealistically far from their generated values:

- **Maximum total drift per stat per season:** ±15 points. A stat that started at 50 can drift to 35–65 over a full season, but not further.
- **Maximum drift per week per stat:** ±3 points. No single week changes you dramatically.
- **Drift still clamps to 1–100.** A stat at 5 that drifts -3 becomes 2, not -1.

### 13.4 Drift and the Persistent Universe

When a season ends, the drifted values become the houseguest's new base stats in the Global Houseguest Pool. This means a veteran returning for a second season carries the psychological scars (or growth) from their first season. A player who was betrayed repeatedly in Season 3 starts Season 7 with permanently lower Composure and Trust — they've become a more paranoid, guarded player. A player who dominated strategically in Season 5 starts their next season with boosted Game Awareness — they're a savvier returnee.

---

## 14. Jury Perception Evolution

### 14.1 Overview

When a houseguest is evicted and joins the jury, they don't freeze in their final emotional state. Their perception of the remaining players evolves over time as they watch the game from the jury house, discuss with other jurors, and process their emotions.

Each juror tracks two scores per remaining finalist: **Respect** (0–100) and **Bitterness** (0–100). These replace the simple relationship-scale-based jury vote from the earlier spec sections.

### 14.2 Respect Score

Respect measures how much the juror admires the finalist's gameplay, independent of personal feelings.

**Initial Respect (at time of eviction):**
- Base: 30 (neutral starting point)
- Finalist's Game Awareness at time of eviction: + (GA / 5), so a GA of 80 adds +16
- Finalist's comp wins this season: +3 per win
- Did the finalist make a move the juror recognizes as smart (even if it hurt them)? +5 to +15

**Weekly Respect Evolution (while in jury house):**
Each week the juror is in jury, they "watch" the remaining game. Their Respect for each remaining player shifts based on what happened that week:

- Finalist wins a competition: +2 to +4 Respect
- Finalist makes a strategic move (blindside, flip, bold nomination): +3 to +6 Respect
- Finalist floats and avoids making decisions: -2 to -4 Respect (jurors disrespect coasting)
- Finalist betrays someone: Complex — if the juror has high Game Awareness, +2 Respect ("good move"). If low Game Awareness, -3 Respect ("that's dirty").
- Finalist wins final HoH: +5 to +8 Respect (clutch performance)

**Respect is also influenced by other jurors:** Each week, jurors "discuss" the game. If a juror with high Perceptiveness argues that a finalist is playing well, other jurors with lower Game Awareness may have their Respect shifted +2 to +5 toward that finalist. Jury house groupthink is real.

### 14.3 Bitterness Score

Bitterness measures how personally hurt the juror still is by the finalist's actions.

**Initial Bitterness (at time of eviction):**
- Was the juror directly evicted by this finalist's actions (nominated by them, blindsided by them, vote-flipped by them)? Base 50–70 Bitterness.
- Was the juror collateral damage (evicted by the house, not specifically targeted by this finalist)? Base 10–25.
- Juror's Personal Affinity with finalist at eviction: low affinity amplifies bitterness. If PA was below -30, add +15.

**Weekly Bitterness Evolution:**
Bitterness decays naturally over time — but the rate depends on the juror's personality:

- **Base decay:** -3 to -5 per week. Time heals wounds.
- **High Empathy juror (>65):** Faster decay (-5 to -8 per week). Empathetic people process and forgive.
- **Low Empathy juror (<35):** Slower decay (-1 to -3 per week). Grudges persist.
- **High Composure juror (>65):** Faster decay. Composed people separate emotion from evaluation.
- **Low Composure juror (<35):** Slower decay. Emotional people hold onto bitterness.

**Bitterness can also INCREASE while in jury:**
- Finalist betrays another juror's close ally: +5 to +10 (solidarity bitterness)
- Finalist makes dismissive comments about evicted players (detected via narrative events): +3 to +8
- Other bitter jurors influence the group: if 3+ jurors are bitter toward the same finalist, a "bitter jury" momentum effect adds +2 to +4 per week to all jurors' bitterness toward that finalist. Groupthink amplifies resentment.

### 14.4 Final Jury Vote Calculation

At the finale, each juror's vote uses a ticket system with two buckets (one per finalist):

**"Vote for Finalist X" tickets:**
- Base: 50 tickets per finalist
- Respect multiplier: `1.0 + (respect_for_X / 60)`. Respect of 60 = ×2.0. Respect of 90 = ×2.5.
- Bitterness multiplier: `1.0 - (bitterness_toward_X / 140)`. Bitterness of 70 = ×0.5. Bitterness of 0 = ×1.0 (no penalty).
- Personal Affinity residual: Decayed PA from the relationship still matters slightly. `1.0 + (decayed_PA / 200)`.
- Finalist's final speech quality: (Persuasion × 0.65) + (Charisma × 0.35) compared to the juror's Perceptiveness. A strong speech adds a ×1.1 to ×1.3 multiplier. A weak speech adds ×0.85 to ×0.95.

**The vote is then resolved as a standard ticket draw** from the two buckets.

This means a juror can respect someone's game enormously but be so bitter they still vote against them. Or a juror can be barely bitter but have such low Respect for a finalist's passive gameplay that they vote for the other person. Both are realistic BB jury dynamics.

### 14.5 Jury Vote Edge Cases

- **Unanimous respect:** If one finalist has Respect > 80 from all jurors and Bitterness < 20 from all jurors, the vote will be near-unanimous. This models the "deserving winner" who played a clean, dominant game.
- **Bitter jury override:** If one finalist has Bitterness > 60 from a majority of jurors, they will likely lose even if their gameplay was objectively better. This models the Paul Abrahamian / Russell Hantz archetype — played hard but burned too many bridges.
- **Close vote:** When both finalists have similar Respect and Bitterness profiles, the vote comes down to personal bonds and final speeches — exactly as it should.

---

## 15. Tiebreaker Rules

### 15.1 Competition Ties

If two or more houseguests have exactly equal ticket counts after all modifiers:
1. **Primary tiebreaker: Composure.** The houseguest with higher Composure wins (steadier under pressure).
2. **Secondary tiebreaker: Focus.** If Composure is also tied, higher Focus wins.
3. **Final tiebreaker: Random.** If still tied, random selection (true coin flip).

### 15.2 Eviction Vote Ties

If the eviction vote is tied (equal votes to evict each nominee):
- **The HoH breaks the tie.** This is the actual Big Brother rule. The HoH's tiebreaker vote uses the same ticket pool logic as a regular voter, but without the hinky vote possibility — the HoH always votes rationally in a tiebreaker.

### 15.3 Nomination Ticket Ties

If two houseguests have exactly equal nomination tickets for the second nominee slot:
- Redraw from the same pool. Exact ties in a ticket system with decimal multipliers are astronomically rare in practice, but the system handles them gracefully.

### 15.4 Jury Vote Ties

If the jury vote for the winner is tied:
- The last juror to be evicted (most recent evictee) casts the deciding vote. Their vote is recalculated with a ×1.5 amplifier on their strongest relationship factor with each finalist.

---

## 16. Edge Cases & Safety Valves

### 16.1 Houseguest Pool Too Small for Competition

If fewer than 2 houseguests are eligible for a competition (e.g., a Veto comp where too many are ineligible), the competition is skipped and the result is determined by the remaining eligible participant winning by default.

### 16.2 All Voters Are in the Same Alliance

If every voter shares an alliance with one of the nominees, the alliance directive becomes less meaningful (it's pulling in conflicting directions). In this case, alliance multipliers are dampened by ×0.5 and personal relationships (Affinity, Trust) become the dominant factors.

### 16.3 Extreme Modifier Stacking

If multiplicative modifier stacking would reduce a houseguest's tickets to below 10% of the pool average, cap the reduction at 10% of average. This prevents extreme scenarios where a Have-Not, blindsided, on-the-block houseguest has effectively zero chance.

### 16.4 No Valid Pawn Available

If the pawn selection logic (Section 7.6) cannot find a houseguest with a meaningfully higher safety score than the other candidates (all safety scores within 10% of each other), fall back to the standard threat-based second draw. Not every HoH can find a good pawn.

### 16.5 Returning Player with No Relationship Data

When a veteran returns to a season with entirely new houseguests (no shared past seasons), all relationship scales start at the defaults defined in the relationship initialization system. The veteran's reputation modifiers (from the Persistent Universe system) apply to initial Strategic Assessment only — Personal Affinity and Trust start fresh.

### 16.6 Comp Throw Backfire

If a houseguest decides to throw a competition but their throw multiplier (×0.40 to ×0.70) still leaves them with the highest ticket count (because their base stats are so dominant), they can "accidentally" win despite trying to lose. This is intentional and realistic — some comp beasts are so dominant that even a half-hearted effort wins.

---

## 17. Ticket System Constants & Tuning Guide

All numeric values in this document should be defined as named constants in `backend/app/engine/constants.py`. These are starting points — tune through simulation testing.

### Universal Constants

```
NOMINATION_BASE_TICKETS = 50                # Every HG starts with this in nomination pool
VOTE_BASE_TICKETS = 50                      # Each bucket starts with this for voting
ABSOLUTE_MIN_TICKETS = 3                    # No participant ever has fewer than 3 tickets
MIN_TICKET_FLOOR_PERCENTAGE = 0.02          # 2% minimum probability
```

### Competition Constants

```
HAVE_NOT_MULTIPLIER_MIN = 0.85
HAVE_NOT_MULTIPLIER_MAX = 0.95
EMOTIONAL_DISTRESS_MULTIPLIER_MIN = 0.88
EMOTIONAL_DISTRESS_MULTIPLIER_MAX = 0.95
CONFIDENCE_BOOST_MULTIPLIER_MIN = 1.03
CONFIDENCE_BOOST_MULTIPLIER_MAX = 1.08
COMP_THROW_MULTIPLIER_MIN = 0.40
COMP_THROW_MULTIPLIER_MAX = 0.70
COMP_THROW_GAME_AWARENESS_THRESHOLD = 65
COMP_THROW_INTELLIGENCE_THRESHOLD = 55
BLOCK_ADRENALINE_MULTIPLIER_MIN = 1.03
BLOCK_ADRENALINE_MULTIPLIER_MAX = 1.05
INJURY_FATIGUE_MULTIPLIER_MIN = 0.80
INJURY_FATIGUE_MULTIPLIER_MAX = 0.95
CRAPSHOOT_BASE_TICKETS = 50
CRAPSHOOT_COMPOSURE_DIVISOR = 20
```

### Nomination Constants

```
ALLIANCE_PROTECTION_MULTIPLIER_MIN = 0.15
ALLIANCE_PROTECTION_MULTIPLIER_MAX = 0.50
ALLIANCE_AGE_SCALING_WEEKS = 8              # Weeks to reach full protection
ALLIANCE_TRUST_SCALING_TARGET = 70          # Trust level for full protection
ALLIANCE_AFFINITY_SCALING_TARGET = 60       # Affinity for full protection
DECEPTIVE_HOH_PROTECTION_SHIFT = 0.20      # Shifts protection range toward weaker
RISK_TOLERANT_HOH_PROTECTION_SHIFT = 0.15
LOW_LOYALTY_HOH_PROTECTION_SHIFT = 0.25
HIGH_GA_THREAT_AMPLIFIER_MIN = 1.2
HIGH_GA_THREAT_AMPLIFIER_MAX = 1.4
LOW_GA_THREAT_NOISE = 0.20                  # ±20% random variance
LOW_COMPOSURE_GRUDGE_AMPLIFIER_MIN = 1.4
LOW_COMPOSURE_GRUDGE_AMPLIFIER_MAX = 1.8
HIGH_COMPOSURE_GRUDGE_DAMPENER_MIN = 0.5
HIGH_COMPOSURE_GRUDGE_DAMPENER_MAX = 0.7
PAWN_GAME_AWARENESS_THRESHOLD = 65          # GA needed for pawn logic
TARGET_ESCAPED_FRUSTRATION_BASE = 1.15      # Threat amplifier when target wins veto
TARGET_ESCAPED_LOW_COMPOSURE_BONUS = 1.20   # Additional amplifier for low-composure HoH
TARGET_ESCAPED_HIGH_COMPOSURE_DAMPENER = 1.05  # Dampened frustration for composed HoH
LOW_COMPOSURE_FRUSTRATION_THRESHOLD = 45
HIGH_COMPOSURE_FRUSTRATION_THRESHOLD = 70
```

### Voting Constants

```
ALLIANCE_DIRECTIVE_MULTIPLIER_MIN = 1.5
ALLIANCE_DIRECTIVE_MULTIPLIER_MAX = 2.0
ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MIN = 0.40
ALLIANCE_VOTE_PROTECTION_MULTIPLIER_MAX = 0.65
HOH_PRESSURE_MULTIPLIER_MIN = 1.05
HOH_PRESSURE_MULTIPLIER_MAX = 1.15
CHARISMA_SYMPATHY_THRESHOLD = 80
CHARISMA_SYMPATHY_MULTIPLIER = 0.95
BLINDSIDE_CAMPAIGN_PENALTY_MIN = 0.75
BLINDSIDE_CAMPAIGN_PENALTY_MAX = 0.85
VETERAN_CAMPAIGN_BONUS_PER_BLOCK = 0.05
HINKY_VOTE_BASE = 0.12
HINKY_LOW_LOYALTY_BONUS = 0.05
HINKY_HIGH_RISK_BONUS = 0.03
HINKY_HIGH_COMPOSURE_REDUCTION = 0.03
HINKY_LOPSIDED_BONUS = 0.04
HINKY_VOTE_CAP = 0.20
```

### Veto Constants

```
SELF_VETO_PROBABILITY_MIN = 0.95
SELF_VETO_PROBABILITY_MAX = 0.97
VETO_USE_BASE_TICKETS = 20
VETO_DONT_USE_BASE_TICKETS = 40
```

### Campaign & Lobbying Constants

```
CAMPAIGN_PERSUASION_WEIGHT = 0.65
CAMPAIGN_CHARISMA_WEIGHT = 0.35
RESISTANCE_PERCEPTIVENESS_WEIGHT = 0.65
RESISTANCE_INTELLIGENCE_WEIGHT = 0.35
LOBBY_DECEPTIVENESS_THRESHOLD = 55
LOBBY_GAME_AWARENESS_THRESHOLD = 50
LOBBY_BACKFIRE_PERCEPTIVENESS_GAP = 20
LOBBY_BACKFIRE_MULTIPLIER_MIN = 1.15
LOBBY_BACKFIRE_MULTIPLIER_MAX = 1.30
LOBBY_COORDINATED_MAX_STACK = 3              # Max successful lobbies that stack on same target
LOBBY_SELF_PROTECTION_BASE_PROB = 0.30       # Base chance of attempting self-protection lobby
LOBBY_OFFENSIVE_BASE_PROB = 0.20             # Base chance of attempting offensive lobby
LOBBY_SELF_PROTECTION_CAP = 0.80
LOBBY_OFFENSIVE_CAP = 0.60
VETO_REPLACEMENT_RISK_GA_THRESHOLD = 60      # GA needed to consider replacement nominee risk
VETO_REPLACEMENT_RISK_PENALTY_MIN = 0.50     # Penalty on "Use" bucket when ally would be replacement
VETO_REPLACEMENT_RISK_PENALTY_MAX = 0.80
```

### Correlation Constants

```
BELL_CURVE_STRENGTH_ENDURANCE_PEAK = 78
BELL_CURVE_STRENGTH_ENDURANCE_WIDTH = 10
BELL_CURVE_STRENGTH_AGILITY_PEAK = 75
BELL_CURVE_STRENGTH_AGILITY_WIDTH = 8
BELL_CURVE_INVERSION_RATE_DEFAULT = 0.04
COIN_FLIP_EMPATHY_DECEPTIVENESS_BASE = 0.50
COIN_FLIP_INTELLIGENCE_PHYSICAL_BASE = 0.50
COIN_FLIP_MIN_PROBABILITY = 0.20            # Coin flip never more extreme than 80/20
COIN_FLIP_MAX_PROBABILITY = 0.80
MULTIPLE_CORRELATION_RULE = "strongest"      # Use strongest pull, not average
PERCEPTIVENESS_EMPATHY_CORRELATION_MIN = 0.10  # Weak-to-moderate positive
PERCEPTIVENESS_EMPATHY_CORRELATION_MAX = 0.30
GENERATION_SD_FRACTION = 0.50                # SD = 50% of archetype range span
GENERATION_TARGET_EXTREME_RATE = 0.06        # ~6% of stats in 1-15 or 91-100 zones
```

### Edge Case Constants

```
EXTREME_MODIFIER_STACK_FLOOR = 0.10         # Never below 10% of pool average
ALL_ALLIED_VOTERS_DAMPENER = 0.50           # Alliance multiplier dampened when everyone is allied
PAWN_SAFETY_SCORE_THRESHOLD = 0.10          # If all safety scores within 10%, fall back to threat pool
```

### Threat Heat Constants

```
THREAT_HEAT_MIN = 0
THREAT_HEAT_MAX = 100
THREAT_HEAT_COMP_WIN_BASE = 5               # Base heat from a single comp win
THREAT_HEAT_STREAK_EXPONENT = 1.6           # Exponential growth per consecutive win
THREAT_HEAT_STREAK_RESET_WEEKS = 2          # Consecutive quiet weeks to reset streak
THREAT_HEAT_SURVIVE_BLOCK = 4               # Heat from surviving as nominee
THREAT_HEAT_LOBBY_BUZZ = 2                  # Heat from being discussed as target
THREAT_HEAT_WIN_HOH = 6                     # Heat from winning HoH
THREAT_HEAT_BIG_MOVE_MIN = 8                # Heat from blindside/betrayal (min)
THREAT_HEAT_BIG_MOVE_MAX = 12               # Heat from blindside/betrayal (max)
THREAT_HEAT_SHOWMANCE = 3                   # Heat per week while in showmance
THREAT_HEAT_ALLIANCE_EXPOSED = 3            # Heat when your alliance is exposed
THREAT_HEAT_WEEKLY_DECAY = 5                # Passive decay per quiet week
THREAT_HEAT_ACCELERATED_DECAY_WEEKS = 3     # Weeks quiet before decay doubles
THREAT_HEAT_ACCELERATED_DECAY = 10          # Doubled decay rate
THREAT_HEAT_HIGH_GA_DECAY_BONUS_MIN = 0.20  # 20-40% faster decay when laying low
THREAT_HEAT_HIGH_GA_DECAY_BONUS_MAX = 0.40
THREAT_HEAT_NOMINATION_MULTIPLIER_DIVISOR = 80    # heat/80 added to 1.0
THREAT_HEAT_VOTE_MULTIPLIER_DIVISOR = 150         # heat/150 added to 1.0
THREAT_HEAT_ALLIANCE_FORMATION_PENALTY_DIVISOR = 200  # heat/200 subtracted from formation probability
THREAT_HEAT_ALLIANCE_PENALTY_THRESHOLD = 60       # Heat level where alliance formation is penalized
```

### Alliance Integrity Constants

```
ALLIANCE_INTEGRITY_VARIANCE_WEIGHT = 2.0    # Multiplier on trust variance in integrity formula
ALLIANCE_FRACTURE_BASE_THRESHOLD = 50       # Integrity above this = 0% fracture chance
ALLIANCE_FRACTURE_VOTE_BETRAYAL_BONUS = 0.15  # +15% fracture chance
ALLIANCE_FRACTURE_SIDE_ALLIANCE_BONUS = 0.20  # +20% fracture chance
ALLIANCE_FRACTURE_HIGH_THREAT_BONUS = 0.10    # +10% when member has high Threat Heat
ALLIANCE_FRACTURE_EXPOSED_BONUS = 0.10        # +10% when alliance is publicly exposed
ALLIANCE_FRACTURE_ARGUMENT_BONUS = 0.12       # +12% when two members argued
ALLIANCE_FRACTURE_DEPARTURE_WEIGHT = 0.40     # 40% chance of member departure outcome
ALLIANCE_FRACTURE_SUBGROUP_WEIGHT = 0.35      # 35% chance of subgroup split
ALLIANCE_FRACTURE_DISSOLUTION_WEIGHT = 0.15   # 15% chance of full dissolution
ALLIANCE_FRACTURE_CONFRONTATION_WEIGHT = 0.10 # 10% chance of public confrontation
ALLIANCE_DISSOLUTION_TRUST_PENALTY_MIN = 10   # Trust drop on dissolution
ALLIANCE_DISSOLUTION_TRUST_PENALTY_MAX = 20
```

### Personality Drift Constants

```
DRIFT_MAX_PER_STAT_PER_WEEK = 3             # Maximum ±3 per stat per week
DRIFT_MAX_PER_STAT_PER_SEASON = 15          # Maximum ±15 total drift per stat per season
DRIFT_SURVIVE_SAFE_GA_MIN = 0.5             # Game Awareness drift from safe week
DRIFT_SURVIVE_SAFE_GA_MAX = 1.5
DRIFT_SURVIVE_BLOCK_COMPOSURE_MIN = 1.0     # Composure boost from surviving block
DRIFT_SURVIVE_BLOCK_COMPOSURE_MAX = 2.0
DRIFT_SURVIVE_BLOCK_ADAPTABILITY_MIN = 0.5
DRIFT_SURVIVE_BLOCK_ADAPTABILITY_MAX = 1.5
DRIFT_COMP_WIN_FOCUS_MIN = 0.5
DRIFT_COMP_WIN_FOCUS_MAX = 1.0
DRIFT_LOBBY_SUCCESS_PERSUASION_MIN = 0.5
DRIFT_LOBBY_SUCCESS_PERSUASION_MAX = 1.5
DRIFT_BETRAYED_COMPOSURE_MIN = -1.0         # Composure loss from betrayal
DRIFT_BETRAYED_COMPOSURE_MAX = -3.0
DRIFT_BETRAYED_TRUST_MIN = -0.5             # Trust personality erosion
DRIFT_BETRAYED_TRUST_MAX = -1.5
DRIFT_NOM_REPEATED_COMPOSURE_MIN = -0.5     # Composure loss from repeated nominations
DRIFT_NOM_REPEATED_COMPOSURE_MAX = -2.0
DRIFT_ALLIANCE_DISSOLVED_LOYALTY_MIN = -1.0
DRIFT_ALLIANCE_DISSOLVED_LOYALTY_MAX = -2.0
DRIFT_ISOLATED_EMPATHY_MIN = -0.5           # Empathy loss from isolation
DRIFT_ISOLATED_EMPATHY_MAX = -1.5
DRIFT_ISOLATED_WEEKS_THRESHOLD = 2          # Weeks without alliance before isolation drift
```

### Jury Perception Constants

```
JURY_RESPECT_INITIAL_BASE = 30
JURY_RESPECT_GA_DIVISOR = 5                 # Initial: GA / 5 added to base
JURY_RESPECT_COMP_WIN_BONUS = 3             # Per comp win at eviction time
JURY_RESPECT_SMART_MOVE_MIN = 5             # Respect for recognized good gameplay
JURY_RESPECT_SMART_MOVE_MAX = 15
JURY_RESPECT_WEEKLY_COMP_WIN_MIN = 2        # Weekly evolution: comp win
JURY_RESPECT_WEEKLY_COMP_WIN_MAX = 4
JURY_RESPECT_WEEKLY_STRATEGIC_MOVE_MIN = 3
JURY_RESPECT_WEEKLY_STRATEGIC_MOVE_MAX = 6
JURY_RESPECT_WEEKLY_FLOATING_PENALTY_MIN = -2
JURY_RESPECT_WEEKLY_FLOATING_PENALTY_MAX = -4
JURY_RESPECT_FINAL_HOH_BONUS_MIN = 5
JURY_RESPECT_FINAL_HOH_BONUS_MAX = 8
JURY_RESPECT_GROUPTHINK_MIN = 2             # Influence from perceptive jurors
JURY_RESPECT_GROUPTHINK_MAX = 5
JURY_BITTERNESS_DIRECT_EVICTION_MIN = 50    # Initial bitterness when directly targeted
JURY_BITTERNESS_DIRECT_EVICTION_MAX = 70
JURY_BITTERNESS_COLLATERAL_MIN = 10         # Initial bitterness for collateral eviction
JURY_BITTERNESS_COLLATERAL_MAX = 25
JURY_BITTERNESS_LOW_PA_AMPLIFIER = 15       # Added when PA was below -30
JURY_BITTERNESS_BASE_DECAY_MIN = 3          # Weekly decay
JURY_BITTERNESS_BASE_DECAY_MAX = 5
JURY_BITTERNESS_HIGH_EMPATHY_DECAY_MIN = 5  # Faster decay for empathetic jurors
JURY_BITTERNESS_HIGH_EMPATHY_DECAY_MAX = 8
JURY_BITTERNESS_LOW_EMPATHY_DECAY_MIN = 1   # Slower decay for grudge-holders
JURY_BITTERNESS_LOW_EMPATHY_DECAY_MAX = 3
JURY_BITTERNESS_SOLIDARITY_BONUS_MIN = 5    # When finalist hurts another juror's ally
JURY_BITTERNESS_SOLIDARITY_BONUS_MAX = 10
JURY_BITTERNESS_GROUPTHINK_THRESHOLD = 3    # Jurors needed for bitter jury momentum
JURY_BITTERNESS_GROUPTHINK_WEEKLY_MIN = 2
JURY_BITTERNESS_GROUPTHINK_WEEKLY_MAX = 4
JURY_VOTE_RESPECT_MULTIPLIER_DIVISOR = 60   # respect/60 added to 1.0
JURY_VOTE_BITTERNESS_MULTIPLIER_DIVISOR = 140  # bitterness/140 subtracted from 1.0
JURY_VOTE_PA_RESIDUAL_DIVISOR = 200         # Decayed PA / 200 added to 1.0
JURY_VOTE_SPEECH_STRONG_MULTIPLIER_MIN = 1.10
JURY_VOTE_SPEECH_STRONG_MULTIPLIER_MAX = 1.30
JURY_VOTE_SPEECH_WEAK_MULTIPLIER_MIN = 0.85
JURY_VOTE_SPEECH_WEAK_MULTIPLIER_MAX = 0.95
```

---

### Tuning Process

After initial implementation, run these calibration tests:

1. **Competition calibration:** Simulate 10,000 competitions of each type with diverse 6-person casts. Verify that the best-attribute houseguest wins 25–40% of the time. Verify that blended comps produce a tighter spread than single-attribute comps (expected behavior — the weighted average compresses the range).

2. **Nomination calibration:** Simulate 1,000 nomination ceremonies. Verify that alliance members of a loyal, high-Trust HoH are nominated less than 8% of the time. Verify that the same alliance member under a deceptive, low-Loyalty HoH is nominated 25–40% of the time. Verify that new (week 1) alliances offer minimal protection.

3. **Pawn calibration:** Simulate 500 nominations with high-GA HoHs. Verify that the "pawn" (second nominee) goes home less than 15% of the time. Verify that moderate-GA HoHs have a pawn-goes-home rate of 20–30%.

4. **Vote calibration:** Simulate 1,000 eviction votes. Verify that alliance-directed votes go as planned 70–80% of the time. Verify hinky votes occur at 10–17% rate (within the cap). Verify that no individual voter's hinky rate exceeds 20%.

5. **Campaign calibration:** Simulate 1,000 campaign interactions. Verify that high-Persuasion campaigners (80+) against low-Perceptiveness voters (<40) succeed 70–85% of the time. Verify that campaigns against high-Perceptiveness voters (80+) succeed less than 30% of the time.

6. **Veto calibration:** Verify self-veto occurs 95–97% of the time across 1,000 simulations. Verify that non-nominee veto winners use the veto approximately 30–50% of the time when an ally is on the block, and less than 15% of the time when no ally is nominated.

7. **Correlation calibration:** Generate 1,000 houseguests per archetype. Verify that correlated stats trend in the expected direction 70–85% of the time. Verify that bell-curve inversions produce measurably lower Endurance for Strength > 88 houseguests. Verify that coin-flip correlations produce distinct subtypes visible in a scatter plot.

8. **Full season calibration:** Run 100 complete seasons with 14 houseguests. Verify that comp beasts don't always win (they should win roughly 20–30% of seasons), social players have a realistic win rate (15–25%), and no archetype wins more than 35% of seasons. Verify that alliance members survive longer on average than non-aligned houseguests, but not overwhelmingly so.

Adjust constants as needed until all calibration targets are met. Log all calibration results for future reference.

---

*End of Specification Document*

*Big Brother Simulation • Attribute Correlation & Ticket System Specification • Version 2.0 • March 2026*
