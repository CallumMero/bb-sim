# BAL-08 | Rookie attribute generation

The [approved design](../attribute-generation-decisions.md) replaces the old range-based generator. The study below covers implementation `237e93d` against baseline `b84bf08`. Later profile copy and regression fixtures do not change the simulation. The nomination formulas and shared threat heat are unchanged.

## What changes in a season

- Every rookie starts with 18 independent normal draws. Stable rule numbers bind the random draws. Each dependency stage publishes its updates together. The two nonlinear Strength curves retain their original internal saturation. All other calculations keep the raw inputs until final rounding (ties to even) and clipping.
- Initial directed affinity uses the existing neutral range of −3 to +3. Daily interactions retain affinity and similarity effects. The two former label bonuses have been removed. Narration still uses the primary label with separate random draws.
- [Label weights](../../backend/app/generation/archetypes.py) are presentation choices. Each of the nine scores is the sum of signed weights times deviations from 50. Each label uses ten absolute weight units. Higher totals rank first, with alphabetical label IDs breaking ties. A completely average profile therefore gets Comp Beast and Floater. The labels are relative matches, not qualifying thresholds.
- The saved primary stays fixed. The profile shows the best other match as `secondary_archetype`, calculated from base scores at the viewed moment. It can change with personality drift. Temporary modifiers do not change the match. No schema change, relabelling or veteran reroll is required.
- Legacy saves keep their stored scores and careers. The registration path now checks for the veteran's existing global identity before allocating a new one. It does not attempt to merge duplicate identities already in a database. Future social outcomes can differ across builds. A seed alone will not recreate a previous build's cast.
- Internal Python callers should use `generate_attributes(houseguest_id, rng, age=...)` and `classify(scores)`. The old archetype range and random selection helpers are retired. The legacy `generate_houseguest` archetype argument is accepted but ignored.

## Profile study

[Open the offline visual report](profiles-237e93d.html) after downloading it. The study uses 100,000 profiles per variant. All variants share generated age, the only demographic input to the rules. The independent, approved and stronger variants use identical initial draws. Only the direct physical coefficients change between the two correlated variants. The former engine is a separate historical sample.

| Variant | Scores at 1 or 100 | Physical scores at 1 or 100 | Scores ≤5 or ≥95 |
|---|---:|---:|---:|
| Independent | 1.417% | 1.429% | 2.585% |
| Approved | 2.240% | 1.963% | 3.757% |
| Stronger physical effects | 2.322% | 2.333% | 3.876% |
| Historical generator | 0.000% | 0.000% | 2.506% |

Correlations added **0.823 percentage points** to endpoint frequency (approximate paired 95% interval 0.805 to 0.840). The approved intensity reduced physical endpoints by **0.370 points** versus the stronger alternative (0.346 to 0.394). The intervals treat each profile as one observation. All twenty rules produced nonzero effects. Deceptiveness reached the endpoints most often at **4.639%**. Charisma → Persuasion and Empathy → Deceptiveness contributed to the largest numbers of new tail crossings. The report describes the attribution method. No tuning followed these measurements.

### Reproduce

From the repository root, use the [development environment](../development.md) with Python 3.12.10. The study alone needs NumPy 2.4.4. Install it in a separate analysis environment, leaving the runtime and quality gate locks alone. Use a clean historical worktree and a fresh output path.

```powershell
git worktree add --detach ../bal08-historical b84bf08
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-runtime.txt numpy==2.4.4
.\.venv\Scripts\python.exe -m scripts.profile_study --historical ../bal08-historical --profiles 100000 --seed 270126 --output .quality/profile-run
```

The script writes standalone HTML and machine-readable JSON including the two revisions, Python and NumPy versions, random streams, distributions, counts and intervals. Run at `237e93d` for identical revision metadata.

## Season checks

Rotating only the saved labels for the 12-person seed 270126 cast changed the winner from guest 11 to guest 1 on the historical build. The integrated test now checks the entire gameplay state, including the winner, across two copies with different labels. Scores, demographics and starting relationships stay fixed. A separate test checks initial relationship draws. A returning guest in a seed 42 draft following a legacy seed 9 season previously acquired a duplicate career. The regression checks global identity, historical labels and all 18 age-adjusted scores after drafting and rewinding.

One naturally generated cast no longer formed an alliance in the lifecycle regression. The test now supplies a mutual trust of 60 to the first pair. It still requires actual formation, dissolution and directional relationship evolution. The separate four-seed timing test retains its original sample and threshold.

A [separate balance observation](../issues/BAL-04-alliance-frequency.md) covers 100 seasons per build. The generator study does not establish season balance, and these checks do not close the wider BAL-08 checklist item.
