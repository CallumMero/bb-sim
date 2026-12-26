# Current State

Updated 26 December 2026. The [release scope](release-scope.md) and [completion checklist](product-completion-checklist.md) supersede older roadmap status claims.

## December 2026: rules, rewind, viewing and story

- **Rules (version 2):** new seasons have 12 to 18 houseguests, exactly seven jurors (3rd to 9th), one final-three HoH open to all three, no final-three veto and one weighted eviction vote. Existing seasons keep the rules they started with. Evicted houseguests now leave their alliances.
- **Rewind:** restore points hold all season-local state, and continuing after a rewind matches an uninterrupted season. Finished seasons, and restore points made before this change, are refused with an explanation.
- **Viewing:** one saved position per season drives every control. The API and WebSocket reveal nothing past it, including careers and Legacy.
- **Story:** the timeline shows readable moments. Narration fixes cut generic fallback lines from about 93% to about 7% in a 12-season sample. Release content is 155 of 330 templates.
- **Saves:** a database is copied beside itself before any upgrade.

Verified with 630 backend tests, lint, typing, template validation, a frontend build and browser playthroughs. Checklist boxes have not been ticked: their acceptance criteria need a separate review.

Still open: about 175 templates, attribute hiding by viewer mode, the producer queue, blocking twists in the API and producer panel, balance review, accessibility and the Windows package. The sections below describe the September baseline.

## September 2026 baseline

## Implemented foundations

- Probability-based Python engine, SQLite saves, FastAPI/WebSocket services and React/TypeScript UI.
- Cast creation, weekly simulation, jury/winner resolution and persistent universe aging, reputation and histories.
- Group alliances with stability, relationship simulation, career/leaderboard metrics and rich roster profiles.
- Cinematic image backgrounds, setup, dashboard, history, leaderboard and resume screens.
- Authored event engine and validation/preview/coverage toolkit. Current inventory: 77 templates across ten categories, including six development twist templates. Reachability and editorial quality are separate checks.

## Verification and development changes

The [latest foundation QA](baselines/2026-09-06-development-foundation.md) records a passing final local gate with 324 tests, fresh-cache typing, lint, template validation and frontend build. BASE-03/06/07/08 are complete; BASE-04/05 await clean-machine/hosted-CI acceptance because the connected GitHub account cannot access the configured repository.

BASE-02 repaired jsonschema; the existing backend suite passed 322 tests. BASE-03 rebuilt frontend dependencies with Windows npm ci: lint and production build passed. A disposable 14-person season was created and advanced through the browser, completed using End Season, then displayed its winner and final standings in Legacy. This is a smoke walkthrough, not all-paces or external-player acceptance.

Python 3.12.10, Node 24.13.1 and npm 11.8.0 are now declared consistently. Runtime and development dependency locks are separate. The [development guide](development.md) defines fresh installs, updates and the shared local/CI gate. A clean runtime-only venv validated templates, served HTTP and completed a seeded season without developer tools or the OpenAI SDK. CI workflow execution on hosted machines and player packaging require their own evidence; do not infer them from local results.

The six original uncommitted endgame code/content edits remain preserved and separate from this baseline work. They have not been accepted as balanced merely because the suite runs.

## Remaining player-facing work

- Legacy can still show very long key-moment lists.
- Integrate returning-cast setup, producer queues/provenance, information filtering and no-twist enforcement.
- Verify narrative signals/reachability before expanding content; tune balance using reproducible reports and full-season reading.
- Finish onboarding, accessibility, naming/assets, reliable saves and an installable offline Windows package.

## Historical material

The LLM track is retired and `backend/app/llm/` is absent in the inspected checkout. No stub-deletion action is needed. Leaderboard metrics, roster profiles and background files already exist; older notes listing them as pending describe earlier work. The first release defers twists, hosted service, human-controlled play and the full arc director. Six twist templates remain development inventory, not a supported release promise.

Next work is governed by the checklist's current unchecked items and milestone gates. Do not use this summary to bypass their acceptance criteria.
