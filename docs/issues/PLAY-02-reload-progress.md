# PLAY-02: Reload loses the displayed viewing day

Parent items: PLAY-02, PLAY-09, SAVE-05  
Status: ready-for-agent  
Priority: P1; resuming a spectator season loses the visible playback position  
Owner: BB-Sim implementation work queue  
Discovered: 6 September 2026

Source: HEAD `2eb14db5b1ad2989da77e7687fe2d952e8c93f01` plus the six preserved endgame changes and BASE infrastructure work. Code identities are in the [baseline gate evidence](../../../../baseline-backups/2026-09-06-BASE-03-08/quality/report.json). Environment: Windows 11 build 26200, Python 3.12.10, Node 24.13.1; Codex in-app Chromium.

## Reproduction

1. Start the services with an isolated database and matching local producer key.
2. Create a 14-person default rookie season through New Season, then press End Week.
3. Observe week 1, 13 remaining and day 8 after the action completes. Reload or reopen the dashboard URL.
4. Observe week 1 and 13 remaining persist, but Current day returns to 0 and Current phase says Connected.

Observed in one season and again after reopening the page. Seed: 1751727177; default setup/configuration, no twists. The generated cast/configuration and resulting season are retained locally in `baseline-backups/2026-09-06-BASE-03-08/browser-smoke.db` in the parent workspace. The archive copy is already complete; reproduce the reload symptom after week one in a new disposable season, or use a preserved intermediate fixture during implementation. A seed alone is not claimed to regenerate the exact UI-created cast.

Expected: viewing position and phase survive reload and agree with what has been revealed. Actual: simulation state survives but displayed viewing progress does not. The existing eight-day schedule is a separate RULE contract gap.

## Acceptance

Implement the persistent reveal contract under PLAY-01/02. Verify reload and close/reopen at event, competition, ceremony, day, week and finale boundaries without exposing later outcomes or rerunning a completed simulation. Preserve mode switching and historical viewing. Add executable persistence coverage plus browser evidence before closing this issue.
