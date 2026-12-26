# UI-02: Event expansion exposes implementation payloads

Parent items: UI-01, UI-02, NAR-11  
Status: ready-for-agent  
Priority: P1; the main weekly story is difficult to read  
Owner: BB-Sim implementation work queue  
Discovered: 6 September 2026

Environment/source/save identity: see [the companion playback report](PLAY-02-reload-progress.md). Seed 1751727177, default 14-person rookie season, no twists.

## Reproduction

1. Create a season and End Week once.
2. Open Weekly Timeline, then expand the Day 1 competition.
3. Observe a short HoH result followed by raw JSON containing IDs, raw scores, roll values and probability entries. The surrounding list contains many Relationship Change rows.

Observed once; the saved completed season retains week-one events for inspection. Expected: readable authored events with meaningful detail on demand, following the selected information mode. Actual: implementation data dominates the expanded card. This confirms an existing UI task, not a new scope request.

## Acceptance

Render factual player-facing event summaries and relevant participant/result details. Put permitted numeric drill-down behind an explicit affordance; preserve spoiler boundaries and accessible controls. Verify competition, nominations, veto, eviction and social events without raw object dumps in the normal viewing flow.
