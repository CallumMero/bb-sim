# RULE-07 / RULE-08 | Composure in nomination decisions

29 December 2026 · Windows 11 · Python 3.12.10 · `f1237ef` versus `e4c9310`

**Composure governs how much a houseguest acts on an emotion.** The nomination calculation reads existing personal affinity. It leaves that relationship, trust, Game Awareness and the guest's stored attributes intact. [Try the offline calculator](composure.html) to vary a grudge, a setback and a competing strategic threat.

## Model

The previous engine counted dislike as both strategic danger and a grudge. Even affinity −1 produced a 54.91% chance against a neutral candidate. The old Composure multiplier applied equally to the two candidates, so it normally cancelled. The new nomination calculation uses a single direct emotional factor. Relationships still have their existing roles in alliance protection, lobbying and pawn safety.

- **Dislike** is the negative part of directed personal affinity divided by 100, bounded to 0–1. Neutral or positive affinity always gives a direct multiplier of 1.
- **Control** is current Composure × (1 − pressure towards that candidate). The weekly loop reads the current value after social modifiers have been applied or expired. It does not apply those modifiers a second time.
- **Response** is 1 + 0.8 × (50 − control) / 50. At baseline, 50 Composure gives 1 and 100 gives 0.2. This retains some resentment even under strong self-control.
- **Ticket multiplier** is 1 + 2.5 × dislike × response. It varies continuously. The 2.5 scale keeps the −80 vs neutral comparison close to its historical 75.11% at average Composure.

For an HoH with 100 Game Awareness, A at −80 personal affinity, and B at neutral affinity, all other factors equal except where noted:

| Composure | Chance of A vs neutral B | Chance of A vs a strategic threat B (−80) |
|---:|---:|---:|
| 1 | 82.04% | 69.55% |
| 10 | 81.06% | 68.15% |
| 25 | 79.17% | 65.52% |
| 50 | 75.00% | 60.00% |
| 75 | 68.75% | 52.38% |
| 90 | 63.24% | 46.24% |
| 100 | 58.33% | 41.18% |

### Temporary loss of control

The [history reader](../../backend/app/engine/nomination_emotions.py) checks events already recorded in the season at the time of the decision. A named betrayal reduces control by 50% towards the betrayer. Nominations by the same person in at least two distinct weeks reduce control by 35% towards that person from the latest occurrence. A nominee saved by veto still experienced the initial nomination. Replacements and the double eviction's second HoH count. Automatic final-three nominations do not.

Each pressure halves over each of the next two weeks and expires at the start of the third subsequent week. Only the strongest active pressure applies for each candidate. There is no general penalty against bystanders. A setback cannot create a grudge on its own. At Composure 100 against a disliked betrayer (−80) and a neutral alternative, the probability runs **75.00%, 68.75%, 64.29%, 58.33%**. These severities, durations and the 20% residual are provisional tuning choices. The engine has no reliable separate event for humiliation or broken promises. No trigger is inferred from flavour text.

The same context feeds both initial ticket pools. The veto replacement gets a fresh reading after intervening events. The safety blend can still invert threat tickets for a second nominee. A grudge therefore need not increase the chance of being used as a pawn. No changes were made to the pawn blend, escaped-target multiplier formula, social argument probabilities, jury, competitions or alliance gates. The earlier pawn-floor and frustration findings remain open.

No new save fields, dependencies or random draws. The context is rebuilt from saved data, so rewind also removes later pressure. Existing external callers may omit the optional context for a baseline using the guest's effective Composure. A different distribution can change outcomes across builds.

## Matched seasons

100 paired Classic seasons, 14 fresh rookies, seeds 0–99, no interventions. All 200 seasons reached the finale with 11 ordinary nomination ceremonies each. Every historical opening first nominee, winner and formation count matched the earlier Game Awareness evidence.

- In 2,040 first and replacement pools on the new engine, 72 included an eligible candidate linked to an active setback. Disabling that pressure changed odds in 39 pools across 31 seasons. The largest absolute change was 2.47 percentage points. Eligibility alone does not imply negative affinity or more than one legal option.
- The first nominee of week one changed in 72 of 100 pairs and the winner changed in 90. The draw orders candidates by probability. Small changes in rank can redirect a fixed roll. These are measures of cross-version divergence, not evidence that any personality wins more often.
- Total formations went from 427 to 448. Seasons without an alliance went from 25 to 27. No alliance tuning or balance claim follows from this sample.

Run the [comparison script](composure_seasons.py) with the pinned environment, from the repository root with both Git revisions available. It archives `f1237ef` and the committed HEAD into temporary directories, checks starting attributes and relationships and runs six workers. See the [per-seed results](composure-seasons.csv). The counters cover first and replacement distributions. Each is recalculated without personal setback pressure on the same decision state. Other modifiers remain in effect. A change means at least one probability moved by more than 10⁻¹². This isolates temporary pressure within a draw, while the season comparison includes every downstream difference.

```powershell
.\venv\Scripts\python.exe docs/baselines/composure_seasons.py
.\venv\Scripts\python.exe -m pytest -q backend/tests/test_nominations.py backend/tests/test_nomination_emotions.py backend/tests/test_section41_ticket_system.py backend/tests/test_section42_threat_heat.py backend/tests/test_twists.py backend/tests/test_narrative_seasons.py backend/tests/test_label_invariance.py backend/tests/test_season.py backend/tests/test_classic_rules.py
```
