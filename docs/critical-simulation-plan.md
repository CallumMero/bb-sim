# BB-Sim | Critical simulation review

**26 December 2026 · Proposed work · Awaiting Cal’s review**

Use this plan with the [completion checklist](product-completion-checklist.md), [release scope](release-scope.md) and [ticket specification](specs/correlation-ticket-system-spec-v2.md). Source review covers gameplay at `c8f6081`. This document records no completed fixes or test runs.

## Game Awareness update | 29 December 2026

The agreed design separates recognition from action. See the [implementation and matched-season checks](baselines/2026-12-29-game-awareness.md). The original proposals below describe the earlier investigation. Composure, replacement preferences and pawn selection remain separate decisions.

## Decisions for Cal

| Topic | Proposed behaviour | Where design input matters |
|---|---|---|
| 1. Game awareness | A more aware HoH should favour a genuine strategic threat over an otherwise identical neutral candidate. | Should awareness also magnify visible physical ability or personal distrust? Start with strategic assessment alone. |
| 2. Composure | Low composure should increase the relative odds of nominating someone the HoH dislikes. A neutral relationship should get no grudge bonus. | Should high composure actively suppress grudges or simply remove the extra penalty? |
| 3. Replacement nominees | When a target escapes via veto, measure whether frustration changes the replacement odds. | Should the HoH pursue the next biggest threat, lash out at a personal rival or stick to the original strategy? Leave this unchanged pending a decision. |
| 4. Threat heat | Preserve one shared public heat score and the current nomination and vote formulas. | Individual interpretations of heat would be a separate mechanic. |
| 5. Technical safeguards | Check ticket validity, legal actions, saves and replay. Fix only reproducible deviations from agreed rules. | Bring back any ambiguity that could alter strategy, odds or existing seasons. |

Cal can reserve any numbered decision. Keep all numerical tuning, including competition exponents and probability floors, at the existing values during diagnosis.

## 1. Establish a reproducible baseline

1. Start a separate branch from current main after review. Record the revision, rules version, working changes and environment. Check for intervening changes since the review. Leave unrelated voting-history work untouched.
2. Run the focused suites below against unchanged code. Log pre-existing failures separately. Use a temporary SQLite database, a fixed cast and explicit relationships. Save the full input and random seed so cast generation cannot confound a comparison.
3. For each discrepancy, use the [issue template](issues/TEMPLATE.md) under the relevant parent ID. Include the expected result, actual result, smallest reproduction, unaffected control and a measurable pass condition. Follow the [local tracker](agents/issue-tracker.md).
4. Record raw tickets, each affected modifier, floored tickets, final probabilities and the selection path. Compare probabilities directly before sampling. One unexpected eviction or nomination cannot establish a defect.

## 2. Investigate nomination modifiers first · RULE-07/08

In [nominations.py](../backend/app/engine/nominations.py), several factors appear to scale every eligible target equally. Multiplying tickets of 60 and 40 by 1.4 yields 84 and 56. Both pools still give the first target 60%. Absolute floors and later selection logic can change that result, so test the actual path.

**Shared fixture.** Start with an HoH and two eligible candidates A and B. Give them identical attributes, heat and alliances. Disable lobbying by construction. Set all relationships neutral except the one variable being tested. Use identical random inputs and keep the first comparison away from probability floors. Repeat with names and IDs swapped.

| Case | Change one input | Inspect and accept |
|---|---|---|
| Awareness | Give A negative strategic assessment. Compare HoH awareness 65 and 85, then test 64, 65 and 66. | If the intended effect is confirmed, A’s nomination odds relative to B must rise above the threshold. Equal threats should remain equally likely. Test low-awareness randomness separately. |
| Composure | Reset strategy. Give A negative affinity. Compare composure 30, 55 and 85. Check 39/40/41 and 69/70/71. | Compare each result with the neutral-composure baseline. The grudge effect must follow A when labels swap. Confirm the high-composure rule with Cal before writing that expectation. |
| Replacement | Hold the eligible replacement pool fixed. Toggle the escaped-target condition, then vary composure around its replacement thresholds. | Compare final distributions for a secondary threat and a neutral replacement. Confirm that the trigger ran. Report any cancellation before selecting a new target preference. |
| Controls | Repeat with equal candidates, a near-floor candidate, one legal option and no legal replacement. | Preserve symmetry where inputs are equal, eligibility, legal veto handling and the documented minimum chance. Check the second nominee’s pawn path separately. |

