# BB-Sim attribute generation redesign

**Design approved · 27 December 2026 · [Implementation evidence and balance follow-up](baselines/2026-12-27-attribute-generation.md) · Awaiting review**

**Attributes come first. Archetypes come last.** A houseguest’s primary and secondary labels describe the finished profile. They never decide how it is generated or how that guest plays.

This is the implementation specification for generation. It supersedes the anchor, eligibility and physical-intensity assumptions in the [previous engine](https://github.com/CallumMero/bb-sim/tree/c8f608133a0731529c81985ea017ffb8adccf97d/backend/app). Use the [simulation plan](critical-simulation-plan.md) for the separate nomination audit and regression workflow. Keep the nomination formulas fixed during this comparison.

## 1. Draw a houseguest

1. Preserve existing name, age and demographic generation. Draw all 18 initial scores independently from a normal distribution with mean 50 and standard deviation 20. A 50 represents an average contestant on the starting scale.
2. Remove archetype selection, anchor protection, category filters, archetype-specific ranges, correlation scaling and label-dependent probability shifts. Categories may organise the interface. They cannot block a relationship.
3. Evaluate all 20 directed rules once per profile. A zero contribution is valid. A skipped rule is a defect. Preserve natural outliers and ordinary casts. Do not force final distributions to be normal or enforce cast quotas.
4. Keep full precision through the calculation. Round once at the end, then hard-cap each score to 1–100. Preserve the unrounded and rounded pre-cap values for diagnostics.
5. Only now calculate weighted compatibility with the nine existing archetypes. Rank deterministically and return two distinct labels. Document the scoring weights and tie rule as presentation choices. Classification must consume no gameplay randomness.

## 2. Apply the approved matrix

For a linear effect, multiply the source’s deviation from 50 by a uniform draw from the signed interval. These coefficients are point-adjustment factors, not population correlation coefficients. Preserve the existing nonlinear and weighted-draw formulas except for the changes below.

| # | Source | Target | Rule or coefficient |
|---|---|---|---|
| 1 | Strength | Endurance | Curve, peak 78, width 10, intensity 0.30–0.70, inversion 0.04 |
| 2 | Strength | Agility | Curve, peak 75, width 8, intensity 0.30–0.60, inversion 0.05 |
| 3 | Intelligence | Memory | +0.30 to +0.60 |
| 4 | Intelligence | Focus | +0.20 to +0.50 |
| 5 | Memory | Focus | +0.20 to +0.40 |
| 6 | Charisma | Persuasion | +0.40 to +0.80 |
| 7 | Charisma | Empathy | +0.20 to +0.50 |
| 8 | Empathy | Loyalty | +0.30 to +0.60 |
| 9 | Persuasion | Deceptiveness | +0.20 to +0.50 |
| 10 | Deceptiveness | Empathy | −0.50 to −0.25 |
| 11 | Deceptiveness | Composure | +0.20 to +0.50 |
| 12 | Intelligence | Game Awareness | +0.20 to +0.50 |
| 13 | Perceptiveness | Empathy | +0.10 to +0.30 |
| 14 | Loyalty | Deceptiveness | −0.60 to −0.30 |
| 15 | Strength | Intelligence | −0.18 to −0.05 |
| 16 | Empathy | Deceptiveness | Weighted draw, +0.30 to +0.60 or −0.80 to −0.40 |
| 17 | Intelligence | Strength | Zero or −0.30 to −0.10 |
| 18 | Intelligence | Endurance | Zero or −0.30 to −0.10 |
| 19 | Intelligence | Agility | Zero or −0.30 to −0.10 |
| 20 | Intelligence | Stamina | Zero or −0.30 to −0.10 |

**Physical effects.** Rules 17–20 use the approved moderate range in place of −0.55 to −0.25. Draw separately for each target. The no-effect probability starts at 50% and rises to 60% below age 28. Remove the Comp Beast bonus and older Strategist penalty. At Intelligence 90, each direct effect is zero or −12 to −4 points before diminishing returns. At 10 it is zero or +4 to +12. Rule 15 stays unchanged.

**Empathy and Deceptiveness.** Start the positive branch at 50%. Add 15 percentage points for Intelligence above 70, subtract 20 for Loyalty above 70 and add 10 for Game Awareness above 65. Bound the probability to 20–80%. Use the frozen Loyalty value within the cycle.

**Previously blocked.** Tests must demonstrate nonzero examples for rules 1, 2, 4, 5, 11 and 14. Creativity, Adaptability and Risk Tolerance remain independent at generation under this matrix.

## 3. Resolve dependencies without feedback

- **Cascade between groups.** Finalise upstream adjustments before computing dependent effects. Adjusted Intelligence feeds Memory and Game Awareness. Adjusted Memory and Intelligence both feed Focus. Include conditional inputs such as Game Awareness when scheduling the Empathy draw.
- **Freeze within cycles.** Resolve Strength and Intelligence as one group. Resolve Empathy, Loyalty and Deceptiveness as another, including the longer Empathy → Loyalty → Deceptiveness → Empathy loop. Read original values for internal sources and completed values for external sources. Compute each contribution once, combine all incoming contributions per target, then publish the group together. Never iterate to convergence.
- **Diminishing returns.** Rank incoming point changes for a target by absolute size across both signs. Apply 100%, 50%, 25%, 12.5% and so on. Use the stable rule number to break exact ties. For +20, −12 and +8 the adjustment is +20 − 6 + 2 = +16. This combined ranking is the working interpretation of “most powerful”.
- **Reproducibility.** Bind random draws to a stable rule order. Reversing traversal with the same draws must give identical scores. No partial updates may leak between members of a cycle.

## 4. Keep labels out of gameplay

Audit both single-guest and full-cast creation, returning guests and save loading. Preserve existing saves and historical labels. Do not reroll a veteran. Keep roster filters, introductions and narrative flavour. Ensure label changes alone cannot affect results, including through narrative side effects or random draw order.

Remove compatibility based on archetype pairs from [initial relationships](../backend/app/engine/relationships.py) and [daily interactions](../backend/app/engine/social.py). Retain independent demographic, similarity and relationship effects. Compare otherwise identical guests with swapped labels under fixed seeds. Verify identical initial relationships, social outcomes, decisions and winner. Text may differ.

## 5. Verification and delivery

1. Test independent draws, all rules, both weighted outcomes, age thresholds, curve peaks and inversions, mixed-sign stacking, tie handling, cycle termination, hard caps and repeatability. Check that a profile gets both labels only after all 18 scores are final.
2. Generate 100,000 paired profiles with identical base draws and demographics, with and without correlations. Include the previous engine as a separate historical comparison. Record seeds, revision and configuration.
3. For each attribute report mean, SD, percentiles, exact 1 and 100 rates, raw scores below 1 or above 100, and final scores ≤5 or ≥95. Separate clipping from rounding. Count new extremes caused by correlations and cases moved back into range. Report paired differences and uncertainty. Identify which rules contribute most to tail increases.
4. Compare physical effects by age and Intelligence band, including zero draws, joint reductions and reverse boosts. Compare moderate and former intensities with matched draws. Produce distribution plots, an 18 × 18 correlation heatmap and a visual report. Flag concerns for review without silently retuning.
5. Run the project quality gate and save/replay checks. Keep results with the tested revision. Submit the implementation separately for review under the [branch workflow](development-workflow.md).
