# Attribute generation decisions · 27 December 2026

Design record for the [simulation plan](critical-simulation-plan.md). The existing [matrix](../backend/app/engine/correlation_matrix.py) is the numerical baseline. No engine changes or balance results are implied.

## Population and labels

Draw the 18 existing scores independently from a normal distribution with mean 50 and standard deviation 20. Let the final distributions emerge. Do not rebalance individual casts. Preserve demographic effects independent of archetypes. Remove archetype ranges, strength scaling and archetype-specific probability shifts from generation. Derive primary and secondary labels after finalisation for presentation only. Retain the 20 relationships and original coefficients for the baseline. Review eligibility restrictions with Cal before changing them.

## Evaluation order

- Q6. Cascade completed values downstream. For example, adjusted Memory feeds Focus.
- Q7. Weight incoming point changes by descending absolute size at 1, 1/2, 1/4 and so on. Working interpretation of “most powerful” is one ranking across both signs. For +20 and −12 the net is +14. Ranking each direction separately would give +8. Keep this distinction visible in tests.
- Q8. Apply reciprocal effects simultaneously, once. For the full matrix, treat Strength and Intelligence as one group, and Empathy, Loyalty and Deceptiveness as another. The latter contains both a two-way link and a three-step cycle. Freeze within-group inputs before evaluating internal links, including probability conditions that depend on another member. Use completed external inputs for incoming links. Combine contributions once per target and publish all group outputs together. Never feed an updated value back around the same loop. Check that reversing evaluation order with identical per-rule draws leaves scores unchanged.
- Q9. Round once and hard-cap final ratings at 1 and 100. Record pre-cap values. Do not redraw outliers or force final scores back onto a normal curve.

## Required validation before tuning

1. Trace all 20 rules. Separate skipped eligibility, zero outcomes and nonzero changes. Check the six currently unreachable links identified below.
2. Generate 100,000 paired profiles using identical initial draws with and without correlations. Hold demographics constant per pair. Log seed, revision and parameters.
3. For every attribute report mean, SD, percentiles, shares at 1 and 100, scores below 1 and above 100 before capping, and shares at or below 5 and at or above 95. Separate rounding from clipping. Count new extremes caused by correlations and cases moved back into range. Compare tail frequencies against the paired baseline with uncertainty.
4. Identify the largest contributors to each increase. For Intelligence → Strength, Endurance, Agility and Stamina, report zero versus nonzero draws, individual shifts, joint effects and reverse boosts below 50 by age and Intelligence band. Compare original coefficients with a weaker candidate only as a sensitivity experiment. Review results before changing any intensity.

## Eligibility review before implementation

- Strength → Endurance and Agility, Intelligence → Focus and Memory → Focus are blocked by anchor rules.
- Deceptiveness → Composure and Loyalty → Deceptiveness are blocked by generation group filters.
- Proposed resolution for Cal's review: make all 20 direct relationships eligible regardless of anchor or group. Retain conditional draws, age effects and nonlinear curves. Eligibility does not guarantee a nonzero adjustment.
