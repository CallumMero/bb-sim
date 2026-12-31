# Emotional responses and pawn safety · 31 December 2026

[Interactive comparisons](emotional-response.html) · [Matched season data](emotional-response.csv) · [Reproduction script](emotional_response_seasons.py)

Open the calculator locally. Hold the juror's bitterness fixed and move Composure. Only the ballot odds and argument risk respond. Adaptability changes the recovery curve, while Empathy changes weekly forgiveness.

## Arguments and de-escalation · RULE-11

The old trigger added an argument bonus only below 45 Composure, using the lower score. The outcome of the interaction did not enter the roll directly. Now each participant contributes the same behavioural response used for nomination grudges, **R(C) = 1.8 − 0.016C**. Current Composure comes from the live attribute row, including penalties earlier that day.

1. Start with 0.02 after a positive exchange, 0.05 after a neutral one or 0.20 after a negative one.
2. Add 0.45 × clamp((−30 − lower directed trust) / 70, 0, 1) using trust after the exchange.
3. Multiply by the geometric mean √(R₁ × R₂) and cap at 95%. Keep one roll. This symmetric calculation lets either participant reduce escalation. If an argument occurs, both still take the same five-point temporary loss of control. The existing trust and affinity damage draws are unchanged.

For a negative exchange with neither trust below −30, two players at 25 Composure have a 28% chance of arguing. At 25 and 75 it is 18.33%. At 75 and 75 it is 12%. De-escalation is represented in the chance of preventing a fight. It creates no extra event or narration.

## Recovery and weekly drift · RULE-08

Temporary modifiers formerly lost a fixed amount each tick with speed steps above 70 Adaptability. Accelerated decay could turn a penalty into a bonus. Each tick now multiplies the remaining signed magnitude by **((days left − 1) / days left)^(0.6 + 0.008 × Adaptability)**. At 50 the path is linear. At higher scores the initial recovery is faster. Effects expire on schedule. The same sign-safe curve applies to temporary bonuses, including Focus, so they can also wear off faster.

A −15 effect over five days leaves −9.97, −9.00 or −7.34 points after two ticks at Adaptability 25, 50 or 100 respectively. Weekly drift updates the permanent base while preserving live modifier totals and refreshing Composure so expired penalties stay gone. Existing save columns remain usable. The stored nominal decay per day stays available for compatibility.

## Jury bitterness · RULE-06

The old formula could jump 25 points across a single affinity threshold. Initial bitterness now interpolates linearly through these anchors before subtracting 0.08 × Empathy and 0.05 × normalised trust and clamping to 0–100.

| Directed affinity | −100 | −30 | 0 | +100 |
|---|---:|---:|---:|---:|
| Starting bitterness | 85 | 50 | 22.5 | 10 |

Weekly forgiveness subtracts **1 + 0.06E + 0.04 max(E − 50, 0)** points, floored at zero bitterness, before the existing group and gameplay updates. Higher Empathy consistently increases forgiveness. Composure does not directly change that stored feeling.

At the ballot apply **(1 − bitterness / 140)^R(C)** to each finalist's tickets. At 50 Composure this preserves the old multiplier. At 100 a fifth of the log penalty remains. Equal bitterness cancels between equal finalists. Keep existing respect, affinity, speech, floors and tie rules. For 70 bitterness against A and zero against B, all else equal:

| Juror Composure | 25 | 50 | 75 | 100 |
|---|---:|---:|---:|---:|
| Vote for A | 27.48% | 33.33% | 39.75% | 46.54% |

## Second nominee · RULE-07

The previous pawn path blended safety with reciprocal nomination tickets and bypassed the floor. Safety now uses 80% inverse public heat and 20% known alliance support among prospective voters, counting each voter once. Only exposed alliances and the HoH's own active groups count. Private affinity and secret third-party groups do not enter safety. Ordinary lobbying and the first draw remain unchanged.

Above 65 Game Awareness, multiply second-nominee tickets by **1 + 2 × (awareness − 65) / 35 × (safety − minimum safety) / 100**. Equal safety leaves every weight unchanged. The largest theoretical multiplier is three. Apply the usual 2% and three-ticket floors. A safer player becomes more attractive as a pawn without automatically outranking strategic considerations.

## Matched seasons

With both revisions available locally, run the following from the repository root in PowerShell.

~~~powershell
.\venv\Scripts\python.exe docs/baselines/emotional_response_seasons.py
~~~

The script archives the veto baseline bcb47c1 and current HEAD, checks equal starting attributes and runs seeds 0–99 for 14 rookies each in disposable Classic databases. All 200 seasons reached a finale with seven normalised jury ballots.

| Measure | Veto baseline | Revised |
|---|---:|---:|
| Arguments / recorded interactions | 2,319 / 14,047 | 1,245 / 14,171 |
| Argument rate | 16.51% | 8.79% |
| Alliance formation events | 441 | 571 |
| Seasons without a formation | 20 | 20 |
| Mean bitterness per juror–finalist pair at vote | 10.86 | 7.93 |

The mean paired change in argument counts was −10.74 per season (approximate 95% paired t interval −12.34 to −9.14). Mean bitterness changed by −2.93 points (−3.75 to −2.11). The winner differed in 88 pairs. These combined changes alter subsequent random paths, so the comparison cannot isolate one mechanic. The coefficients are provisional. Review the lower argument frequency against desired dramatic pacing. BAL-04 remains open. This sample does not establish alliance balance.
