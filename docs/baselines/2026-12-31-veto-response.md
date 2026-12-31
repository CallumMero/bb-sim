# RULE-03 / RULE-07 / RULE-08 | Veto response, 31 December 2026

[Open the offline calculator](veto-response.html) from a local checkout. Move Composure, Adaptability and Risk Tolerance while keeping the same two candidates. The orange curve gives the ordinary replacement odds. The teal curve applies the setback.

## What the HoH planned

The original two draws remain intact. Before the nomination event and veto draw, the HoH forms a private plan for the pair. A week runs as a unit. The plan is reconstructed during replay and never written to the event feed or save. It adds no random draws. The same seed may produce new outcomes under the revised engine.

In priority order, using the HoH's own recognised strategic danger in points and own active alliances:

1. With seven or more active guests, a unique leading off-block non-ally becomes a contingent backdoor target if their lead over the more threatening nominee is at least 30 − 0.2 × Risk Tolerance. Ties produce no preferred replacement. This is a contingency chosen after the initial pair, so it cannot reserve someone before those draws.
2. If exactly one nominee is an ally, protect that nominee and target the other, in either slot.
3. If both score at least 20 danger points, either eviction works.
4. Otherwise target the first. Above 65 awareness, mark a second nominee below 20 danger as a pawn. A pawn and a secondary non-target both leave the primary objective intact if saved.

Producer pairs and pairs superseded by a twist carry no inferred target. The existing second-nominee safety calculation is unchanged. It can use private social information when choosing the pair. The new planning step does not access that calculation.

## Turning a setback into odds

A single target saving themselves gives disruption D = 1. Another person saving them gives 0.5. Halve those values for two acceptable targets. A voluntary HoH save, a non-target save or an available backdoor gives zero. When the backdoor target wins immunity and uses the veto, D = 1. If the veto goes unused there is no replacement decision.

Set k = 0.40 × D. Express Adaptability A, Composure C, Risk Tolerance R and positive directed trust T as fractions of 100. For each legal candidate, apply these changes to ordinary nomination tickets before floors.

| Factor | Replacement calculation | Interpretation |
|---|---|---|
| Strategic | 1 + (recognised danger / 80) × (1 + kA) | Adaptability increases the weight given to an existing read. Game Awareness still determines that read. |
| Grudge | 1 + (ordinary grudge − 1) × (1 + k(1 − C)) | [Recent personal pressure](2026-12-29-composure.md) already enters the ordinary grudge. Only excess resentment grows. Relationship values stay unchanged. |
| Risk | 1 − k(1 − R)T | A cautious HoH hesitates to burn someone they trust. Risk tolerance removes that hesitation. |
| Retaliation | 1 + 0.5k(1 − C) | Once per exposed active partner of the escaped target, excluding the HoH's allies. Secret ties confer no extra weight. |
| Backdoor | ×3 for the intended replacement if legal | A weighted preference. With two equal choices it moves 50% to 75%. |

All remaining heat, alliance, distrust, visible ability and lobbying factors still apply. Exclude inactive guests, both nominees, the HoH and veto winner. Apply the three-ticket and 2% floors, normalise and take one draw. A forced choice remains certain.

For example, at 50 across the three response traits, a rival with −80 affinity goes from 3 to 3.4 times base after a self-save. A fully recognised 80-point threat with +40 trust goes from 2 to 2.2 × 0.92 = 2.024. The rival's share moves from 60% to 3.4 / 5.424 = **62.68%**.

## Veto winner

No legal replacement means no save. Nominee winners retain 96% self-save, 2% other save and 2% unused. An HoH winner halves save tickets for each target, or halves non-use tickets for a backdoor. Outside winners cannot read the plan.

Outside winners estimate the share of legal replacement weight attached to friends (affinity ≥30) or active allies. Each eligible person contributes 1 + public heat / 100. Multiply both save buckets by 1 − 0.5 × max(0, (awareness − 60) / 40) × (1 − R) × friend share. This replaces the former on-block proxy. It estimates exposure without reading private HoH tickets.

## Matched decisions

Run from the root with PowerShell:

~~~powershell
$env:PYTHONPATH = "$PWD"
.\venv\Scripts\python.exe -B docs/baselines/veto_response_seasons.py
~~~

100 Classic seasons, 14 rookies, seeds 0–99, disposable databases. For each replacement compare final probabilities with the same pool and both disruption and preferred replacement switched off. Mean movement is total variation, half the sum of absolute probability differences. Peak is the largest individual change. Both use percentage points over contested pools only.

| Situation | Pools | Contested | Changed | Mean movement | Peak |
|---|---:|---:|---:|---:|---:|
| Sole target self-save | 145 | 132 | 132 | 0.88 | 4.52 |
| Sole target saved by another | 145 | 132 | 132 | 0.46 | 2.28 |
| One of two targets escaped | 66 | 42 | 42 | 0.59 | 1.96 |
| Backdoor blocked | 15 | 15 | 15 | 1.33 | 4.40 |
| Backdoor available | 111 | 111 | 111 | 24.02 | 26.79 |
| No setback or preference | 447 | 408 | 0 | 0 | 0 |

These are conditional probability shifts. They do not measure changed winners, veto usage relative to an older build or season balance. The 40% response ceiling, thresholds, risk proxies and threefold preference are provisional tuning choices. The backdoor effect dominates and deserves separate balance review. The broader checklist items remain open.
