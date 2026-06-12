# Playthrough Notes - Round 1

## Source
Captured from user playthrough feedback on 2026-03-29.

## Confirmed Issues
- Front page surfaced non-playthrough season entries in "Recent Seasons".
- Setup flow felt too technical (seed, veteran drafting, raw archive/roster language).
- Needed game-style front door flow (title screen -> menu -> mode pages).
- Needed editable houseguest names during new season setup.
- Needed clearer universe history presentation and leaderboard entry point.

## Implemented In This Pass
- [x] Added title screen with animated "Click to Continue".
- [x] Added main menu with 3 choices:
  1. Play New Season
  2. Big Brother Legacy
  3. Load Active Season
- [x] Added dedicated "Load Active Season" page that only shows active seasons with progress (`current_week > 0`).
- [x] Reworked New Season page:
  - Min/max houseguest count 12-18 with clamp behavior
  - Removed seed control
  - Added editable houseguest name profiles
  - Added Twists panel locked to "No Twists" for the current cleanup baseline
- [x] Added backend support for custom rookie names at season creation.
- [x] Reframed Universe page as "Big Brother Legacy" and added rotating leaderboard highlight panel.
- [x] Added dedicated Leaderboards page with searchable tabs and explicit "not tracked yet" messaging for metrics that do not exist yet.
- [x] Added `frontend/src/assets/artwork/` with logo and README.

## Follow-Up Enhancements
- [x] Add real HoH/PoV/day tracking metrics for full leaderboard categories. (2026-06-11: migration 009 + post-season aggregates; all leaderboard tabs live)
- [x] Add rich roster profile cards in Leaderboards (click -> profile modal/page). (2026-06-11: shared RosterProfileCard; modal in Leaderboards, replaces the raw JSON dump in Big Brother Legacy)
- [ ] Add media-backed moving room backgrounds (video/image sequences) once assets are provided.
- [ ] Refine copy/naming on "Big Brother Legacy" based on branding preference.

## Asset Request (for cinematic room background)
Needed from user:
- 3-8 background clips or stills of BB-style rooms/backyard.
- Preferred style: resolution >= 1920x1080, landscape, subtle motion loop-friendly.
- Optional direction: warm vs cool color tone and desired blur strength.
