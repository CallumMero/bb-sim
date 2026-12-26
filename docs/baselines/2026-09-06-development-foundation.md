# BASE-03 through BASE-08: Development foundation and QA

Date: 6 September 2026. Implementing assistant review; no independent QA agent was used.

**Complete:** BASE-03, BASE-06, BASE-07 and BASE-08. **Implemented, external verification pending:** BASE-04 and BASE-05. The checklist retains their original acceptance conditions and leaves those two boxes unchecked.

## BASE-03: Frontend installation and browser startup

PASS. Before repair, `npm run lint` failed because `eslint` was not recognised; `npm run build` failed because `tsc` was not recognised. The dependency directory contained Unix-style launchers without Windows `.cmd` launchers. Ranked hypotheses were an install reused across OS boundaries, incomplete installation and unsupported Node. Running `npm ci --no-audit --no-fund` in Windows installed 308 packages and restored 26 Windows launchers. Both original failing commands now pass. No application-source workaround or test exclusion was needed; the real lint/build commands are the regression check.

Started the existing backend on loopback port 18000 with a disposable database and a synthetic guard key; Vite started on port 13000 with matching test URLs/key. Through the in-app Chromium browser: title → menu → setup → 14-person cast → End Week → timeline → End Season → Legacy. Season 1, seed 1751727177, completed at week 12 with Jordan Brooks first and Quinn Brooks second. This smoke journey does not certify Edge/Chrome separately, every pacing mode, suspense, balance or accessibility.

The walkthrough confirmed existing work: [reload progress loss](../issues/PLAY-02-reload-progress.md), [raw timeline payloads](../issues/UI-02-timeline-raw-payload.md), and [uncurated archive/missing week labels](../issues/UI-08-archive-moment-labels.md). These have reproducible local reports rather than being silently accepted as finished gameplay.

## BASE-04: Reproducible versions

Implementation and local QA PASS; clean-machine acceptance remains pending. [toolchain.json](../../toolchain.json) declares Python 3.12.10, Node 24.13.1 and npm 11.8.0. Version files, frontend engines/packageManager/lock metadata, lint/type targets, CI and Docker recipes agree. [Development instructions](../development.md) define installation and intentional updates. Exact checks reject incompatible tools and installed package versions.

Runtime and development locks pin direct and transitive packages. They were installed into two empty venvs, independently of the original developer environment. A separate copy of frontend source, without node_modules, build output or local environment files, installed from the lockfile and passed lint/build. With explicit gate build inputs, all **35 frontend output files match byte-for-byte** between clean source and the working checkout. A local key file caused the first comparison to differ; the gate now overrides build URLs and uses an empty frontend key, with a regression test protecting this behavior.

These are clean dependency/source environments on the same Windows 11 machine, not a fresh OS or remote machine. Docker is not installed here, so its updated recipes were reviewed but not built. Windows and Ubuntu hosted CI are prepared to provide the remaining clean-machine evidence; do not describe that run as passed before it happens.

## BASE-05: Shared local and CI quality gate

Implementation and local QA PASS; hosted execution remains pending. [quality_gate.py](../../scripts/quality_gate.py) records exact HEAD/diff/source hashes, commands, exit codes, timings, logs and JUnit. It fails on a failed command, missing tool or source change during the run. Fresh mypy/test storage is separate from player saves. Two targeted regression tests cover real subprocess failures/missing commands and isolation from player database/local frontend key settings.

The final gate ran in the new development venv:

| Check | Result |
|---|---|
| Exact toolchain and pinned packages | PASS |
| pip dependency consistency | PASS |
| Ruff: backend, scripts, conftest | PASS |
| Fresh-cache mypy: backend/app | PASS; existing diagnostic exclusions still apply |
| Eventkit schema/engine validation | PASS, zero errors |
| Full backend suite | PASS, 324 tests; zero failures/errors/skips |
| Frontend ESLint | PASS |
| TypeScript and Vite production build | PASS |
| Source unchanged during gate | PASS |