**Implementation sequence.** Extend [nomination tests](../backend/tests/test_nominations.py) with the smallest failing case first. If a factor cancels, evaluate applying it only to the relevant signal above neutral, keeping unrelated factors unchanged. Confirm the design before selecting a formula. Fix one mechanism per change. A passing baseline needs no gameplay patch.

## 3. Protect shared heat and audit ticket math · RULE-07/08

- [Threat heat](../backend/app/engine/threat_heat.py) accepts observer attributes that these helpers ignore. The specification explicitly uses shared heat. Test 0, 40 and 100 across different observers. At 40 the nomination factor is 1.5 and the voting factor is approximately 1.2667. Keep personal relationships separate. Document unused inputs before considering a compatible cleanup.
- Trace competition, nomination, veto, eviction and jury tickets from eligibility to the actual draw. Test zero totals, negative and non-finite inputs, infeasible floors, tied scores and single-option pools. Require explicit rejection or documented fallback where a distribution cannot be formed.
- For valid pools require finite, nonnegative probabilities totalling one within a documented tolerance. Excluded candidates must never be drawn. Check that any later overrides, including hinky votes, can be distinguished from the initial probabilities in stored evidence.

## 4. Verify season integrity · RULE-01–05, BAL-02, SAVE and PLAY

1. Exercise Classic casts of every size from 12 through 18. Cover opening week, ordinary weeks, jury entry, final five, four, three and two. Verify HoH eligibility, distinct nominees, veto participants, replacements, vote counts and ties.
2. Verify a single final-three HoH with all three eligible, no veto, one eviction vote, two finalists, exactly seven jurors and one winner. Confirm alliance membership is updated after eviction.
3. Run identical inputs uninterrupted, after save/reload and after rewind. Compare decisions, votes, relationships, heat, jury and winner at matching boundaries. Compare within the same build. An approved odds change may legitimately alter a later result across builds.
4. Exercise invalid restores, repeated commands, interrupted writes and legacy rules in disposable saves. Verify no partial state, duplicate eviction or spoiler beyond the saved viewing position. Prioritise any reproduced corruption or blocked progression immediately.

## 5. Verify, review and release each fix

From the repository root, use the [pinned development environment](development.md). These commands are planned checks.

```powershell
.\venv\Scripts\python.exe -m pytest -q backend/tests/test_nominations.py backend/tests/test_section42_threat_heat.py backend/tests/test_section41_ticket_system.py
.\venv\Scripts\python.exe -m pytest -q backend/tests/test_probability.py backend/tests/test_competitions.py backend/tests/test_voting.py backend/tests/test_classic_rules.py backend/tests/test_rewind_fidelity.py
.\venv\Scripts\python.exe scripts/quality_gate.py
```

For each fix, attach the failing baseline, passing comparison, unchanged controls, exact revision and remaining limitations. Recheck the saved-season scenario. Revert the isolated patch if it breaks a protected case. Use the [branch workflow](development-workflow.md) and wait for CI and Cal’s approval before merging. Only close a parent checklist item when all its acceptance criteria have evidence.

## After critical fixes · BAL-07–12

Start with 100 exploratory seasons per principal cast configuration. Compare identical casts, seeds and universe state across builds. Set design ranges before tuning. Report uncertainty, win concentration, vote margins, alliance survival and jury outcomes. Expand toward 10,000 seasons if needed. Keep category-specific exponents, individual beliefs, memories, long-term goals and coordinated voting for separate design review.
