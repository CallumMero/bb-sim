# RULE-07 | Game Awareness and strategic recognition

29 December 2026 · Engine comparison `1c5b9ca` and `afae99a` · Windows 11, Python 3.12.10

**Game Awareness governs how much of a strategic threat the HoH recognises.** A player can recognise the danger and still choose someone else. The game already keeps a directed strategic assessment for each relationship. Nominations, betrayals and competition wins can change it. This model uses the information available to the HoH. It cannot identify a hidden threat for which the HoH has no evidence.

## Recognition before choice

The previous high-awareness factor scaled every candidate's tickets. With strategic assessment −80 against a neutral player, awareness 65 and 100 both produced 66.667%. Below 40, random noise could even separate identical candidates on each calculation. The new [recognition function](../../backend/app/engine/nominations.py) estimates missed evidence analytically and leaves the random choice to the draw.

1. Let **s = max(0, −assessment)**. Positive and neutral assessments contribute zero strategic threat.
2. Let **u = 20 × (100 − awareness) / 100** using the HoH's effective attribute. The 20-point scale is a provisional engineering choice, the midpoint of a typical 15–25 point nomination penalty. It is configurable in [ticket contexts](../../backend/app/engine/ticket_contexts.py).
3. Assume the amount missed is uniform from 0 to u. Average the remaining evidence, bounded below at zero. The result is **s − u/2** when s ≥ u, including u = 0, and **s² / (2u)** otherwise. No extra random draw or stored field is needed.
4. Use **1 + recognised points / 80** for the strategic component. Apply the existing personal and public factors, protections, lobbying, ticket floors and selection logic as before.

The two expressions agree at s = u. Each player with the same evidence and awareness gets the same reading. This first version models under-recognition only. It cannot invent false alarms, reverse two threats' strategic ranking or guarantee that a recorded assessment is true. At 100 the HoH reads the recorded evidence in full.

## Controlled checks

One threat versus a neutral candidate. Visible skills 50, no heat, alliances, grudges or lobbying effects. Values are exact first-pick probabilities rounded to two decimals.

| Awareness | Weak (−5) | Moderate (−20) | Strong (−80) |
|---:|---:|---:|---:|
| 1 | 50.20% | 52.97% | 65.23% |
| 25 | 50.26% | 53.62% | 65.59% |
| 50 | 50.39% | 54.29% | 65.96% |
| 65 | 50.55% | 54.67% | 66.17% |
| 85 | 51.07% | 55.18% | 66.46% |
| 100 | 51.52% | 55.56% | 66.67% |

For example, at awareness 50 a weak signal of 5 yields 1.25 recognised points, whereas an 80-point signal yields 75. The model retains most of an obvious threat even at low awareness.

- At 100 awareness the strong threat's 66.67% chance falls to 9.09% with week-one alliance protection or 39.86% when the alternative's affinity is −80. The underlying 80 recognised points remain identical.
- With two threats (−80 and −20), the stronger one's share falls from 62.49% to 61.54% between awareness 1 and 100. Both gain 9.9 points, a proportionally bigger increase for the weaker one.
- Removing the old common multiplier also removes its accidental interaction with the three-ticket minimum. In the neutral protected-ally example at awareness 100 the ally's chance shifts from 4.76% to 5.71%. The floor itself is unchanged.

[Regression cases](../../backend/tests/test_nominations.py) cover every integer awareness level and evidence strength, target swaps, former cutoffs, neutral inputs, modifiers, common random rolls and actual first/replacement selections. Two new checks failed on the baseline. The nomination, ticket and heat suites passed 23 tests after the change.

## Matched season check

100 paired Classic seasons with 14 rookies each, seeds 0–99, no interventions. Each completed 11 regular nomination ceremonies and reached a finale. All starting attributes and relationships matched within pairs. All 100 historical alliance counts reproduced the [previous study](alliance-counts-237e93d.csv).

The opening first nominee differed in 46 pairs and the winner differed in 93. The picker sorts candidates by probability, so even a small change in ranking can redirect a fixed random roll. Removing low-awareness noise also changes the later random stream. These figures quantify cross-version divergence. They cannot measure decision quality or attribute a particular win to recognition. Alliance formations moved from 464 to 427 and seasons without a formation from 27 to 25. This check neither establishes balance nor resolves BAL-04.

Use the pinned development environment from the repository root with both revisions available. The [comparison script](game_awareness_seasons.py) archives the historical and current committed engine into disposable folders, runs six workers and checks matching initial attributes and directed relationships. Running on a later HEAD compares that later engine. Use the engine from this change to reproduce the [per-seed evidence](game-awareness-seasons.csv).

```powershell
.\venv\Scripts\python.exe docs/baselines/game_awareness_seasons.py
.\venv\Scripts\python.exe -m pytest -q backend/tests/test_nominations.py backend/tests/test_section41_ticket_system.py backend/tests/test_section42_threat_heat.py
```

## Compatibility and scope

No migration, new dependency or UI change. Existing saves keep their relationship values. Future outcomes across versions can differ, especially because low awareness no longer consumes one noise draw per candidate. The public probability helper still accepts an RNG. The same-build replay checks remain essential.

The recognition term is shared by first and replacement draws and the threat inputs to the second pick. Pawn selection, shared heat, lobbying resistance, composure, frustration and alliance formation retain their existing formulas. The known pawn-floor issue and common grudge and frustration multipliers remain separate work. This change does not close the wider RULE-07 audit.
