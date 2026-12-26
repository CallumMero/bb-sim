# BB-Sim: Accepted first-release scope matrix

Date: 6 September 2026  
Owner: BB-Sim lead developer (assistant)  
Checklist item: SCOPE-09  
Status: SCOPE-09 complete; matrix and cross-scope documentation QA passed on 6 September 2026. Included features still require their implementation acceptance evidence.

This matrix consolidates [SCOPE-01](decisions/2026-09-06-first-release-audience-and-delivery.md) and [SCOPE-02 through SCOPE-08](decisions/2026-09-06-release-game-design.md). It is the current release-scope authority where older roadmaps disagree. It does not replace the [implementation checklist and completion ledger](product-completion-checklist.md).

**Included** means required to earn the first-release promise. **Deferred** means deliberately outside that release. **Inactive conditional** means a retained checklist branch whose activation condition is not selected. Neither deferred nor inactive work is marked implemented. All feature-specific test/build claims require evidence from the owning unchecked tasks.

## Included release promise

| Area / player promise | Selected boundary | Current state / remaining work | Owning checklist items |
|---|---|---|---|
| Local installation | Windows 11 x64 ZIP, bundled runtime/launcher, Edge and Chrome stable desktop targets | Architecture exists; bundled package and platform acceptance not complete | SHIP-01 through SHIP-03, SHIP-05/06/10, BASE-02 through BASE-06, QA-07 |
| Offline core play | First launch and play offline after obtaining package/browser; no account or external inference API | No LLM required; verify all runtime assets and local configuration | SHIP-03/07, PROD-05, BASE-02/03 |
| Save ownership | Per-Windows-user universe data separate from application files | SQLite exists; target location, backup/update contract need implementation | SAVE-01/02/11/12/13, SHIP-08 |
| New Season | Classic format, 12–18 guests; validate config before writes | Setup exists; accepted rule constraints and supported-config validation pending | RULE-01, UI-03, PROD-02, QA-03/06 |
| Returning cast | Zero to N eligible veterans; remaining slots rookies; all-returning allowed | Engine/profile support exists; draft UI and eligibility reconciliation pending | UI-04/07, SAVE-15, QA-03/06 |
| Adult cast and identity | New guests 21–45; older living veterans allowed; duplicate global identities rejected | Generation exists; atomic draft, abandoned-save and membership validation pending | UI-03/04/15, SAVE-07/15, QA-06 |
| Resume Season | Real saves remain discoverable, including week zero; resume at saved viewing position | Current progress filter hides week-zero games; viewing cursor is not durable | UI-15, PLAY-02/09, SAVE-05 |
| Ordinary weekly loop | HoH, two nominees, up to six veto participants, legal veto choices, campaign and eviction | Core loop exists; fixed schedule and edge rules require reconciliation | RULE-01 through RULE-04, RULE-07/08/09/11, QA-02 |
| Final three | All three play one endurance/mental final HoH; no veto; HoH makes sole weighted eviction choice | Generic ordinary-round path needs explicit final-three implementation | RULE-01/02/05, PLAY-08, SAVE-16 |
| Jury and winner | Final two, seven jurors finishing 9th–3rd, one ballot each, four votes wins | Current default can create eight jurors; threshold and validation must change | RULE-04/05/06, NAR-05, SAVE-02/10/12 |
| Competition randomness | Attributes shape odds; no guaranteed unmodified winner; fixed hidden tuning | Competition engine and exponent exist; floor/distribution/balance evidence pending | RULE-07, BAL-07 through BAL-12 |
| Competition wheel | Odds detail, stored-result animation, skip and reduced motion; no reroll | Component exists; reveal and accessibility verification pending | PLAY-03/05, ACCESS-04, QA-04 |
| Social simulation | Directional affinity/assessment/trust, bonding, conflict, showmances and consequences | Systems exist; lifecycle/integration/balance acceptance pending | RULE-08/11, BAL-08 through BAL-11, SAVE-15 |
| Alliances and endgame | Groups up to six, at most three active memberships per guest, stability/loyalty/threat pressure | Redesign exists; uncommitted late-game tuning and stability UI need verification | BAL-01 through BAL-12, UI-05, NAR-03 |
| Modifiers/drift | Bounded temporary changes and personality drift, applied once at defined boundaries | Systems exist; rewind and global carryover semantics incomplete | RULE-08, SAVE-03/07/15, PROD-01 |
| Story-first dashboard | The Week as default; linked authored beats and factual drill-down | Current house-first layout and raw JSON cards need integration | UI-01/02, NAR-11, ACCESS-07 |
| Pacing/history | Unified cursor across event/day/competition/ceremony/week; explicit skips; no future leaks | Week simulation exists; durable projection/cursor work required | PLAY-01 through PLAY-09, REL-02/03/04, QA-04 |
| TV Viewer / Feed Viewer / Producer | 6/13/18 visible attributes respectively; all modes share time boundary | Attribute helper exists; API/profile/archive projections need unification | UI-05/06/07/12, PROD-05, REL-06, QA-04 |
| Hidden information | Hidden stats and exact similarity bonuses only in Producer; other details per SCOPE-06 matrix | Raw state endpoints can bypass helpers; no claim of complete filtering | PLAY-03/04, REL-06, PROD-05 |
| Narrative library | Nine reachable non-twist categories; 330-template planning target with quality gates | 77 files/entries inventoried across ten categories, not 77 proven reachable release templates | NAR-01 through NAR-12, TOOL-01 through TOOL-08, CONTENT-01 through CONTENT-12 excluding CONTENT-06 |
| Factual continuity | Earlier-event references, distinct voices, diary filter and curated finale recap | Primitives exist; timing, selection, factuality and content expansion pending | NAR-01 through NAR-12, CONTENT-01/07/08/09/10/11/12 |
| Producer interventions | Future-boundary attribute changes/modifiers, conditional nominations, typed argument/bonding triggers | Controls exist; queue, actual-HoH consistency, validation and provenance need changes | PROD-01 through PROD-05, PLAY-01, SAVE-03/10, REL-05 |
| Producer provenance | Applied changes labelled; modified appearances/careers distinguishable; all vs unmodified leaderboards | Release policy selected; persistence/filtering implementation pending | PROD-04, SAVE-16, UI-09 |
| No-twist enforcement | No enabled twist UI/API path in release; incompatible legacy saves are not silently converted | Setup offers none, but API/producer/load enforcement still required | UI-03/12, PROD-02, RULE-09, SAVE-02/12, QA-02/03 |
| Legacy/archive | Seasons, houseguests, memorials and leaderboards; historical identities preserved | Pages/profiles exist; naming, pagination, old-save and large-universe QA pending | UI-07/08/09, SAVE-15/16, QA-08 |
| Career metrics | HoH/veto wins, championships, best finish, seven days per week present | Aggregates implemented; final-three and filtering reconciliation still required | SAVE-16, UI-07/09, RULE-10 |
| Aging/reputation/mortality | Existing persistent-universe systems, with correct once-only chronological updates | Implementation exists; chronology and lifecycle acceptance remain open | SAVE-07/08/15, RULE-08/11, QA-08 |
| Rewind and replay distinction | Historical viewing is safe; destructive rewind must restore causal state and obey completed-season policy | Snapshot support exists but does not establish complete restore | SAVE-01 through SAVE-10, PLAY-04/09, UI-14, QA-05 |
| Backup, update, recovery | Discoverable saves; consistent export/restore; migration and interrupted-write recovery | Not established by current tests; explicit release acceptance required | SAVE-09 through SAVE-14, SHIP-08/09, QA-05 |
| Accessibility | Keyboard/dialog focus, reduced motion, readable backgrounds, zoom, graph alternative | Some styling exists; end-to-end checks pending | ACCESS-01 through ACCESS-07, UI-06, QA-07/09 |
| Branding/content | BB-Sim; Legacy; adult editorial audience; non-graphic romance and off-season mortality | Existing show-themed names/assets require copy and provenance review | CONTENT-01/11, UI-10/13, ACCESS-07, SHIP-09/11/12 |
| Onboarding/preferences | Concise first-run guide/content note; persistent accepted viewing preferences | Guidance/settings integration still required | UI-10/11/12, ACCESS-05, QA-09 |
| Reliable local execution | One local operator, loopback service, retry-safe operations, reconnect/resync | Basic key/locks/reconnect exist; full coordination and launcher handling pending | REL-01 through REL-10, SHIP-01/03/06, QA-02/03/04/05 |
| Reproducibility | Declared rules/content/save versions; seed-based gameplay within that contract | Seeds exist; restart/rewind/cross-version boundaries need testing | SAVE-02/05/10/12, BASE-01/04/05 |
| Release quality/support | Clean-build CI, exact-artifact regression, meaningful playtests and documented support | Historical green claims insufficient; use the actual completion ledger | BASE-01 through BASE-08, QA-01 through QA-12, SHIP-09 through SHIP-13, GATE-00 through GATE-05, ACCEPT-01 through ACCEPT-12 |

