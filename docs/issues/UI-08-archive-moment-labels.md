# UI-08: Legacy key moments lack week labels and curation

Parent items: UI-08, NAR-05, NAR-12  
Status: needs-triage  
Priority: P1; completed-season history is hard to follow  
Owner: BB-Sim implementation work queue  
Discovered: 6 September 2026

Environment/source/save identity: see [the playback report](PLAY-02-reload-progress.md). Seed 1751727177, default 14-person rookie season, no twists; completed fixture remains in the local browser-smoke database.

## Reproduction

1. From the week-one test season, press End Season and wait until week 12 is Complete with two remaining.
2. Open Legacy. The summary shows Jordan Brooks as winner, 12 weeks and 2,604 Key Moments.
3. Select the season. Final standings show Jordan first and Quinn Brooks second; multiple alliance-formation moment rows begin with `W ?`.

Expected: a curated, temporally labelled history that communicates the important decisions and outcome. Actual: a large moment count and missing week labels. One season observed; determine whether missing metadata originates in persisted events, archive aggregation or rendering before fixing it. Do not hide real data to lower the count without a defined curation policy.

## Acceptance

Trace stored event/appearance week ownership through the archive API and UI. Preserve full history access while showing a bounded, factual recap. Verify meaningful week labels and winner/runner-up consistency across ordinary and returning seasons; cover missing legacy metadata with an honest fallback.