[CI](../../.github/workflows/ci.yml) runs this gate on Windows and Ubuntu for pushes/PRs/manual dispatch, adds a runtime-only Windows smoke job and retains evidence/build artifacts. No continue-on-error or test exclusions were introduced. The connected GitHub tool returned HTTP 404/Not Found for the configured `CallumMero/bb-sim` repository. This can mean missing access or an unavailable/renamed repository; it does not prove the repository is deleted. GitHub CLI and Docker are absent here. No remote commit, push, workflow run or branch-protection change was made.

To finish BASE-04/05: make the correct repository accessible, submit the reviewed changes with the six existing edits still separately attributable, run the prepared workflow on fresh runners, resolve any platform failures, and link the successful run/artifact identities. Verify required checks before release integration. The local report is not a substitute for that evidence.

## BASE-06: Runtime and developer dependencies

PASS. [Runtime lock](../../backend/requirements-runtime.txt): 22 packages; [developer lock](../../backend/requirements-dev.txt): 14 additional packages. The compatibility requirements entry point includes the developer lock. Docker's backend install selects the runtime lock. Standard Uvicorn HTTP and the explicit WebSocket dependency replace the unnecessary accelerator/reloader extras; no gameplay feature was removed.

The empty runtime venv contained no pytest, httpx, mypy, Ruff or OpenAI SDK. [runtime_smoke.py](../../scripts/runtime_smoke.py) checked the runtime versions, validated templates, launched the actual HTTP server, created a seed-20260906 12-person season and completed it with winner ID 7 at week 10. Player-package/launcher assembly, offline checks and installer QA remain SHIP work.

## BASE-07: Current documentation

PASS. README, current-state, development workflow and MEMORY now distinguish implemented foundations, current test evidence and remaining release contracts. Stale 35-template counts and pending leaderboard/profile/background claims were corrected; the current count is 77 templates including six development twist entries. The absent `backend/app/llm/` directory was checked before removing active stub-cleanup advice. Historical roadmap/gameplan/phase/alliance plans have explicit status banners.

Windows setup now uses the pinned developer lock and npm ci; the configured frontend port is 3000. Documentation explains backend root `.env` versus `frontend/.env.local`, version updates, local/CI evidence and the separate runtime installation. Historical evidence remains dated rather than being rewritten to claim it passed newer checks.

## BASE-08: Issue and evidence conventions

PASS. [Local tracker rules](../agents/issue-tracker.md), [triage states](../agents/triage-labels.md), [domain-doc rules](../agents/domain.md) and an [issue template](../issues/TEMPLATE.md) extend the user's existing checklist workflow. Parent-workspace AGENTS.md links them. Reports use stable checklist IDs, impact, source identity, seed/configuration, starting state, exact actions, observed/expected results and acceptance evidence. Three real browser findings exercise the convention; no external issues/messages were published.

## Evidence and final preservation check

Local evidence is outside the app repository under `baseline-backups/2026-09-06-BASE-03-08/` in the parent workspace:

- [Final quality report](../../../../baseline-backups/2026-09-06-BASE-03-08/quality-final/report.json), [pytest output](../../../../baseline-backups/2026-09-06-BASE-03-08/quality-final/pytest.log), [JUnit](../../../../baseline-backups/2026-09-06-BASE-03-08/quality-final/pytest.xml).
- [Build comparison](../../../../baseline-backups/2026-09-06-BASE-03-08/build-comparison.json), [clean build log](../../../../baseline-backups/2026-09-06-BASE-03-08/frontend-clean-build.log), [runtime smoke log](../../../../baseline-backups/2026-09-06-BASE-03-08/runtime-smoke.log).
- [Browser and preservation observations](../../../../baseline-backups/2026-09-06-BASE-03-08/local-qa.json); the disposable browser database retains the generated cast and completed season.

Original HEAD is still `2eb14db5b1ad2989da77e7687fe2d952e8c93f01`. The six pre-existing gameplay/content files and original player database match BASE-01 SHA-256 values. This work changes development infrastructure, tests for that infrastructure, dependency installation and documentation. Final reporting/checklist edits follow the gate and receive separate structural/link QA; no runtime source change is covered by that exception.

The next game-development work is the existing focused endgame tests and safe-state/playback contracts. BASE-04/05 remain explicit M0 verification dependencies, so GATE-00 stays open.