## Explicit deferrals and inactive conditions

| Feature / historical promise | Disposition | Why / treatment of existing code | Traceability |
|---|---|---|---|
| Double eviction, battle back, secret power, Pandora's Box, hacker | Inactive conditional | Development modules retained; unsupported through release UI/API | SCOPE-04; TWIST-01 through TWIST-06 |
| Twist narrative expansion | Inactive conditional | Deferred 20-template budget; existing six twist templates do not count as release reachability | SCOPE-04/07; CONTENT-06 |
| Supported Docker player distribution | Inactive conditional | Developer recipe only; chosen player route is the ZIP/launcher | SCOPE-01; SHIP-04 |
| Public hosted service, accounts and shared-universe permissions | Inactive conditional | Local application selected; distributing a download does not activate hosted-service work | SCOPE-01; HOST-01 through HOST-04 |
| Human-controlled houseguest / point-buy | Deferred | Requires a separate decision/action loop and information model | FUTURE-01 |
| Full multi-week arc/pacing director | Deferred | First release provides factual callbacks and curated recaps without a new arc scheduler | FUTURE-02 |
| Configurable difficulty/competition exponent, escalating difficulty, jury/season-format sliders | Deferred | One fixed Classic format; internal tuning remains BAL work | SCOPE-02; FUTURE-03 |
| Progressive numeric attribute discovery | Deferred | Explicit 6/13/18 information modes cover release; no evidence-unlock subsystem | SCOPE-06; FUTURE-03 |
| Manual retirement/unretirement tools | Deferred | Bench by leaving a guest unselected; mortality/eligibility still apply | SCOPE-05; future roster-customisation work under FUTURE-03 |
| Multi-part final HoH / interactive jury speeches | Deferred | One final HoH and existing jury-perception voting; no invented speech bonus | SCOPE-02; FUTURE-03 |
| Clean-language toggle | Deferred | Adult editorial scope disclosed; no claim of a censored variant | SCOPE-08; future presentation preferences |
| Video backgrounds, portraits, sound or voice acting | Deferred | Curated static images and reduced-motion support are sufficient | FUTURE-04 |
| Season sharing/community/mod authoring UI | Deferred | Local universe backup is included; public sharing and authoring UI are distinct | FUTURE-05 |
| Online multiplayer/cloud sync/remote telemetry/automatic updater | Deferred | No selected online gameplay/service; manual package updates still need recovery | SCOPE-01; FUTURE-06 |
| Other OS/browser targets and localisation | Deferred | Windows 11 x64 Edge/Chrome targets selected; narrow layout is not mobile support | FUTURE-07 |
| LLM narrative/provider selection | Removed from active direction | Existing authored-library decision stands; not a required future feature | Narrative pivot decision; SCOPE-07 |
| Automatic alliance-exposure narration | Deferred production behaviour | Suppressed internal churn remains suppressed; reclassify dead templates and do not count them toward production variety | SCOPE-07; NAR-04, TOOL-03 |

