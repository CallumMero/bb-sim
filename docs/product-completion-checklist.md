# BB-Sim: Product Completion Plan and Release Checklist

**Originally prepared:** 6 September 2026<br>
**Perspective:** Lead developer and game-design lead  
**Checklist status:** All SCOPE items and BASE-01/02/03/06/07/08 complete. BASE-04/05 are implemented and locally verified; clean-machine/hosted-CI acceptance remains open. Completion evidence is recorded in section 22.<br>
**September baseline:** Commit `2eb14db`, plus the six pre-existing modified files described below.<br>
**Purpose:** Turn the existing simulator into a coherent, reliable, enjoyable product with a finish line that can be checked off.

## Implementation roadmap

**Planning update · 26 December 2026 · [Reviewed revision](https://github.com/CallumMero/bb-sim/commit/c8f608133a0731529c81985ea017ffb8adccf97d)**

**Start with RULE-07.** Can a more perceptive HoH distinguish a threat from a neutral candidate? Measure the final nomination odds before changing any constants. Then verify that a season still plays, saves and rewinds correctly. Balance experiments depend on that foundation.

The [December status report](current-state.md) records Classic v2, unified viewing, rewind and story improvements, including 630 backend tests. Compare that evidence with each open criterion before scheduling new code. Sections 1–3 retain the September assessment. [Release scope](release-scope.md) governs the product, section 19 defines milestone exits and section 22 records acceptance.

| Order | Work and dependencies | Evidence needed to move on |
|---|---|---|
| 1 · Reproduce | RULE-07/08 and BAL-01/02. Capture nomination probabilities on the current build. In parallel, verify BASE-04/05 on a clean machine and hosted CI. | A repeatable comparison for each suspected defect, plus an explicit record of any environment gaps. |
| 2 · Protect the season | RULE, SAVE, REL and PROD. Test eligible players, veto replacements, tie handling, final three, seven jurors and one winner. Check transaction failures, retries and old saves. | For 12–18 guests, account for every eviction. Compare uninterrupted and restored runs from the same cast and seed. Pass the M1 criteria before relying on batch results. |
| 3 · Prove a playable season | PLAY, UI and PROD. Exercise every viewing pace, hidden attributes, resume and Legacy. Queue interventions only at legal future boundaries. Reject twists via API and UI in Classic. | A browser walkthrough from cast to finale, including reload and rewind. Check API and live messages for spoilers. Record the M2 result. |
| 4 · Measure and tune | BAL-03–12 can start after M1. Run the paired experiments below. In parallel, validate NAR and TOOL before expanding CONTENT from the reported 155 to 330 release templates. | A reproducible balance comparison, reviewed seasons and evidence that the story accurately describes the game. Complete M3 after the viewing contract settles. |
| 5 · Ship locally | After M2 and M3, complete ACCESS, REL, SHIP and QA. Exercise large saves, recovery and the offline Windows 11 ZIP in Edge and Chrome. | M4 beta feedback resolved. Repeat regression on the exact frozen package, record its hash and recovery results, then apply M5 and section 21. Publication needs separate approval. |

**First implementation details** are in [the first fix and balance plan](#first-fix-and-balance-plan). [Future simulation research](#future-simulation-research) stays outside the first release.

### How to deliver a fix

Use one [local issue](issues/TEMPLATE.md) per observable problem under an existing ID. Follow the [tracker](agents/issue-tracker.md) and [branch workflow](development-workflow.md). The implementer owns the reproduction and patch. The reviewer reruns the scenario. Cal decides changes to game design.

1. **Triage.** Record who is affected, severity, owner and status. Include revision, environment, rules version, seed, exact cast, starting state and frequency. Keep private saves outside Git. State expected and observed results side by side.
2. **Specify the test.** Give one failing case, one unaffected control and a measurable pass condition. Link the rule or decision that establishes intent. Use `ready-for-human` if the intended outcome is unclear. Use `ready-for-agent` when the case is actionable.
3. **Isolate the cause.** Trace inputs through modifiers, floors, normalisation, selection and persistence. Record the earliest divergence. List affected files, save compatibility, dependencies and how to undo the change.
4. **Implement one change.** Start from current main on a dedicated branch. Include the regression test with the fix. Keep tuning and unrelated refactors separate. Identify the parent ID in the commit and PR.
5. **Verify and close.** Rerun the original case and controls, then the [quality gate](development.md). Record commands, revision, results and residual risks. Wait for all three GitHub checks and Cal’s approval before squash merge. Verify the merged result before closing the issue. If it fails, keep it open and correct or revert the patch. Check the parent only when all its criteria have evidence in section 22.

This workflow adapts [GitLab’s reproducible bug reports](https://docs.gitlab.com/user/project/description_templates/), [Google’s guidance on small changes](https://google.github.io/eng-practices/review/developer/small-cls.html) and [Microsoft’s verification and closure process](https://learn.microsoft.com/en-us/azure/devops/boards/backlogs/manage-bugs?view=azure-devops).

## 1. Executive assessment

BB-Sim has most of the systems needed for a compelling spectator simulation. A season can generate a cast, resolve social and strategic decisions, crown a winner, and update a persistent universe. The largest remaining challenge is making these systems work together as a dependable game experience: readable drama, meaningful choices about how to watch, believable season variety, trustworthy saves, and a release that another person can install and use.

The current implementation is stronger than several status documents suggest. Leaderboard metrics, rich roster profiles, image backgrounds, multi-member alliances, and the event-authoring toolkit already exist. These should be integrated, validated, and polished rather than rebuilt from outdated notes.

Conversely, completed sections in the old implementation gameplan do not establish release readiness. The deeper review identifies gaps in playback state, rewind completeness, narrative reachability, frontend integration, and packaging. These need explicit acceptance evidence.

**Lead recommendation:** deliver a complete local spectator game first, retaining deliberate producer interventions and the persistent universe. Prioritise state integrity and spoiler-safe viewing before mass content production. Finish the existing endgame tuning through measurement. Expand authored content only after the tools can prove it is reachable and accurate. Freeze scope before the release-candidate phase.

This document began as a planning artifact. The user subsequently instructed execution beginning with the first item. Checked decisions record the direction selected during that work; unchecked recommendations remain open. “Complete” means the accepted product promise is fulfilled, not that every expansion in the historical roadmap has shipped.

## 2. How to use the checklist

Every release task has a stable ID, a release classification, a priority, and a completion criterion. Check a box only when its criterion has been demonstrated. Existing code is a starting point, not automatic completion evidence. Future-backlog entries are intentionally unscoped ideas and need full acceptance criteria before promotion into the release.

**Navigation:** sections 3–5 establish evidence and scope; 6–9 cover rules, balance, playback and saves; 10–12 cover narrative and content; 13–16 cover interface, accessibility, producer features and reliability; 17–18 cover packaging and QA. Use sections 19 and 21 for milestone and final acceptance reviews, and section 22 to record completed work. The gate and acceptance checkboxes summarise other tasks rather than representing additional feature work.

| Classification | Meaning |
|---|---|
| **D** | Product or technical decision. Resolve before dependent implementation. |
| **R** | Required for the recommended local first release. |
| **C** | Conditional requirement, mandatory if its feature or distribution route is selected. |
| **F** | Future expansion, explicitly outside the recommended first-release gate. |

| Priority | Meaning |
|---|---|
| **P0** | Protects data, core rules, coherent playback, or the ability to build and verify. |
| **P1** | Required game experience, integration, narrative quality, or release reliability. |
| **P2** | Lower urgency finishing work or a bounded expansion; classification still determines whether it blocks release. |

**Evidence rule:** for each completed item, record owner, completion date, commit or artifact, verification method, and any accepted limitation in the completion ledger in section 22. A task containing several acceptance conditions is complete only when all are met. A conditional task may be closed as “out of scope” only with a recorded scope decision, removal of conflicting UI/promises, and no effect on required paths. Do not silently delete deferred work.

**Suggested ownership roles:** product/game-design lead, simulation engineer, frontend engineer, narrative designer, and QA/release owner. One person may fill several roles. These are accountability roles, not staffing assumptions or instructions to create agents.

## 3. Evidence baseline and confidence

### 3.1 What was verified in this review session

| Area | Evidence | Interpretation |
|---|---|---|
| Backend tests | 321 passed, 1 failed in the full run after allowing pytest to use its temporary directory | The failure is the real-library validation test reporting missing `jsonschema`; no other tests failed in that run. |
| Backend lint | Ruff passed | Under the repository's configured rules. |
| Backend typing | Fresh-cache mypy passed for 68 application files | Several diagnostic categories are disabled in `pyproject.toml`; this is not proof of full type safety. |
| Frontend | Normal npm lint/build commands could not locate ESLint/TypeScript; direct-entrypoint attempt was stopped without a completed result | Build and browser behaviour are not newly verified. Repair the environment before assessing source regressions. |
| Narrative inventory | 77 templates in 10 categories | Count includes the five new uncommitted endgame templates. |
| Eventkit lint | No duplicate IDs, detected contradictory conditions, or near-duplicate text; 27 single-use tags | Informational checks do not establish production reachability, factual accuracy, or variety. |
| Working tree | Six pre-existing modified files | `alliances.py`, `voting.py`, `weekly_loop.py`, `test_season.py`, and alliance/eviction event JSON. |
| UI/assets | Image backdrop implementation and assets exist; setup, dashboard, profiles, archive and leaderboard pages exist | Source inspection, not a completed visual playthrough. |

The initial sandbox test errors were temporary-directory permission failures. They were resolved by rerunning the suite with access, and are not counted as 111 application defects. No fresh dependency installation, browser acceptance run, Docker run, statistical balance campaign, or exhaustive save audit was completed during this planning task.

### 3.2 Findings that change the completion plan

| Finding | Evidence status | Consequence |
|---|---|---|
| Endgame tuning weakens alliance protection, increases campaign influence and threat targeting, and adds fracture pressure | Confirmed in working diff | Needs focused behaviour tests and distribution-based balance review, not just the changed integration-test seed. |
| “Competition competitiveness dial” is `COMPETITION_SKILL_EXPONENT = 3.0` | Confirmed in `competitions.py` | It is an internal tuning constant, not an implemented player-facing setting. |
| Fine-grained pacing reveals an already simulated week and stores separate cursors in app memory | Confirmed in `routes_season.py` | Define and persist a unified viewing position; audit all panels and messages for spoilers and restart behaviour. |
| Snapshot payload omits standalone jury-perception, drift-ledger and global-universe tables; restore deletes jury respect/bitterness | Confirmed in `season_manager.py` | Full causal rewind is not established by current snapshot tests; audit table-by-table and choose a safe completed-season policy. |
| Alliance/betrayal events can have null `week_id`; narration sweep considers un-narrated null-week events across the season | Confirmed in `weekly_loop.py` | Fix temporal ownership and suppression handling so old beats cannot surface as current events. |
| New alliance-exposure template is excluded by normal dramatic narration routing | Confirmed | Decide whether to narrate selected exposures or retire those templates from production coverage. |
| New eviction text claims a temporary coalition from only phase, threat and vote-style conditions | Confirmed | Either add evidence for the claim or rewrite the text to describe only the actual outcome. |
| Eventkit coverage tests one condition at a time with incomplete context | Confirmed in `cmd_coverage` | Its “black holes” are authoring hints, not proof of missing runtime coverage; add full scenarios and observed usage. |
| Alliance stability is returned by the generic alliance API row payload but absent from the frontend Alliance type/card | Confirmed in relationship routes and frontend files | Add intentional frontend consumption/visibility and explain stability versus integrity; do not rebuild backend persistence. |
| Load Active Season excludes every season with `current_week == 0` | Confirmed in `LoadActiveSeason.tsx` | Distinguish unwanted test records from a genuine new game that the user closes before the first week. |
| Double eviction uses a random quick HoH, nominations and immediate vote without a veto; its vote calls omit the new house-size argument | Confirmed in twist module | Treat supported twist rules and common decision paths as unfinished integration work. |
| Docker frontend builds before Compose supplies runtime `VITE_*` values; no producer-key build wiring is shown | Confirmed configuration; container behaviour not exercised | Verify the shipped browser's actual configuration and mutation access; do not assume Compose is ready. |

Source-confirmed omissions are not all reproduced player-visible bugs. Tasks below require reproduction where impact depends on execution paths. Targets and thresholds below are proposed product gates, not measured current performance or claims of industry standards.

## 4. Define the product promise before adding scope

The complete experience should be: start the game, create or draft a memorable cast, follow a season at a chosen pace, understand the important moves, finish with a satisfying result, and return to a universe that remembers what happened.

- [x] **SCOPE-01 [D/P0] Confirm the first-release audience and delivery route.** Completed 2026-09-06: one local user; Windows 11 x64 with Edge/Chrome stable desktop targets; bundled ZIP/launcher; per-user local saves; offline first launch/core play after download. Audience, support boundaries and inactive hosting requirements are recorded in the [decision and QA evidence](decisions/2026-09-06-first-release-audience-and-delivery.md). Packaging/platform implementation remains open under SHIP and QA tasks.
- [x] **SCOPE-02 [D/P0] Approve the playable season contract.** Completed 2026-09-06: Classic, 12–18 guests, seven jurors, final two, one final-three HoH and no final-three veto. Eligibility, weighted tie-breaks, jury/round arithmetic, compatibility differences and QA are recorded in the [rules contract](decisions/2026-09-06-release-game-design.md#scope-02-playable-season-contract). Rule implementation remains open.
- [x] **SCOPE-03 [D/P0] Approve spectator and producer boundaries.** Completed 2026-09-06: persistent reveal position; interventions queue for the next unsimulated boundary; conditional nominations cannot replace an actual HoH; applied changes retain provenance. Every control and failure case has an [effective-time policy and QA record](decisions/2026-09-06-release-game-design.md#scope-03-spectator-and-producer-boundaries). Queue/projection implementation remains open.
- [x] **SCOPE-04 [D/P1] Decide the supported twist set.** Completed 2026-09-06: No Twists in the first release; all five modules retained as deferred development work. Unified UI/API/import/documentation policy, enforcement owners and QA are in the [twist decision](decisions/2026-09-06-release-game-design.md#scope-04-first-release-twist-policy). Runtime enforcement is required and remains open; TWIST and CONTENT-06 conditions are inactive.
- [x] **SCOPE-05 [D/P1] Confirm returning-cast support for release.** Completed 2026-09-06: rookie-only, mixed and all-returning casts; completed-appearance eligibility, active/deceased/duplicate checks, retirement deferral and identity persistence are specified and reviewed in the [casting contract](decisions/2026-09-06-release-game-design.md#scope-05-returning-casts-and-identity). Draft integration remains open.
- [x] **SCOPE-06 [D/P1] Set visible and hidden information rules.** Completed 2026-09-06: TV Viewer/Feed Viewer/Producer expose 6/13/18 attributes; exact bonuses and hidden stats are Producer-only; all modes respect the reveal cursor. The shared [UI/API information matrix and QA](decisions/2026-09-06-release-game-design.md#scope-06-information-visibility) covers profiles, relationships, threat, history and diagnostics. Filtering implementation remains open.
- [x] **SCOPE-07 [D/P1] Freeze narrative ambition.** Completed 2026-09-06: The Week story-first view, explain-only authored narration, factual callbacks and finale recap; 330 non-twist templates as the planning target; full arc director deferred. Screen hierarchy, exposure policy, quality rubric and QA are in the [narrative contract](decisions/2026-09-06-release-game-design.md#scope-07-narrative-and-broadcast-experience). Content/UI work remains open.
- [x] **SCOPE-08 [D/P1] Resolve release branding and content boundaries.** Completed 2026-09-06: BB-Sim title, Legacy archive, adult editorial audience, non-graphic adult romance/conflict and off-season mortality. Copy/art brief and QA are in the [branding decision](decisions/2026-09-06-release-game-design.md#scope-08-branding-audience-and-content-boundaries). UI copy updates and public asset/name clearance remain open.
- [x] **SCOPE-09 [R/P1] Publish the accepted release-scope matrix.** Completed 2026-09-06: the [release-scope matrix and final QA record](release-scope.md) map included capabilities and historical promises to owning tasks or explicit deferrals. All twelve conditional items are identified as inactive. Source links, task references, arithmetic and scope-only completion status were checked; implementation remains open.

**Selected release contract:** [audience/delivery](decisions/2026-09-06-first-release-audience-and-delivery.md), [game-design decisions](decisions/2026-09-06-release-game-design.md) and [release-scope matrix](release-scope.md). All twelve conditional items are inactive: CONTENT-06, TWIST-01 through TWIST-06, SHIP-04 and HOST-01 through HOST-04. They remain unchecked. No-twist UI/API enforcement, compatibility handling and honest release claims are required work, not deferred alongside the twist modules.

## 5. Establish a reproducible development baseline

**Lead concern:** unreliable tooling produces false confidence and wastes time diagnosing environment failures as gameplay failures. Restore the smallest dependable build before touching balance.

- [x] **BASE-01 [R/P0] Preserve and identify the starting state.** Completed 2026-09-06: full HEAD, combined/staged/unstaged diffs, a separate patch for the six pre-existing modifications, exact working copies and a consistent local SQLite backup are preserved. Isolated code/save recovery, checksums, integrity and foreign-key checks passed. See the [baseline, attribution, recovery instructions and QA](baselines/2026-09-06-starting-state.md). Original gameplay/content files and save bytes remain unchanged; schema-8 compatibility and dependency repair remain open.
- [x] **BASE-02 [R/P0] Repair the Python environment from declared requirements.** Completed 2026-09-06: installed the declared requirements into the Windows venv, adding jsonschema and four dependencies without changing existing package versions. Full backend pytest: 322 passed, zero failures/errors/skips, including the formerly failing validation test. Eventkit validate: zero errors; pip check: no conflicts. Commands, package inventory, delivery sanity check and source/save preservation QA are in the [environment repair evidence](baselines/2026-09-06-python-environment.md). Python/CI version reconciliation remains BASE-04.
- [x] **BASE-03 [R/P0] Rebuild frontend dependencies in the active OS environment.** Completed 2026-09-06: npm ci restored the missing Windows launchers; normal lint/build passed. The app started and a disposable 14-person season reached its finale and Legacy through the browser. [Repair, walkthrough and QA](baselines/2026-09-06-development-foundation.md#base-03-frontend-installation-and-browser-startup). Gameplay/UX findings remain separate open issues.
- [ ] **BASE-04 [R/P0] Define reproducible runtime/dependency versions.** Reconcile README, Python environments, CI and Docker; lock or constrain backend dependencies with an update procedure. Done when a clean machine reproduces the same build and Node/Python requirements are checked against the installed packages.
  Progress 2026-09-06: versions and locks aligned; two fresh venvs and a clean source/frontend install pass locally, with 35 identical frontend artifacts. Fresh-machine acceptance remains pending; GitHub repository access returned 404. [Implementation and exact remaining verification](baselines/2026-09-06-development-foundation.md#base-04-reproducible-versions).
- [ ] **BASE-05 [R/P1] Make CI the actual quality gate.** Run backend tests, lint, fresh-cache typing, frontend lint/typecheck/build and template validation on proposed releases. Done when failures fail the job and the tested commit is identifiable.
  Progress 2026-09-06: shared local/CI runner implemented; all eight check stages pass locally, including 324 tests and failure/isolation regression coverage. Windows/Ubuntu workflow and artifacts configured. Hosted run/required-check verification remains pending repository access. [QA and remaining step](baselines/2026-09-06-development-foundation.md#base-05-shared-local-and-ci-quality-gate).
- [x] **BASE-06 [R/P1] Separate runtime and developer dependencies where useful.** Completed 2026-09-06: 22 runtime packages plus 14 developer additions locked separately; backend package recipe selects runtime only. An empty runtime venv validated templates and completed a seeded season over HTTP without developer tools or OpenAI installed. [Dependency boundary and QA](baselines/2026-09-06-development-foundation.md#base-06-runtime-and-developer-dependencies). Launcher/installer acceptance remains SHIP work.
- [x] **BASE-07 [R/P1] Reconcile project documentation.** Completed 2026-09-06: current-state, README, development instructions and MEMORY updated; historical plans labelled; implemented metrics/profiles/backgrounds and 77-template inventory distinguished from open release work. Verified absent LLM stubs before removing active cleanup advice; npm instructions preserve the lockfile. [Documentation review](baselines/2026-09-06-development-foundation.md#base-07-current-documentation).
- [x] **BASE-08 [R/P1] Set issue and evidence conventions.** Completed 2026-09-06: local issue/status/domain conventions and template added; source/seed/config/state/reproduction/impact/acceptance required. Three observed browser issues exercise the format and link preserved state/evidence. [Conventions and QA](baselines/2026-09-06-development-foundation.md#base-08-issue-and-evidence-conventions). No external issue publication implied.

## 6. Complete and validate the core season rules

**Primary files:** `weekly_loop.py`, `season_manager.py`, `competitions.py`, `nominations.py`, `voting.py`, `jury_perception.py`, models and season tests.

- [ ] **RULE-01 [R/P0] Build a phase/eligibility test matrix from SCOPE-02.** Include premiere, ordinary weeks, jury entry, final five/four/three/two and completion. Done when every supported phase specifies eligible competitors, nominees, voters, power users and next state.
- [ ] **RULE-02 [R/P0] Audit HoH and competition participation.** Check outgoing-HoH exceptions, unique participants, inactive-player exclusion and category selection. Done when all edge cases in the approved format pass and stored probabilities match the eligible cast.
- [ ] **RULE-03 [R/P0] Verify nomination and veto invariants.** Cover self-save, ally save, no use, backdoor, unavailable replacement, tiny-house conditions and producer nominations. Done when no protected/ineligible player can be nominated and final nominees are unique, valid and reflected consistently everywhere.
- [ ] **RULE-04 [R/P0] Verify eviction counts and ties.** Test voter exclusion, jury membership, unanimous/close/blindside classifications, tie-break display and finish positions. Done when each ballot and tie-break has a traceable rule and UI totals agree with persisted votes.
- [ ] **RULE-05 [R/P0] Verify final-stage progression through every control.** Advance event, competition, ceremony, day, week, skip-weeks and end-season must reach the agreed finale without getting stuck at the weekly threshold. Done when the winner is crowned exactly once through each applicable route.
- [ ] **RULE-06 [R/P1] Make jury decisions understandable and bounded.** Test respect, bitterness, relationship influence, speeches if supported, perception decay and the last-juror tie rule. Done when probabilities remain valid and a viewer can inspect a factual explanation without requiring one particular winner.
- [ ] **RULE-07 [R/P0] Audit probability contracts across systems.** Check finite non-negative tickets, normalisation, floors, zero/negative inputs, single-option cases and impossible floor totals. Done when the supported cast sizes have valid distributions and displayed probabilities describe the actual selection.
- [ ] **RULE-08 [R/P1] Verify modifiers and personality drift.** Cover application, stacking, expiration, caps, evicted players, weekly boundaries and career carryover. Done when state changes affect intended attributes exactly once and their explanations identify the source.
- [ ] **RULE-09 [R/P1] Reconcile duplicated decision paths.** Inventory CLI, API, full-season runner and twist-specific nomination/voting/competition logic. Done when shared rules either use a common implementation or have documented, regression-tested differences.
- [ ] **RULE-10 [R/P1] Document the final playable rules in player language.** Explain deviations from expected show rules, days-inside convention and the role of randomness. Done when a first-time tester can understand an eviction and finale without reading code.
- [ ] **RULE-11 [R/P1] Verify social and showmance lifecycle rules.** Cover directional relationship changes, bonding, arguments, reconciliation, showmance formation/ending, current partner references and inactive-houseguest exclusion. Done when interactions follow approved eligibility rules, consequences persist once, and narration cannot describe an ended or one-sided relationship as a continuing mutual partnership.

## 7. Finish the current endgame and alliance work

**Design intent:** early groups should create social structure; the late game should create pressure without forcing every loyal alliance to collapse. Comp strength should matter while preserving viable social and strategic paths.

- [ ] **BAL-01 [R/P0] Review the tuning included in `c8f6081` as one bounded change.** Document the house-size ramps, campaign weighting, alliance multiplier decay, threat bonus and fracture pressure, including when each is zero or maximal. Done when the intended before/after behaviour is clear and no narrative claim is used as proof of a gameplay mechanic.
- [ ] **BAL-02 [R/P0] Add focused endgame behaviour tests.** Hold other inputs constant and compare early versus late votes, loyal versus disloyal voters, stable versus fragile alliances, high versus low threat, and strong versus weak campaigns. Done when tests prove direction, bounds and early-game compatibility without requiring a particular random outcome.
- [ ] **BAL-03 [R/P1] Replace fragile lifecycle proof with controlled scenarios.** Keep seeded integration seasons, but add fixtures that intentionally exercise alliance formation and dissolution. Done when changing a seed is not the only evidence that a changed alliance rule works.
- [ ] **BAL-04 [R/P1] Verify alliance formation across sizes two through six.** Measure actual formation by size, recruitment gates, duplicate membership sets, evicted members and the three-alliance-per-person cap. Done when large alliances occur under plausible conditions and caps hold across formation, departure and splitting.
- [ ] **BAL-05 [R/P1] Reconcile strength, stability, integrity, secrecy and fracture risk.** Define what each value means and ensure signals do not unintentionally count the same pressure several times. Done when formulas, persistence, narrative labels and inspector descriptions agree.
- [ ] **BAL-06 [R/P1] Verify betrayal/departure/split consequences.** Track member histories, relationship changes, threat, alliance status and later voting protection. Done when departing or evicted members cannot retain inappropriate alliance benefits and surviving groups remain valid.
- [ ] **BAL-07 [R/P1] Review competition sharpening as a tuning parameter.** Measure the effect of exponent 3.0 alongside floors, category weights and fatigue. Done when the selected value is justified by results. A player-facing difficulty control is conditional scope, not implied by the existing constant.
- [ ] **BAL-08 [R/P1] Build a reproducible batch-simulation report.** Use fixed seed/configuration manifests and isolated test databases. Record archetype wins, comp concentration, vote margins, alliance sizes/lifetimes, betrayals by phase, nomination repetition, threat survival and season duration. Done when baseline and candidate builds can be compared on the same inputs.
- [ ] **BAL-09 [R/P1] Establish statistical acceptance ranges before tuning to them.** Start with 100 exploratory seasons per principal cast configuration; investigate variance and expand samples for uncertain or rare outcomes. Done when thresholds have a written design rationale and uncertainty is reported. Do not force equal archetype win rates or guarantee drama every week.
- [ ] **BAL-10 [R/P1] Test adverse cast compositions.** Include all-high-loyalty, many manipulators, low social ability, veteran-heavy and uneven competition casts. Done when the season completes, plausible variation remains, and no positive-feedback loop makes one stat or position effectively unbeatable.
- [ ] **BAL-11 [R/P1] Conduct human balance review alongside metrics.** Read at least ten complete season reports across normal and unusual casts. Record where decisions feel earned, opaque, repetitive or contradictory. Done when priority complaints have a fix or an accepted design explanation.
- [ ] **BAL-12 [R/P1] Land the approved tuning with evidence.** Separate gameplay and content commits where that improves review. Done when targeted tests, full regression results and before/after balance summaries reference the same final implementation.

## 8. Make pacing truthful, coherent and spoiler-safe

The current design can keep simulating a full week in advance. It then needs a separate persisted viewing state and a consistent projection of the house at that point. If producer actions must change an unrevealed part of an already computed week, that is a different implementation cost and must be explicitly resolved.

- [ ] **PLAY-01 [D/P0] Choose the simulation-versus-presentation model.** Recommendation: retain week simulation for spectator release, persist a unified reveal cursor, and apply producer interventions only at clearly identified unsimulated boundaries. Done when pause, resume, skip, replay and intervention semantics are specified.
- [ ] **PLAY-02 [R/P0] Replace independent pacing positions with one authoritative timeline position.** Event/day/competition/ceremony controls should all move through the same chronology. Done when switching control types never repeats or skips an unintended beat and the cursor survives restart.
- [ ] **PLAY-03 [R/P0] Audit and prevent outcome leaks.** Inspect houseguest status, competition results, probabilities/wheel, stats, alliance state, diary entries, API responses and WebSocket handling. Done when no surface reveals a winner, nominee, evictee or later relationship state before its reveal point in spectator mode.
- [ ] **PLAY-04 [R/P0] Define historical-state projection.** Decide which event-time facts or snapshots support the currently viewed point, rather than presenting end-of-week state as current. Done when roster, alliances and threat information match the selected historical moment or are explicitly labelled final summaries.
- [ ] **PLAY-05 [R/P1] Finish competition reveal presentation.** Display eligible players and appropriate odds, animate to the stored result, and support skip/reduced motion. Done when animation never rolls a second outcome, replays do not change results, and the winner is not announced before the reveal.
- [ ] **PLAY-06 [R/P1] Make pause and fast-forward predictable.** Explain whether pause stops playback or simulation; preserve reading position and avoid a flood of overdue animations. Done when next-event, end-week and end-season transitions are understandable and interruptible at documented boundaries.
- [ ] **PLAY-07 [R/P0] Make pacing commands safe under repeats and retries.** Serialise cursor changes and reject or deduplicate repeated requests as appropriate. Done when double clicks, two tabs and a timed-out request cannot accidentally move several steps or create duplicate weeks.
- [ ] **PLAY-08 [R/P1] Deliver a deliberate finale sequence.** Give finalists, jury outcome, winner and post-season recap a clear order, including a one-time transition to Legacy. Done when event-by-event viewers receive closure equivalent to fast-sim viewers.
- [ ] **PLAY-09 [R/P1] Verify mode transitions.** Switch live viewing to history, reopen a profile, resume another season, rewind and return to the menu. Done when selections and spoiler state remain associated with the correct season and no stale content leaks across tasks.

## 9. Make saves, rewind and the persistent universe dependable

**Release blocker:** rewind must not merely make the screen look earlier. It must restore the causal state needed to continue correctly. Completed seasons also change shared career and aging data, so rewinding one after later seasons have started needs an explicit policy.

- [ ] **SAVE-01 [R/P0] Create a persistence ownership matrix.** Inventory all schema tables and runtime dictionaries: season/config/seed, houseguests, attributes, modifiers, relationships, similarity, alliances/member history, events, votes, competitions, narrative usage, drift, jury perception, snapshots, careers, reputation, aging/mortality and viewing cursor. Done when each has an owner, commit boundary, restore strategy and versioning policy.
- [ ] **SAVE-02 [R/P0] Version snapshots and compatibility metadata.** Include schema version, simulation/rules version and content version as needed. Done when old snapshots are upgraded or rejected clearly instead of silently interpreted with new assumptions.
- [ ] **SAVE-03 [R/P0] Restore all season-local causal state.** Address modifiers, drift ledger, jury respect/bitterness, configuration/twist state and full alliance membership metadata. Done when continue-after-rewind agrees with an uninterrupted control run under the declared determinism contract.
- [ ] **SAVE-04 [R/P0] Give every event an unambiguous time.** Repair or replace null-week ownership and define ordering for multiple cycles in one week. Done when rewind removes every later event and narrative, including alliance, betrayal and finale records, without deleting earlier valid history.
- [ ] **SAVE-05 [R/P0] Restore narrative state as well as gameplay state.** Persist or reconstruct selected template IDs, usage/cooldowns and the reveal position. Done when restart/rewind neither inherits future cooldowns nor unexpectedly repeats recent narration; retained historic text remains unchanged.
- [ ] **SAVE-06 [D/P0] Decide completed-season rewind policy.** Recommendation: initially disallow destructive rewind once post-season universe updates have been committed, or implement a genuine isolated branch. Done when the UI/API enforce the policy and later seasons cannot be silently invalidated.
- [ ] **SAVE-07 [R/P0] Make post-season processing idempotent.** Test repeated completion, interrupted requests and retry paths for wins, days, appearances, reputation, aging, mortality and showmance resolution. Done when those effects occur once per completed season and failed operations cannot partially award them.
- [ ] **SAVE-08 [D/P0] Define universe concurrency and chronology.** Recommendation: allow one active season per shared universe initially, or explicitly isolate concurrent seasons. Done when roster aging and veteran eligibility cannot depend on unpredictable completion order; do not treat database season IDs as a sufficient design specification for elapsed years.
- [ ] **SAVE-09 [R/P0] Test transaction and snapshot failure boundaries.** Inject faults during a week, between week commit and snapshot creation, and during finale updates. Done when recovery produces a valid committed boundary or an actionable repair path, and clients cannot mistake rolled-back events for committed results.
- [ ] **SAVE-10 [R/P0] Establish deterministic replay scope.** Distinguish same-version gameplay reproducibility, restart continuation, rewind continuation and exact narrative reproduction. Include producer interventions and content versions. Done when claims are backed by separate tests and cross-version changes are explained.
- [ ] **SAVE-11 [R/P1] Provide backup/export and restore for the whole universe.** Use a consistent SQLite backup or equivalent safe snapshot, with metadata and an obvious save location. Done when a tester restores onto another installation and verifies profiles, history and an active season without data loss.
- [ ] **SAVE-12 [R/P0] Verify migrations on representative old saves.** Test fresh install and copies from each supported historical schema, including migration 010 and later changes. Done when integrity/foreign-key checks, careers, active seasons and backups remain valid; migrations do not silently destroy player data.
- [ ] **SAVE-13 [R/P1] Handle damaged or inaccessible storage gracefully.** Cover disk full, missing folder, read-only location, invalid backup and incompatible newer save. Done when the game explains recovery steps, preserves the original and does not initialise over valuable data.
- [ ] **SAVE-14 [R/P1] Finish universe lifecycle controls.** Add or document safe new-universe, archive/delete and reset behaviour appropriate to release scope. Done when destructive actions clearly identify affected history, require deliberate confirmation and preserve unrelated universes.
- [ ] **SAVE-15 [R/P1] Verify veteran identity and between-season continuity.** Test global IDs versus season-local IDs, time apart, relationship decay, reputation, age-adjusted attributes, mortality eligibility and partner/breakup state. Done when returning pairs inherit the correct directional history and off-season effects are neither lost nor applied again at draft time after already being resolved.
- [ ] **SAVE-16 [R/P1] Reconcile career aggregates with source history.** Recompute HoH/veto wins, championships, best finishes and days inside from appearances and actual competition records. Preserve the accepted seven-days-per-week convention or migrate it explicitly. Done when rookie, veteran, finalist, double-eviction and battle-back cases within supported scope produce matching profile, leaderboard and archive figures.

## 10. Make narrative selection factual and observable

More templates will not solve incorrect context. First ensure the engine describes what happened, at the right time, through a category that actually gets narrated.

- [ ] **NAR-01 [R/P0] Define an event-to-narrative contract.** For each category, specify required participants, event-time facts, valid conditions, display variables and acceptable fallback. Done when event producers and context builders agree, including evicted/jury players and missing optional facts.
- [ ] **NAR-02 [R/P0] Resolve unsupported coalition and threat claims.** Add genuine coalition/relative-threat evidence or rewrite the five new endgame templates as needed. Done when a unanimous vote alone cannot be described as rivals forming a coalition, and “biggest threat” requires an actual comparison.
- [ ] **NAR-03 [R/P0] Repair dramatic-event temporal attribution.** Give formed/dissolved/betrayal beats the correct week and event-time participant state. Done when the same event is not narrated as a later occurrence because it was omitted by a previous weekly cap.
- [ ] **NAR-04 [R/P1] Apply the selected alliance-exposure narration policy.** SCOPE-07 retains suppression of ordinary exposure churn. Reclassify or retire unreachable exposure templates from claimed production coverage and verify runtime routing agrees. Done when inventory, selection diagnostics and production-coverage reports consistently reflect that policy; the decision alone does not complete this work.
- [ ] **NAR-05 [R/P1] Make seasonal context reflect rules and event time.** Review current phase derivation by active count against configured jury entry and finale thresholds. Done when “jury,” “late game” and nomination-history statements remain correct for all supported cast sizes and twists.
- [ ] **NAR-06 [R/P0] Enforce explain-only narration as a tested contract.** Confirm parsed `state_changes` cannot alter gameplay through any production wrapper; remove or clearly restrict misleading authoring affordances. Done when changing templates or narrative selection does not change gameplay outcomes under a fixed seed.
- [ ] **NAR-07 [R/P1] Make selection fallback safe.** Review the path that uses the whole template list when no conditions match and the path that relaxes cooldowns. Done when the final fallback remains factually applicable; prioritise truth over variety and record fallback reasons.
- [ ] **NAR-08 [R/P1] Make priority and cooldown effects inspectable.** Record template/category IDs, matched signals, suppression reason and selection reason in developer diagnostics without cluttering player screens. Done when an apparently unreachable line can be explained from a real event trace.
- [ ] **NAR-09 [R/P1] Replace silent narrative failures with bounded recovery and diagnostics.** Preserve gameplay completion while logging the affected event/template and emitting a safe required beat. Done when a missing major recap is detectable and unexpected exceptions cannot silently erase a season's story.
- [ ] **NAR-10 [R/P1] Audit names, pronouns, roles and continuity.** Cover self-save, duplicate/long/non-ASCII names, former members, pre-jury evictees, first-week references and absent participants. Done when no player-facing “Unknown,” unresolved placeholder, raw archetype token or unsupported identity assumption appears in release scenarios.
- [ ] **NAR-11 [R/P1] Link narration to the actual event in the main feed.** Join authored commentary with its competition/vote/social record and factual detail panel. Done when a viewer does not need to discover a separate diary panel to read the week's story and repeated records do not duplicate the same beat.
- [ ] **NAR-12 [R/P1] Preserve canonical history.** Store the rendered text and enough source metadata to audit it after content updates. Done when an old season's recap does not silently rewrite itself and optional regeneration is clearly identified.

## 11. Finish the authoring toolkit before bulk expansion

- [ ] **TOOL-01 [R/P0] Make schema and allowlist validation mandatory.** Validate the shipped library in CI and at the appropriate packaging/startup boundary. Done when missing fields, unknown variables, duplicate IDs and absent fallbacks fail with actionable errors.
- [ ] **TOOL-02 [R/P1] Add complete scenario coverage.** Supply realistic contexts with all required variables rather than isolated one-key probes. Done when conjunctions, numeric boundaries, premiere/jury/finale states and unusual actor combinations produce meaningful eligible-template counts.
- [ ] **TOOL-03 [R/P1] Add runtime reachability coverage.** Feed sampled real engine events through production routing and selection; distinguish matched, selected, suppressed and never encountered. Done when dead categories and priority-shadowed templates are visible, including alliance exposure.
- [ ] **TOOL-04 [R/P1] Verify preview parity.** Compare preview results against production context construction, continuity and rendering for the same captured event. Done when authors cannot approve a line that only works in the simplified preview path.
- [ ] **TOOL-05 [R/P1] Add a condition-vocabulary reference.** Generate valid keys, values, units, meanings, actor roles and availability from code where practical. Done when authors know whether “high threat,” “jury” and nomination history are measured or inferred.
- [ ] **TOOL-06 [R/P1] Strengthen lint without confusing warnings and failures.** Add invalid enum values, unsupported references, missing actor data and ranking-shadow checks where feasible. Done when build-breaking findings fail CI and advisory single-use tags remain clearly advisory.
- [ ] **TOOL-07 [R/P1] Add season-level narrative reports.** Measure fallback share, immediate repeats, template concentration, missing major beats and output by category/phase. Done when reports include build/seed/content version and allow inspection of the underlying passages.
- [ ] **TOOL-08 [R/P1] Create the authoring handoff guide.** Provide a small template, full-context preview, negative scenario, validation command and review checklist. Done when a new author can add a reachable line without changing engine code unnecessarily.

## 12. Expand content into a release-quality library

SCOPE-04/07 select a first-release budget of 330 templates across nine non-twist categories; the historical 350 total includes a deferred 20-template twist allocation. Counts are planning budgets, not proof of quality. The current 77 includes six development twist templates and five uncommitted endgame entries that may need revision or removal. Seventy-one entries are non-twist inventory, not necessarily reachable production content. Recount after factuality/routing review.

| Category | Current | Proposed target | Approximate additional | Principal design coverage |
|---|---:|---:|---:|---|
| Competition | 9 | 45 | 36 | Upset/favourite, stakes, category and winner identity |
| Nomination | 8 | 40 | 32 | Strategy, revenge, pawn risk, repeat block appearances |
| Veto ceremony | 6 | 30 | 24 | Self-save, ally save, unused veto, replacements/backdoor |
| Eviction | 10 | 40 | 30 | Close/unanimous/blindside, threat and jury context |
| Social | 10 | 45 | 35 | Bonding, conflict, reconciliation and house atmosphere |
| Diary room | 6 | 50 | 44 | Distinct character voice and emotional response |
| Betrayal | 6 | 30 | 24 | Who broke trust, what changed, and credible aftermath |
| Alliance | 9 | 25 | 16 | Formation, instability, departure and collapse |
| Twist (deferred) | 6 | 20 future | 14 future | Development inventory; not first-release production coverage |
| Jury/finale | 7 | 25 | 18 | Final stakes, verdict and season closure |
| **Release subtotal, excluding twists** | **71** | **330** | **259** | Reachability and editorial quality still gate acceptance. |
| **Inventory plus future twist budget** | **77** | **350** | **273** | Includes deferred content; not the first-release target. |

- [ ] **CONTENT-01 [R/P1] Approve a voice guide grounded in the existing roster model.** Define expression patterns for every implemented archetype, plus trait/emotion variations so one archetype does not become one voice. Done when confessionals feel petty, performative and occasionally self-aware while remaining consistent with character state.
- [ ] **CONTENT-02 [R/P1] Build a coverage-first writing matrix.** Cross category with phase, decision context, actor traits and meaningful history using supported signals. Done when each planned batch adds distinguishable situations rather than cosmetic paraphrases.
- [ ] **CONTENT-03 [R/P1] Author wave A: the mandatory weekly spine.** Prioritise competition, nomination, veto and eviction. Done when every supported ordinary and endgame scenario has a factual fallback plus sufficient standard/specific alternatives and no missing core ceremony.
- [ ] **CONTENT-04 [R/P1] Author wave B: people and relationships.** Expand diary room, social, alliance and betrayal. Done when quiet, strategic and volatile casts feel different and the library includes recovery/reconciliation as well as conflict.
- [ ] **CONTENT-05 [R/P1] Author wave C: finale and season memory.** Cover narrow/unanimous verdicts, appropriate finalist framing and a recap tied to actual season milestones. Done when every completed season has a satisfying conclusion without inventing jury motives or achievements.
- [ ] **CONTENT-06 [C/P1] Author wave D: supported twists.** Activate only for SCOPE-04's accepted set. Done when activation, target, effect, expiry and exceptional outcomes have tested narrative coverage through production events.
- [ ] **CONTENT-07 [R/P1] Review every new template in positive and negative contexts.** Include a matching event and a superficially similar event where the text must not fire. Done when each line has validation, preview evidence and factual/voice review.
- [ ] **CONTENT-08 [R/P1] Validate narrative continuity across a whole season.** Trace rivalries, repeated nominations, alliance membership and showmance changes without requiring a new arc engine. Done when callbacks refer to actual earlier events, inactive players do not act as current contestants, and pivotal events receive follow-up where supported.
- [ ] **CONTENT-09 [R/P1] Establish and meet a repetition budget.** Proposed starting gates: zero missing major beats, zero unresolved identities/placeholders in acceptance scenarios, no avoidable adjacent identical commentary, and at least three eligible alternatives for common full contexts before cooldowns. Measure fallback share and dominant-template concentration, then set category-specific thresholds from sample seasons. Done when agreed thresholds and full-season reading both pass.
- [ ] **CONTENT-10 [R/P1] Review pacing and narrative honesty.** Avoid calling every ordinary vote a blindside or every late-game move a historic betrayal. Done when importance labels correspond to evidence, quiet weeks can remain quiet, and mandatory outcomes are never suppressed to manufacture suspense.
- [ ] **CONTENT-11 [R/P1] Complete editorial/content QA.** Review grammar, tense, repeated slogans, raw IDs, name length, audience tone, showmance appropriateness and demographic stereotypes. Done when character traits drive voice without reducing people to demographic categories.
- [ ] **CONTENT-12 [R/P1] Accept the library on demonstrated coverage.** Reach the approved category targets or document a revised total backed by coverage and playtests. Done when count, reachable variety and reader experience all support the accepted product scope.

## 13. Complete the frontend as a game interface

**Lead concern:** the current dashboard exposes useful systems, but the main timeline's expanded card still shows event descriptions and raw JSON. The approved broadcast-first direction needs a coherent reading surface with optional factual detail.

- [ ] **UI-01 [R/P1] Establish the default viewing hierarchy.** Show current phase, the latest meaningful beat, the people involved and the next action. Done when a new viewer can answer “what happened, why does it matter, what happens next?” without searching several panels.
- [ ] **UI-02 [R/P1] Replace player-facing raw event JSON with readable details.** Use labelled votes, odds, members and consequences; retain raw payloads only in developer/producer diagnostics if useful. Done when ordinary play never requires interpreting field names.
- [ ] **UI-03 [R/P1] Finish cast setup and previews.** Support consistent counts, editable names, validation, useful cast identities and error recovery. Done when generated attributes/archetypes can be understood at the intended visibility level and invalid input cannot create a confusing half-started season.
- [ ] **UI-04 [R/P1] Add the accepted returning-cast draft flow.** Select eligible veterans and rookies, inspect profiles, prevent duplicates and show why a guest is unavailable. Done when a player can intentionally use the persistent roster without manually calling an API.
- [ ] **UI-05 [R/P1] Finish alliance inspection.** Trace stability through API serialization and frontend types, show named members and explain stability/integrity/risk distinctly. Done when UI values match persisted state and spectator information rules are respected.
- [ ] **UI-06 [R/P1] Make relationship information understandable.** Explain affinity, strategic assessment and directional trust; provide a readable list/detail alternative to the graph. Done when a viewer can understand “likes them but wants them out” and select either direction intentionally.
- [ ] **UI-07 [R/P1] Polish character and career profiles.** Distinguish current-season versus career metrics, base/current attributes, drift, memorial status and key moments. Done when newcomers and returning players have consistent identity across cards, archive and leaderboards.
- [ ] **UI-08 [R/P1] Finish history navigation and retrieval.** Add usable filtering/pagination and return paths for growing rosters and season archives. Done when records beyond the first page remain discoverable and a zero-season universe has a clear next action.
- [ ] **UI-09 [R/P1] Verify leaderboard correctness and scope.** Test ties, all-zero metrics, rounding, minimum participation and populations larger than a request page. Done when “career leader” means the whole intended universe, not just the first 500 loaded records.
- [ ] **UI-10 [R/P1] Add a concise first-run guide and contextual explanations.** Explain spectator/producer mode, saving, pacing, randomness and universe progression. Done when first-time testers complete a season without developer guidance.
- [ ] **UI-11 [R/P1] Make errors and loading states actionable.** Distinguish reconnecting, server unavailable, missing local setup, busy simulation, invalid input and completed season. Done when buttons recover after failure and no infinite spinner conceals a stopped operation.
- [ ] **UI-12 [R/P1] Finish preferences.** Persist animation/reduced-motion choices, intended information visibility and other accepted settings. Done when reload preserves preferences and obsolete no-op LLM configuration is removed or safely migrated.
- [ ] **UI-13 [R/P2] Curate existing cinematic backgrounds.** Select, optimise and test the already wired assets for readability and crop behaviour. Done when they enhance the game without obscuring text or creating unnecessary load; new video backgrounds are not required by this item.
- [ ] **UI-14 [R/P1] Implement safe destructive workflows.** Rewind/reset/delete must name their scope and consequences, provide cancellation and refresh all relevant state after success. Done when affected seasons and careers are never ambiguous.
- [ ] **UI-15 [R/P1] Make a newly created week-zero season resumable.** Replace progress-based filtering with an explicit policy for real player saves versus test/development records. Done when closing immediately after cast creation still leaves the user's game discoverable from Load Active Season, without surfacing unrelated test entries.

## 14. Accessibility and presentation quality

These are functional acceptance requirements for a text-heavy game, not a final cosmetic sweep. Existing focus styling and a reduced-motion CSS rule are useful starting points, not complete verification.

- [ ] **ACCESS-01 [R/P1] Complete keyboard navigation.** Test setup, pacing, timeline, filters, graph alternatives, producer controls and dialogs. Done when focus is visible, logical and never trapped outside an intentionally modal dialog.
- [ ] **ACCESS-02 [R/P1] Finish modal semantics and focus handling.** Add appropriate labels, initial focus, containment, Escape behaviour and focus return for every profile/settings dialog. Done when both keyboard and screen-reader users can open, use and leave it.
- [ ] **ACCESS-03 [R/P1] Verify text readability and colour independence.** Check contrast against every background, long names, status labels and charts. Done when nomination/eviction/risk information is conveyed in text or shape as well as colour.
- [ ] **ACCESS-04 [R/P1] Respect reduced motion throughout the app.** Include CSS backgrounds, spinning wheel, transitions and any future audio/video effects. Done when the complete game remains usable with animation disabled and still communicates results.
- [ ] **ACCESS-05 [R/P1] Provide accessible dynamic updates.** Announce meaningful phase changes without reading every streamed event over the user's current reading. Done when important results are discoverable and announcements do not overwhelm.
- [ ] **ACCESS-06 [R/P1] Verify responsive layout and zoom.** Proposed minimum checks: 1280×720 and 1920×1080 desktop, 200% zoom, and a 390px narrow viewport for core reading/navigation. Done when accepted devices have no inaccessible controls or essential text clipping; document any unsupported complex graph interactions with an alternative.
- [ ] **ACCESS-07 [R/P2] Standardise visual language and terminology.** Use consistent HoH/veto naming, buttons, status chips, dates, counts and empty states. Done when UI copy matches the rules and does not expose stale development wording.

## 15. Finish producer controls and optional twists

- [ ] **PROD-01 [R/P0] Define intervention timing and audit history.** Every edit records what changed, when, by which local action and when it takes effect. Done when an already computed result is not silently presented as the consequence of a later producer change.
- [ ] **PROD-02 [R/P0] Validate mutations against season state and the accepted format.** Check active status, membership, phase, nominations, attribute bounds, supported event types and completed-season policy. Enforce SCOPE-04's No Twists policy across creation, producer controls and legacy configuration aliases; reject unsupported active rules before writes. Done when invalid operations fail without partial writes, supported interventions remain usable and no public release API bypasses the format.
- [ ] **PROD-03 [R/P0] Coordinate all mutations with simulation locks/transactions.** Include producer routes, rewind, pacing and universe-level changes. Done when a producer edit cannot race an advancing week into lost or inconsistent state.
- [ ] **PROD-04 [R/P1] Make adjusted seasons identifiable.** Explain producer involvement in recaps and decide how such careers appear on leaderboards. Done when sandbox intervention is supported without misleading viewers about an unmodified simulation.
- [ ] **PROD-05 [R/P1] Verify local authentication/setup usability.** Ordinary season advancement currently also needs the producer key. Done when a local player can start and advance without debugging headers and the chosen setup fails clearly if credentials are missing.
- [ ] **TWIST-01 [C/P0] Define rules for each accepted twist.** For double eviction, battle back, secret power, Pandora's Box and hacker, specify eligibility, timing, targeting, veto/HoH interaction, expiry and finale restrictions. Done when each selected twist has a complete state-transition table.
- [ ] **TWIST-02 [C/P0] Complete double eviction or label an intentional simplified variant.** Audit the quick HoH, omitted veto, second-cycle votes, stored competitions and career credit. Done when the implementation matches the accepted rules and uses current voting/endgame context correctly.
- [ ] **TWIST-03 [C/P0] Verify battle-back lifecycle.** Cover returning status, jury removal if applicable, prior votes/finish positions, relationship consequences and season length. Done when returning houseguests cannot be counted twice or remain jurors while active.
- [ ] **TWIST-04 [C/P0] Verify secret power, Pandora and hacker resolution.** Check discovery/use probability, ownership, available targets, expiry, repeated activation and failure paths. Done when each action produces exactly the intended state change and clear narration.
- [ ] **TWIST-05 [C/P1] Complete setup and producer scheduling.** Expose only supported types and valid windows with clear descriptions. Done when the current “No Twists” placeholder is replaced by the accepted policy and schedules survive reload/rewind.
- [ ] **TWIST-06 [C/P0] Test twist interactions and persistence.** Include simultaneous powers, jury entry, late game, skips, restart, rewind and blocked combinations. Done when unsupported combinations are rejected deliberately and supported combinations preserve season invariants.

## 16. Reliability, API integration and performance

- [ ] **REL-01 [R/P0] Specify the supported process model.** Current locks are in-process. Recommendation: enforce/document one backend writer process for the local release; public/multi-worker operation needs shared coordination. Done when launch configuration cannot quietly invalidate concurrency guarantees.
- [ ] **REL-02 [R/P0] Separate committed results from provisional notifications.** Review callbacks emitted inside database transactions. Done when a client does not retain a ghost competition or eviction after rollback and completion messages refer to durable state.
- [ ] **REL-03 [R/P1] Reconcile state on WebSocket reconnect.** Existing reconnection backoff is present; add authoritative resync and correct stream position. Done when disconnecting during an eviction and reconnecting yields the same view as a fresh load at the same reveal cursor.
- [ ] **REL-04 [R/P1] Handle duplicate, delayed and wrong-season responses.** Use stable event identities and request/season guards. Done when rapidly switching seasons, reopening connections or receiving old fetches cannot overwrite the current season.
- [ ] **REL-05 [R/P0] Make long operations retry-safe.** Address the current 30-second client timeout, busy status and ambiguous completion after network failure. Done when a user can discover whether a run finished and retry without duplicating outcomes; do not just increase timeouts indefinitely.
- [ ] **REL-06 [R/P1] Test REST/WebSocket contract consistency.** Check naming, nulls, enum values, event IDs, ordering and alliance stability. Done when the same domain event is represented consistently and frontend normalisation is not hiding malformed server data.
- [ ] **REL-07 [R/P1] Profile current workloads before optimising.** Measure 12/14/18-player seasons, all selected twists, repeated seasons and a large archive. Record hardware, build and cold/warm conditions; the old 6.61-second sample is historical. Done when actual bottlenecks and memory/database growth are documented.
- [ ] **REL-08 [D/P1] Set player-facing performance budgets.** Proposed starting targets on declared reference hardware: default 14-player fast-sim p95 below 30 seconds, normal local data/navigation requests p95 below one second, and immediate visual acknowledgement of long actions. Done when budgets include workload, sample size and what happens when they are exceeded.
- [ ] **REL-09 [R/P1] Meet approved performance budgets.** Address measured repeated queries, redundant full reloads, event rendering, graph cost, asset size and unbounded runtime dictionaries. Done when benchmark evidence passes without changing gameplay probabilities unintentionally.
- [ ] **REL-10 [R/P1] Add useful release diagnostics.** Include version, seed/configuration reference, operation identity, template failure and storage errors while excluding credentials. Done when a support bundle can explain a failed local run without exposing secrets or requiring developer access to the machine.

## 17. Package a product another person can run

Local offline play means the installed game does not require an external inference service or network-hosted assets. It does not automatically mean a first-time developer dependency installation works offline. The release packaging must make that distinction explicit.

- [ ] **SHIP-01 [D/P0] Finalise the selected installation experience and technical ownership.** SCOPE-01 selects a Windows x64 ZIP with a bundled local launcher. Choose the packaging toolchain, launcher lifecycle and signing policy, and assign install/update/uninstall responsibilities. Done when those technical choices and owners are recorded; the route decision alone does not finish this task.
- [ ] **SHIP-02 [R/P0] Verify a clean-machine install.** Use a separate environment without the developer's venv, node_modules or environment variables. Done when installation, startup, first season and save location work using only shipped instructions/artifacts.
- [ ] **SHIP-03 [R/P0] Resolve frontend configuration at the correct stage.** Audit Vite build-time values, API/WebSocket addresses and local key provisioning. Done when the actual browser bundle connects and mutates successfully in the selected package, not just under a dev server.
- [ ] **SHIP-04 [C/P0] Make Docker a tested distribution route if retained as supported.** Correct configuration timing, producer-key handling, volumes, frontend serving and health/readiness behaviour. Done when a clean Compose launch can create, finish, restart and resume a season with persistent data.
- [ ] **SHIP-05 [R/P0] Keep distribution artifacts clean.** Review tracked and packaged content, including `.env`, token files, database saves, build context and logs; add appropriate ignore/package rules. Done when the release contains no personal credentials or development saves. Inspection must not print secret values.
- [ ] **SHIP-06 [R/P1] Finish production serving for the selected route.** Verify deep links, refresh, static asset paths, SPA fallback, service lifecycle and shutdown. Done when the game works without relying on an accidentally open development terminal.
- [ ] **SHIP-07 [R/P1] Prove installed offline operation.** Disconnect external networking after installation and complete the core loop, including artwork, fonts, templates, saves and archive. Done when no external API or missing remote asset blocks accepted features.
- [ ] **SHIP-08 [R/P1] Define update and recovery procedures.** Identify installed version, back up before schema changes, preserve saves on update/uninstall and explain incompatible downgrades. Done when a failed update has a tested recovery route.
- [ ] **SHIP-09 [R/P1] Create release documentation.** Include quick start, rules, controls, troubleshooting, save backup/restore, known limitations and bug-report instructions. Done when someone unfamiliar with the repo can complete the install/play/restore journey.
- [ ] **SHIP-10 [R/P1] Assign release version and artifact identity.** Do not reuse historical “tag ready” claims as evidence. Done when release notes, source commit, packaged build and compatibility metadata agree.
- [ ] **SHIP-11 [R/P1] Audit asset and dependency provenance before public distribution.** Inventory photographs, logos, fonts, sounds, writing and dependencies with source and permitted distribution/attribution records. Done when each shipped asset has a documented disposition: usable, replaced or removed. Existing TV-show imagery is present, but its permission status was not established in this review.
- [ ] **SHIP-12 [D/P1] Resolve public branding and ownership documentation.** Confirm the permitted product name/branding, repository license and third-party notices for the intended release with appropriate advice where needed. Done when release assets and claims match the recorded decision; this checklist does not establish legal clearance.
- [ ] **SHIP-13 [R/P2] Prepare support ownership.** Set a bug-report destination, triage severity, save-recovery escalation and maintenance cadence. Done when a player knows how to report a reproducible issue and someone owns incoming release defects.

### Conditional public-hosting requirements

These are required only if SCOPE-01 selects an externally reachable or shared service. A browser-bundled shared producer key is not a substitute for per-user access control.

- [ ] **HOST-01 [C/P0] Design user/universe ownership and server-side authorisation.** Include read access, every mutation, exports and WebSocket subscriptions. Done when one user cannot read or change another user's private universe and producer privileges are enforced server-side.
- [ ] **HOST-02 [C/P0] Design shared concurrency and job handling.** Coordinate workers, run identity, cancellation/retry and database write contention. Done when parallel requests or worker restarts cannot double-run a season or corrupt shared state.
- [ ] **HOST-03 [C/P0] Establish hosted operational controls.** Configure secure transport, origin policy, request limits, backups/restoration, secret management and privacy-conscious logs. Done when deployed configuration and recovery exercises pass the agreed service threat model.
- [ ] **HOST-04 [C/P1] Define data/privacy and service support policies.** Decide accounts, retained saves, deletion/export, diagnostics and operating costs. Done when the public product promise and measured capacity are supportable.

## 18. QA strategy: prove the experience, not just individual functions

- [ ] **QA-01 [R/P0] Build a requirement-to-test matrix.** Map every R item and activated C item to automated verification, manual acceptance or a recorded decision artifact. Done when no release requirement has only “seems fine” as evidence.
- [ ] **QA-02 [R/P0] Establish the automated regression layers.** Include pure probability/rule tests, database/migration tests, API contracts, full seasons, snapshot/restart tests and frontend browser journeys. Done when failures identify the relevant layer and test data is isolated from player saves.
- [ ] **QA-03 [R/P0] Add core browser acceptance automation.** Create cast, advance through a week, inspect people, reach finale, browse Legacy and reopen a saved game. Done when the packaged or production-equivalent frontend is exercised, not just React compilation.
- [ ] **QA-04 [R/P0] Automate spoiler and pacing regression.** Verify event/day/competition switching, all relevant panels, refresh, restart and skip routes at known reveal boundaries. Done when concealed results remain concealed through the accepted surfaces.
- [ ] **QA-05 [R/P0] Automate destructive/recovery acceptance.** Cover active rewind, completed-season policy, backups, migration failures and interrupted finalisation. Done when saves and global careers match expected state after each recovery.
- [ ] **QA-06 [R/P1] Test representation and input boundaries.** Include Unicode/long/duplicate names, empty or invalid input, minimum/maximum casts, huge archives, missing images and unusual valid attribute combinations. Done when no crash, confusing identity or broken layout remains.
- [ ] **QA-07 [R/P1] Test every declared platform route.** Record OS/browser versions, package type and required launch settings. Done when the supported matrix has evidence and untested combinations are not advertised as supported.
- [ ] **QA-08 [R/P1] Run a persistent-universe soak.** Proposed minimum: 100 sequential seasons with periodic backup/restore, active-season restart, returning guests and growth measurements. Done when no corrupt references, duplicate awards, unbounded state growth or unrecoverable slowdown occurs; increase the run if measured growth remains uncertain.
- [ ] **QA-09 [R/P1] Run external first-time playtests.** Proposed minimum: five users unfamiliar with the implementation, including keyboard-focused testing. Observe without coaching. Done when at least four complete setup, a season, Legacy inspection and resume independently, and critical failures from the fifth are understood and resolved.
- [ ] **QA-10 [R/P1] Evaluate game quality separately from correctness.** Ask testers to identify favourite guests, one comprehensible strategic move, a memorable turning point and reasons to watch another season. Done when repeated confusion or sameness has a documented design response; passing unit tests cannot close this task.
- [ ] **QA-11 [R/P0] Adopt defect exit criteria.** Release requires zero unresolved data-loss, core-progression, authorisation-for-selected-route or major-spoiler defects; remaining issues must be minor, documented and accepted. Done when a severity list, retest evidence and explicit exceptions exist.
- [ ] **QA-12 [R/P1] Run a final regression on the exact release candidate.** Freeze content/rules/schema, rerun affected checks after any change, and record source/artifact identity. Done when a passing result belongs to the final build rather than an earlier branch.

## 19. Delivery sequence and milestone gates

This is a dependency order, not a calendar estimate. The largest uncertainty is the cost of coherent viewing state and complete restore semantics. Resolve those before committing to a release date. Each milestone gate is a summary checkbox; it is checked only when its referenced work is evidenced, and is not an extra implementation task.

**Delivery sanity check, 6 September 2026:** the selected local spectator scope and dependency order remain appropriate. After BASE-03 restores frontend startup, run an early complete-season browser walkthrough to identify player-facing gaps and prioritise the existing RULE/SAVE/PLAY/UI tasks. This is a diagnostic checkpoint before the later acceptance gates, not a reason to delay feedback until every subsystem is finished. Keep documentation proportionate and judge narrative progress by factual, readable variety rather than template count alone. See the [review and BASE-02 evidence](baselines/2026-09-06-python-environment.md).

| Milestone | Main outputs | Dependencies | Exit evidence |
|---|---|---|---|
| **M0: Scope and reproducible baseline** | Scope matrix, clean tooling, documented starting diff | None | Accepted SCOPE decisions; BASE checks pass |
| **M1: Safe simulation and state** | Rule invariants, endgame tests, save ownership, concurrency/rewind policy | M0 | RULE P0, BAL-01/02, SAVE P0 and PROD/REL P0 validated for accepted scope |
| **M2: Complete playable experience** | Unified reveal position, spoiler-safe UI, finale, cast draft, reliable resume | M1 contracts | PLAY, core UI, accepted producer/twist paths and browser acceptance pass |
| **M3: Narrative and balance completion** | Accurate signals, trustworthy toolkit, writing waves, measured tuning | M1; feed contract from M2 | NAR, TOOL, CONTENT and BAL evidence; readers can follow varied seasons |
| **M4: Product beta** | Accessible UI, large-universe reliability, release packaging, external playtests | M2 and M3 | ACCESS, REL, selected SHIP/HOST paths and beta QA pass |
| **M5: Release candidate and launch** | Frozen artifacts, recovery rehearsal, final regression, release docs | M4 | All R and activated C items complete; resolved D items; accepted defect report |

- [ ] **GATE-00 [R/P0] Accept M0.** Scope decisions are recorded, environment checks are green and the starting changes are preserved.
- [ ] **GATE-01 [R/P0] Accept M1.** The accepted rules and all protected save/transaction boundaries have executable evidence.
- [ ] **GATE-02 [R/P1] Accept M2.** A fresh player can watch an entire season at each supported pace and resume safely without spoilers.
- [ ] **GATE-03 [R/P1] Accept M3.** Narrative and balance meet the approved measurable and editorial criteria.
- [ ] **GATE-04 [R/P1] Accept M4.** The installation and core game pass external beta, accessibility and recovery review.
- [ ] **GATE-05 [R/P0] Accept M5 and authorise release separately.** Confirm the final artifact and checklist evidence; publication is a distinct action after this review.

### First fix and balance plan

#### RULE-07 · Nomination odds

**Question.** Does the intended personality effect survive normalisation? In [nominations.py](../backend/app/engine/nominations.py), high awareness scales the threat term across candidates. Composure can likewise scale all grudge terms, including a neutral value of one. For tickets of 60 and 40, multiplying both by 1.4 gives 84 and 56, still 60% and 40%. Floors or later selection logic may change the result. This is a source finding awaiting reproduction.

1. **Capture the baseline.** Fix the cast, relationships, other attributes, alliances and RNG. Use two eligible targets with equal heat and visible skills. Give only A a negative strategic assessment. Compare HoH game awareness 65 and 85. Record each intermediate score and final first-nominee probabilities before any draw.
2. **Isolate composure.** Reset strategic assessments to equal. Give only A negative affinity. Compare composure 30, 55 and 85. Repeat both tests with identical targets, then swap target labels. Keep inputs away from floors for the primary comparison.
3. **Set pass conditions.** Under the [ticket design](specs/correlation-ticket-system-spec-v2.md), higher awareness should increase the threat’s relative odds and low composure should increase the disliked target’s relative odds versus neutral composure. Identical candidates should stay equal under symmetric inputs. The effect must follow the target on swap. Confirm the high-composure expectation separately. If baseline passes, preserve it and document why.
4. **Fix only a reproduced discrepancy.** Test scaling the relevant excess above neutral instead of every candidate’s entire score. Keep each personality change independently reviewable. Cover cutoffs, floors, exclusions, one legal option, second-nominee pawn logic and replacements. Verify finite nonnegative probabilities totalling one within test tolerance and agreement with the actual draw distribution.

**RULE-08 · Shared heat.** [Threat heat helpers](../backend/app/engine/threat_heat.py) discard observer attributes. The ticket spec’s “How Threat Heat Feeds Into Tickets” defines shared factors of `1 + heat/80` for nominations and `1 + heat/150` for votes. Test heat 0, 40 and 100 with different observers. At 40 expect 1.5 and approximately 1.2667 respectively, before other factors. Preserve these values. Document or remove unused parameters after checking callers. Individual perception is a separate design decision.

#### BAL-07–12 · Measure before tuning

- **Baseline.** Run 100 exploratory seasons per principal configuration in isolated databases. Include small, middle and large casts, rookies, mixed casts and returning players. Save build identity, exact inputs, initial universe, seeds, failures and run time. Replay a sample to verify repeatability.
- **Compare.** Freeze the acceptable ranges and practical effect sizes with Cal before tuning. Pair baseline and candidate on identical inputs. Vary one attribute at a time and compare nomination, eviction and win rates. Track competition concentration, alliance survival, betrayals, vote margins, pawn evictions where identifiable and jury outcomes. Separate observational correlations from controlled changes.
- **Decide.** Report sample sizes, paired differences and 95% uncertainty intervals by configuration. Expand toward 10,000 seasons across configurations when estimates are too imprecise. Reserve fresh seeds for confirmation. Compare the current exponent of 3.0 with category-specific alternatives while holding floors and fatigue fixed. Review outliers and typical seasons with a human. Retain the baseline if gains fail the agreed criteria or break a protected scenario.

## 20. Explicit future backlog

These items do not block the recommended release. If promoted into scope, give them acceptance criteria and capacity rather than quietly adding them to an existing milestone.

- [ ] **FUTURE-01 [F/P2] Player-controlled houseguest mode.** Define decisions, point-buy/cast creation, fairness, saves and how the player's information differs from spectator knowledge before implementation.
- [ ] **FUTURE-02 [F/P2] Multi-week narrative arc director.** Track supported rivalry/showmance/redemption threads and pacing without scripting outcomes or hiding mandatory events.
- [ ] **FUTURE-03 [F/P2] Advanced season-format and competition customisation.** Consider presets, validated difficulty controls, custom rules and expanded twists after the base rule contract is stable.
- [ ] **FUTURE-04 [F/P2] Richer media and sound.** Consider portraits, licensed video backgrounds, commentary audio or music with accessibility, asset size and content ownership planned first.
- [ ] **FUTURE-05 [F/P2] Shareable season reports and mod authoring UI.** Add export/share formats and safe content-pack compatibility after the save/content version contract is established.
- [ ] **FUTURE-06 [F/P2] Multiplayer or public community service.** Requires the HOST requirements and a separate product design; a local producer key does not provide this capability.
- [ ] **FUTURE-07 [F/P2] Localisation and additional platforms.** Prepare string extraction, pluralisation, locale formatting and layout testing when supported languages/platforms are selected.

LLM narration is not an active backlog requirement. The existing decision to run through an authored event library remains authoritative unless the user explicitly revisits it.

### Future simulation research

These are proposals for separate design review after the baseline is reliable. Promotion requires a release-scope decision. Each prototype should preserve seeded replay, rewind and viewer permissions.

| Sequence | Prototype | Demonstration |
|---|---|---|
| 1 | Individual beliefs and event memory | Two guests observe different evidence about one promise. Only the informed guest changes their belief. A rewind restores both perspectives. |
| 2 | Persistent goals and perceived threats | Distinguish competitive, social, strategic, jury, alliance and unpredictability risks. Show how two personalities rank the same targets differently and update a plan after a veto. |
| 3 | Multi-step strategy and vote coordination | Trace a proposed backdoor, deliberate competition loss, jury-management choice or split vote through commitments, misinformation and a possible late flip. Preserve legal actions when plans fail. |
| 4 | Producer explanations, stories and analytics | Explain a decision from recorded evidence. Compare relationship, threat and vote histories. Show only facts available to the selected viewer at that moment. |
| 5 | Returning-player intelligence | Build on existing reputation and history. Compare a returning pair with and without a remembered betrayal while holding current relationships fixed. |

## 21. Final product acceptance checklist

These checks describe the shipped experience. They summarise the detailed tasks and should be performed against the release artifact, not inferred from subsystem completion.

- [ ] **ACCEPT-01 [R/P0] Install and launch:** a new user installs and starts the game without developer-specific files or assistance.
- [ ] **ACCEPT-02 [R/P1] Create and understand a cast:** rookies and accepted returning-cast options are accessible, valid and understandable.
- [ ] **ACCEPT-03 [R/P0] Follow the season:** all supported pacing controls work through finale without leaking future results or losing reading position.
- [ ] **ACCEPT-04 [R/P1] Believe the drama:** outcomes reflect the rules; narration is factual, characterful and sufficiently varied across multiple seasons.
- [ ] **ACCEPT-05 [R/P0] Trust the save:** restart, update, backup/restore and allowed rewind operations preserve correct causal and career state.
- [ ] **ACCEPT-06 [R/P1] Receive a satisfying ending:** finalist results, jury outcome, champion and retrospective agree and lead naturally into Legacy.
- [ ] **ACCEPT-07 [R/P0] Preserve the universe:** careers, aging, mortality and returning eligibility update once and remain coherent across repeated seasons.
- [ ] **ACCEPT-08 [R/P1] Use the game accessibly:** keyboard, readable text, reduced motion and accepted screen sizes work through the entire core loop.
- [ ] **ACCEPT-09 [R/P0] Use accepted advanced features safely:** producer controls and selected twists obey the same timing, persistence and validation contracts.
- [ ] **ACCEPT-10 [R/P1] Recover and get support:** errors explain next steps; versions, backups and bug reporting make a failed run actionable.
- [ ] **ACCEPT-11 [R/P0] Ship the verified build:** dependency/runtime versions, assets, branding decisions, docs and test evidence correspond to the final artifact.
- [ ] **ACCEPT-12 [R/P0] Close the release review:** all required and activated conditional tasks are evidenced, decisions are resolved, and only explicitly accepted minor limitations remain.

## 22. Completion ledger and change control

Add one row per completed item or a linked evidence bundle covering a clearly listed group. Record deferrals explicitly; do not mark speculative or untested work complete.

| Item ID | Owner | Date | Commit / artifact | Verification and result | Accepted limitation / decision |
|---|---|---|---|---|---|
| SCOPE-01 | BB-Sim lead developer (assistant) | 2026-09-06 | [Audience/delivery decision and QA record](decisions/2026-09-06-first-release-audience-and-delivery.md) | Acceptance-criterion reread; support/installation/offline coverage; document links and task IDs checked; six pre-existing gameplay/content file hashes unchanged | At this item's completion point other items were open; see subsequent rows. Package/platform validation remain open; Docker distribution and hosted-service conditions inactive. |
| SCOPE-02 | BB-Sim lead developer (assistant) | 2026-09-06 | [Rules and QA](decisions/2026-09-06-release-game-design.md#scope-02-playable-season-contract) | Source-path review plus cast-size/jury/round arithmetic for 12–18 guests | Seven-person jury and final-three changes are selected targets, not implemented fixes. |
| SCOPE-03 | BB-Sim lead developer (assistant) | 2026-09-06 | [Producer boundary and QA](decisions/2026-09-06-release-game-design.md#scope-03-spectator-and-producer-boundaries) | Current-control inventory, effective-time and failure-case review | Queue/projection/provenance implementation remains open. |
| SCOPE-04 | BB-Sim lead developer (assistant) | 2026-09-06 | [Twist policy and QA](decisions/2026-09-06-release-game-design.md#scope-04-first-release-twist-policy) | Five-type inventory, unified UI/API/import policy, enforcement ownership and budget review | No Twists selected; release boundary still needs runtime enforcement. |
| SCOPE-05 | BB-Sim lead developer (assistant) | 2026-09-06 | [Cast eligibility and QA](decisions/2026-09-06-release-game-design.md#scope-05-returning-casts-and-identity) | Roster/schema/setup review and all valid rookie/veteran count combinations | Draft/UI/identity validation remains open. |
| SCOPE-06 | BB-Sim lead developer (assistant) | 2026-09-06 | [Visibility and QA](decisions/2026-09-06-release-game-design.md#scope-06-information-visibility) | AST check proves complete disjoint 6/7/5 attribute partition; cross-surface/time review | Response projection and leakage tests remain open. |
| SCOPE-07 | BB-Sim lead developer (assistant) | 2026-09-06 | [Narrative scope and QA](decisions/2026-09-06-release-game-design.md#scope-07-narrative-and-broadcast-experience) | Nine-category budget arithmetic, screen contract, factuality/voice/coverage rubric and prior-pivot consistency | 330 is a planning target; no content expansion or browser playtest claimed. |
| SCOPE-08 | BB-Sim lead developer (assistant) | 2026-09-06 | [Brand/content brief and QA](decisions/2026-09-06-release-game-design.md#scope-08-branding-audience-and-content-boundaries) | Editorial review against scope contracts, existing UI and voice principles | Name choice is not clearance; copy/assets remain implementation work. |
| SCOPE-09 | BB-Sim lead developer (assistant) | 2026-09-06 | [Scope matrix and cross-scope QA](release-scope.md#scope-09-qa) | Existing screens/roadmap promise inventory; included/deferred ownership; all conditional IDs; link/anchor/reference and completion checks; pre-existing gameplay/content hashes unchanged | All nine scopes completed. No gameplay/packaging tests or implementation completion claimed. BASE-01 is next. |
| BASE-01 | BB-Sim lead developer (assistant) | 2026-09-06 | [Starting-state bundle and QA](baselines/2026-09-06-starting-state.md) | Patch recovery against archived HEAD; byte-exact original working files; SQLite backup/restored logical equality, integrity and foreign-key checks; original source/save hashes unchanged | Local same-machine backup; schema 8 preserved without migration. No runtime test completion claimed. BASE-02 is next. |
| BASE-02 | BB-Sim lead developer (assistant) | 2026-09-06 | [Python repair and QA](baselines/2026-09-06-python-environment.md) | Declared requirements satisfied; pip check clean; eventkit validate clean; full pytest 322 passed, zero failures/errors/skips; six existing files and original save hashes unchanged | Windows Python 3.12.10 verified locally; CI/runtime reconciliation remains BASE-04. Frontend and product acceptance remain open. BASE-03 is next. |
| BASE-03 | BB-Sim lead developer (assistant) | 2026-09-06 | [Frontend repair and browser QA](baselines/2026-09-06-development-foundation.md#base-03-frontend-installation-and-browser-startup) | Original missing-launcher failures resolved by Windows npm ci; lint/build pass; setup/week/finale/Legacy browser journey completed | Smoke walkthrough only; playback/story/archive defects recorded against existing tasks. |
| BASE-04/05, progress only | BB-Sim lead developer (assistant) | 2026-09-06 | [Local QA and remote verification gap](baselines/2026-09-06-development-foundation.md) | Fresh runtime/dev installs, identical frontend artifacts, shared quality gate passes all stages and 324 tests; workflow reviewed | Boxes remain unchecked. Connected GitHub lookup returns 404; clean-machine/hosted workflow evidence and required checks pending. |
| BASE-06 | BB-Sim lead developer (assistant) | 2026-09-06 | [Runtime boundary QA](baselines/2026-09-06-development-foundation.md#base-06-runtime-and-developer-dependencies) | Runtime-only install validates templates and completes a seeded season through HTTP without developer tools | Player launcher/package acceptance remains open. |
| BASE-07 | BB-Sim lead developer (assistant) | 2026-09-06 | [Documentation reconciliation](baselines/2026-09-06-development-foundation.md#base-07-current-documentation) | Source inventory and stale-claim review; historical notices; install/port/environment/version guidance corrected | Historical evidence retained with dates; current acceptance still lives in this checklist. |
| BASE-08 | BB-Sim lead developer (assistant) | 2026-09-06 | [Issue/evidence convention QA](baselines/2026-09-06-development-foundation.md#base-08-issue-and-evidence-conventions) | Three browser reports include parent IDs, impact, source/state references, steps, expected/actual behavior and acceptance | Local tracker; no remote issues or messages published. |

When scope changes, update SCOPE-09, affected conditional items, milestone dependencies and the acceptance matrix together. Keep stable IDs so commits and issue references remain useful. Revalidate the baseline after code, content, schema or packaging changes; the numbers in section 3 are historical session evidence.

## 23. Sources and review record

### Repository sources used

- [README](../README.md), [current-state](current-state.md), [implementation gameplan](bb_sim_implementation_gameplan_v2.md) and [historical roadmap](bb_simulation_roadmap_v3.md).
- [Active-season resume](../frontend/src/pages/LoadActiveSeason.tsx), [alliance API payload](../backend/app/api/routes_relationship.py), [career aggregates](../backend/app/engine/roster.py) and [between-season effects](../backend/app/engine/between_seasons.py).
- [Narrative pivot decision](decisions/2026-06-13-drop-llm-adopt-event-library.md), [event-library plan](senior-review-and-event-library-plan.md), [alliance redesign](alliance-redesign-plan.md), [playthrough notes](playthrough_notes_round1.md), [authoring guide](eventkit-usage.md).
- [Season orchestration, finale and snapshots](../backend/app/engine/season_manager.py), [weekly loop and narrative sweep](../backend/app/engine/weekly_loop.py), [voting](../backend/app/engine/voting.py), [alliances](../backend/app/engine/alliances.py), [competition tuning](../backend/app/engine/competitions.py).
- [Event context and selection](../backend/app/engine/event_engine.py), [continuity](../backend/app/engine/narrative_continuity.py), [eventkit](../scripts/eventkit.py), [event schema](../data/events/_schema.json), [alliance content](../data/events/alliance/core.json), [eviction content](../data/events/eviction/core.json).
- [Season API and pacing](../backend/app/api/routes_season.py), [producer routes](../backend/app/api/routes_producer.py), [key guard](../backend/app/api/security.py), [database schema](../backend/db/schema.sql), [double eviction](../backend/app/engine/twists/double_eviction.py).
- [Dashboard](../frontend/src/pages/Dashboard.tsx), [setup](../frontend/src/pages/SeasonSetup.tsx), [event card](../frontend/src/components/timeline/EventCard.tsx), [alliance card](../frontend/src/components/alliance/AllianceCard.tsx), [frontend types](../frontend/src/types/simulation.ts), [season store](../frontend/src/stores/seasonStore.ts), [WebSocket hook](../frontend/src/hooks/useSeasonData.ts), [backdrop](../frontend/src/components/layout/CinematicBackdrop.tsx).
- [Python/tool configuration](../pyproject.toml), [requirements](../backend/requirements.txt), [frontend package](../frontend/package.json), [CI](../.github/workflows/ci.yml), [Compose](../docker-compose.yml), [frontend container](../frontend/Dockerfile), [backend container](../backend/Dockerfile).

The parent workspace's AGENTS.md, MEMORY.md and shared voice principles were also reviewed. Their historical status statements were reconciled against current source and Git history. No external rules, legal clearance or contemporary product comparisons are asserted by this document.

### Document accuracy and completeness review

**Review scope:** source-backed status accuracy; separation of confirmed findings from risks and recommendations; existing-feature duplication; implementation dependencies; checklist traceability; complete player journey; rules/state/narrative integration; release and recovery gates. This is a review of the completion plan, not a claim that its implementation tasks are finished.

**Second-pass review completed at document creation:** the finished draft was reread against the source paths and the original playthrough concerns. This pass added explicit social/showmance lifecycle coverage, veteran-history and career reconciliation, and the week-zero resume gap. It also corrected the stability finding to acknowledge that the API already returns the field. Structural validation checked task-ID uniqueness, internal task references, checklist format, content-count arithmetic and repository source links. All boxes were initially unchecked; later completion evidence belongs in section 22.

**Corrections and additions made during preparation:**

- Recognised backgrounds, profiles and alliance redesign as implemented foundations rather than new-build requirements.
- Distinguished internal competition tuning from a player-facing setting.
- Preserved the 321-pass/one-environment-failure result and the incomplete frontend verification without converting them into a clean release claim.
- Added snapshot table coverage, narrative runtime-state restoration, shared-universe chronology, completed-season rewind policy and failure-boundary testing.
- Added unified reveal state, spoiler audits, producer effective-time rules and reconciliation after reconnect.
- Flagged eventkit's partial-context coverage limitation and production routing/priority reachability.
- Added double-eviction rule differences and the omitted house-size voting context to conditional twist completion.
- Kept asset-rights status, install route, public hosting and numerical quality targets as unresolved decisions or proposed gates where appropriate.
- Added player onboarding, accessible graph alternatives, archive pagination, long-universe soak testing, first-time playtests, clean-machine install and update recovery.

**Review limitation:** code inspection and existing tests cannot prove every potential defect or undiscovered product need. The scope decisions, fault-injection work, browser journeys and external playtests are intentionally part of the checklist so completeness is tested during delivery instead of asserted in advance.
