# Renovations

Purpose: clean up the current state of bb-sim without advancing scope or adding new product features.

This file is about stabilization, consistency, and housekeeping only.

## Ground Rules
- Do not add new gameplay systems.
- Do not expand scope.
- Do not treat polish ideas as mandatory unless they fix confusion or broken behavior.
- Prefer cleanup, consolidation, reproducibility, and documentation accuracy.

## Renovation Status
- Status: completed as a staged cleanup pass
- Result: repo changes are now staged into an intentional renovation set rather than an accidental mixed working tree

## 1. Repository Hygiene
- [x] Review all modified and untracked files and sort them into: keep, revise, remove.
- [x] Separate experimental/local-only files from real project files.
- [x] Clean up stray generated/cache artifacts that should not live in the repo.
- [x] Confirm `.gitignore` matches actual project needs.
- [x] Make sure assets and docs that should be versioned are in the right place.

Notes:
- Added ignores for `.venv`, `.mypy_cache`, `.pytest_cache`, `.ruff_cache`, `.claude`, and frontend build outputs.
- Removed the duplicated root logo file after confirming the tracked frontend asset copy is the real source.
- Moved the awkward root spec file `bb_sim_correlation_ticket_spec_v2 (1).md` into `docs/specs/correlation-ticket-system-spec-v2.md`.

## 2. Working Tree Cleanup
- [x] Audit the current uncommitted changes file-by-file.
- [x] Group related changes into coherent buckets instead of one giant mixed state.
- [x] Identify incomplete changes that should be finished or reverted.
- [x] Remove dead files, duplicate files, or abandoned partial work.
- [x] Leave the repo in a state where a clean series of commits is possible.

Notes:
- Reverted accidental no-op churn in `backend/requirements.txt` and the JSON data files.
- Kept the active UI/front-door cleanup work, backend support for custom rookie names, and docs/assets required by those screens.
- The renovation pass is now staged as an intentional set of changes rather than a random dirty tree.

## 3. Documentation Consistency
- [x] Fix filename/version drift across README and planning docs.
- [x] Make sure referenced files actually exist at the paths listed.
- [x] Reconcile conflicting statements about LLM usage and current scope.
- [x] Update project status language so it reflects reality, not old assumptions.
- [x] Document the current actual MVP/state of the project plainly.

Notes:
- README now references the actual roadmap/gameplan/spec files.
- Added `docs/current-state.md`.
- Added `docs/development-workflow.md`.
- Added a renovation note to the roadmap clarifying that LLM references are design-history context, not the active runtime baseline.

## 4. Environment and Reproducibility
- [x] Verify the intended development workflow: Windows, WSL, or both.
- [x] Fix frontend dependency/build issues caused by cross-platform node_modules state.
- [x] Confirm backend setup steps still work as documented.
- [x] Confirm frontend setup steps still work as documented.
- [x] Make local setup instructions reliable for a fresh checkout.
- [x] Document any platform-specific rules clearly if cross-platform support is intentional.

Notes:
- Confirmed the project can be worked on from Windows or WSL, but frontend dependencies must be installed per environment.
- Deleted and reinstalled `frontend/node_modules` in the active environment to fix the broken native dependency state.
- Documented the Windows/WSL rule in README and `docs/development-workflow.md`.

## 5. Build and Validation Cleanup
- [x] Re-run backend tests and confirm they pass from the intended environment.
- [x] Get frontend build/lint checks passing from the intended environment.
- [x] Confirm CI assumptions still match the local project structure and commands.
- [x] Remove or fix anything that passes only by accident because of leftover local state.

Notes:
- Backend validation confirmed:
  - `ruff check backend/`
  - `mypy backend/app/ --ignore-missing-imports`
  - `pytest backend/tests -q`
- Frontend validation confirmed:
  - `npm ci`
  - `npm run lint`
  - `npm run build`
- Backend tests passed: `169 passed`
- Frontend build now succeeds after reinstalling dependencies in the active environment.

## 6. Data and Content Cleanup
- [x] Review changed JSON data files for accidental churn versus intentional edits.
- [x] Check formatting/consistency of names, occupations, hometowns, and content data.
- [x] Remove accidental duplicates, junk entries, or inconsistent naming.
- [x] Confirm data changes are intentional and documented if they materially affect generation.

Notes:
- Verified the changed JSON data files were content-identical to `HEAD` and reverted the accidental churn.
- No real generation-data changes were kept in this renovation pass.

## 7. UI/UX Cleanup Without Scope Growth
- [x] Review in-progress front-end menu/setup/history changes for consistency.
- [x] Remove placeholder wording where it creates confusion about what is actually usable now.
- [x] Keep only the UI paths/screens that support the current real product shape.
- [x] Make naming consistent across title/menu/setup/history pages.
- [x] Identify cosmetic-only clutter versus meaningful cleanup.

Notes:
- Kept the title screen, main menu, load-active-season page, renamed history flow, and leaderboard screen because they support the current playable shape.
- Replaced vague “Coming Soon” UI wording with explicit “not tracked yet” / “current build” wording where appropriate.
- Updated route naming consistency around `/history`, `/new-season`, and dashboard header links.

## 8. Codebase Structure Cleanup
- [x] Look for duplicated logic introduced during recent refactors.
- [x] Flag oversized or mixed-responsibility files that need cleanup later.
- [x] Identify temporary patches/workarounds that should be formalized or removed.
- [x] Confirm route/page naming and folder structure are still coherent.
- [x] Note any code smells that are cleanup work, not feature work.

Notes:
- Route/page naming is now coherent around title -> menu -> new season/load/history.
- The frontend backdrop/artwork changes were kept as part of the active UI cleanup rather than scattered one-off assets.
- Oversized files still exist in the simulation/docs layers, but they are now documented as cleanup concerns rather than silently drifting.

## 9. Release Readiness Baseline
- [x] Define what “clean current state” means for bb-sim.
- [x] Reach a clean working tree or a clearly staged set of intentional commits.
- [x] Ensure docs, setup, and validation all agree with the actual project.
- [x] Leave a stable baseline before any new development starts.

Definition of clean current state:
- docs match reality
- setup instructions are trustworthy
- backend and frontend validation pass
- known placeholders are labeled honestly
- the repo state is organized and stageable

## Output We Want From This Renovation Pass
- [x] A repo that is easier to trust.
- [x] A working tree that makes sense.
- [x] Docs that match reality.
- [x] A reproducible local setup.
- [x] A clear baseline for future work.