All twelve C-class checklist items are inactive under this selected scope: CONTENT-06; TWIST-01–06; SHIP-04; HOST-01–04. They remain unchecked. Required enforcement, compatibility handling and truthful UI/documentation remain required even when their experimental feature is deferred.

## Technical decisions still open

Finishing product scope does not prematurely close PLAY-01 (technical projection/cursor design), SAVE-06 (completed-season rewind policy and safe implementation), SAVE-08 (universe chronology/concurrency), REL-08 (measured performance budget), SHIP-01 (packaging toolchain/lifecycle ownership), or SHIP-12 (public branding/ownership clearance). Their implementation must satisfy the selected release contracts; they are not permission to quietly expand or contradict them.

NAR-04 becomes execution of the selected suppression policy: reconcile templates/routing and prove production reachability. SCOPE-09 does not mark that work done. Clean-machine install, game-rule regression, narrative writing, asset clearance and external playtests have not been performed by publishing this matrix.

## Delivery order and change control

BASE-01/02/03/06/07/08 are complete. The [development foundation review](baselines/2026-09-06-development-foundation.md) records 324 passing tests, clean frontend builds, runtime-only verification and a setup-to-Legacy browser smoke. BASE-04/05 are implemented and locally verified but remain open for clean-machine/hosted-CI acceptance; GitHub repository access returned 404. The browser findings prioritise existing playback and narrative UI tasks. The milestone order remains: safe rules/state, complete viewing experience, content and balance, product beta, then exact-artifact release acceptance. GATE-00 is not yet closed.

If any scope choice changes, update this matrix, the relevant decision section, affected checklist criteria/classifications, milestone gates and MEMORY.md together. Preserve completed evidence as dated history. Reopening twist/public-hosting scope activates its C items rather than falsely treating them as already complete.

## SCOPE-09 QA

Review status: PASS (2026-09-06). Lead review mapped the existing setup, dashboard, producer, profile/archive and narrative capabilities plus historical roadmap promises to the included/deferred rows. Each row has checklist ownership or an explicit scope deferral. The review covered rules, visibility, producer timing, content/branding and delivery as one contract, then checked the matrix against all seven per-scope QA records.

Automated documentation QA verifies unique task IDs, source-file links and heading anchors, valid task references, the twelve inactive conditional items, content-budget arithmetic and completion status. Separate executable checks verified jury/round arithmetic for every supported cast size, all rookie/veteran count mixes and the exact 18-attribute partition against the model enum. Final file-hash comparison protects the six pre-existing gameplay/content modifications. Nine scope items are complete; no gameplay, packaging, release gate or playtest item is completed by this documentation evidence.

QA was performed by the implementing assistant with a separate final reread and structural checks, not by an independent QA agent. No new game-engine suite, browser playthrough or installer test is claimed. BASE-01 was next when this scope review completed; subsequent completion evidence is recorded in the checklist ledger.
