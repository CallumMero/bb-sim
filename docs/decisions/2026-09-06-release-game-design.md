# First-release game-design decisions: SCOPE-02 to SCOPE-08

Date: 6 September 2026  
Owner: BB-Sim lead developer (assistant), executing the user's instruction to complete the remaining scope items.  
Authority: selected release contracts. These specify what to build; they do not claim the current implementation already conforms. The [completion checklist](../product-completion-checklist.md) tracks implementation separately.

The [SCOPE-01 local Windows delivery decision](2026-09-06-first-release-audience-and-delivery.md) remains in force. Each section below records a decision, current-code differences, owning implementation tasks and task-level QA. Only reviewed scope items may be checked off.

## SCOPE-02: Playable season contract

### Selected format

The first release has one fixed **Classic** format: 12–18 houseguests inclusive, a final two, and a seven-person jury. Ten-player seasons remain engine regression fixtures rather than a setup option. Invalid release configurations are rejected before creating a season. Existing nonconforming saves need an explicit compatibility policy; do not silently change their rules.

There are no first-release rule sliders for jury size, finale threshold, season length or competition difficulty. The rules below are BB-Sim's own declared format, not a claim to reproduce every version of the television show.

### Ordinary round: four or more active houseguests

| Stage | Rule |
|---|---|
| Day 1: HoH | First round: every active guest competes. Later ordinary rounds: the previous round's HoH cannot compete. Competition attributes, category and modifiers determine a weighted draw, not an automatic winner. |
| Day 2: social play and nominations | The actual HoH nominates two different active guests. The HoH cannot be nominated. Valid producer instructions may change the nomination choice under SCOPE-03; they cannot rewrite who won HoH. |
| Day 3: veto competition | HoH and both nominees participate, plus three randomly drawn distinct remaining guests, or all remaining guests if fewer than three. Maximum six participants. |
| Day 4: social play and veto ceremony | The veto winner chooses save nominee A, save nominee B, or do not use it using weighted decision probabilities. A nominee winning veto is strongly biased toward self-save but a rare valid alternative remains possible. |
| Replacement | The HoH chooses an active replacement excluding the HoH, both original nominees and veto winner. A veto action with no legal replacement is unavailable before selection; do not narrate a save and undo it afterward. |
| Days 5–6: campaigning | Social/campaign effects can influence the final eviction probabilities within their defined bounds. |
| Day 7: eviction | Active guests other than the HoH and two final nominees cast one weighted ballot each to evict. Higher total loses. HoH casts a separate deciding ballot only if the ordinary tally ties. That ballot is also a weighted choice; exact equal probabilities yield a seeded 50/50 draw. |

At final four, all four play veto and there is one ordinary eviction voter. A veto outcome must leave exactly two valid nominees and one valid non-HoH voter. If the only replacement would be a protected veto winner, that save action is unavailable. This is an explicit legal-action rule, not an exception swallowed by a generic error handler.

The displayed count must distinguish ordinary ballots from an HoH tie-break. No voter, nominee or evictee is included twice. Finish position is the active count immediately before that eviction.

### Final three and finale

All three remaining guests, including the outgoing HoH, compete in **one final HoH competition**, using the existing endurance/mental category. The other two are automatically on the block; this counts as a nomination for their histories. There is no veto competition or replacement ceremony in this round. The final HoH casts one weighted eviction choice between the other two, selecting the final two indirectly. It is presented as the sole eviction vote, not a tied house vote.

This final-three round counts as one week. Credit its HoH win normally and award no veto win. After its eviction, the final two receive a closing recap and jury-result reveal without another simulated week. Multi-part final HoH and an interactive speech minigame are deferred. Finale prose describes recorded achievements; it does not introduce an unmodelled speech bonus.

The **last seven evictees, finishing ninth through third**, make up the jury. In an ordinary round, jury entry starts when an eviction leaves eight active guests. Earlier evictees are outside the jury. Each juror casts one weighted ballot for a finalist to win, using the existing jury-perception model; four or more votes wins. Finalists do not vote.

A seven-ballot jury cannot tie. A missing/duplicate juror is invalid state to recover, not permission to invent a substitute voter. The existing last-juror deciding-vote mechanism may be retained for explicitly supported older/custom even-jury saves under the compatibility policy: display the tied ordinary count and separate deciding ballot. It must never quietly activate to conceal a malformed Classic finale.

### Length, randomness and history

For starting cast size N, there are N−3 ordinary rounds, one final-three round and N−2 total weeks. The full release range therefore lasts 10–16 weeks. Keep the existing career convention of seven days per week present: evicted in week W means W×7 days; both finalists receive (N−2)×7. The jury reveal adds no days or competition wins.

Gameplay choices use the persisted seed and recorded rules version. Legal eligibility may be deterministic; an eligible competition or strategic choice remains probabilistic. Animation and narrative cannot reroll or drive outcomes. Mathematical floors and balance constants are owned by RULE/BAL work, not exposed as difficulty settings.

### Code reconciliation and implementation owners

`weekly_loop.py` currently defaults `jury_start` to 9 remaining, which yields eight jurors with a final two. The selected seven-person jury requires a threshold of 8 and validation of final membership. The generic weekly path currently reaches final three with normal veto handling, while competition eligibility excludes outgoing HoH without the selected final-three exception. Both require explicit final-three handling.

`voting.py` currently chooses the greater probability for an unequal HoH tie-break. The selected rule uses a weighted draw. Current day sequencing and unavailable veto actions also require reconciliation with this contract. These are identified changes, not completed fixes.

Owners: RULE-01 through RULE-10, BAL-02/07/09, PLAY-05/08, SAVE-02/10/12/16, NAR-05, UI-03 and QA-03/04. Apply rule-version compatibility before altering existing saves. Do not infer that the whole RULE workstream is complete because this rule sheet is complete.

### SCOPE-02 QA

Review status: PASS (2026-09-06). Lead review covered every listed acceptance condition and compared the named code paths. An executable arithmetic check confirmed seven jurors (places 9–3) and N−2 total rounds for every cast size 12–18. No game-engine tests were rerun: rule implementation and compatibility remain open.

## SCOPE-03: Spectator and producer boundaries

### Selected model

Keep week-at-a-time simulation, with a separate persistent viewing cursor. The player watches committed events in chronological order. Event, competition, ceremony, day and week controls advance the same cursor. Pause pauses presentation; it does not undo a completed calculation. Simulate another week only when the preceding week's reveal is finished or the user deliberately skips it. End-season may compute the remaining season and move to the complete recap by explicit request.

Producer mode enables more information and intentional interventions. It does not grant automatic visibility of unrevealed outcomes: use the same reveal controls to see later results. Switching modes alone never changes outcomes or marks a season as modified.

### Control and effective-time policy

| Control | Release policy | Effective time and validation |
|---|---|---|
| Change a base attribute | Supported for a selected active season guest, values 1–100 | Queue for the next unsimulated round boundary. State the new value and affected attribute. Season-local override only; do not overwrite a returning guest's global prime baseline. |
| Temporary attribute modifier | Supported, labelled as a modifier rather than a guaranteed probability/winner adjustment | Queue for next round; state attribute, magnitude, duration and every system the attribute can affect. Reuse validated modifier rules. Do not advertise exact win percentages that the implementation cannot directly set. |
| Nomination instruction | Supported as “if this guest wins HoH, nominate these two” for the next ordinary round | Chosen potential HoH and two different targets must be active. Apply only if that guest actually wins and both targets remain legal. Otherwise expire with a reason. Never overwrite the competition winner. Unavailable in the final-three round. |
| Trigger an argument or bonding beat | Supported for two distinct active guests using typed, authored event payloads | Queue at next round's opening social boundary before its HoH. Argument applies the existing −4 Composure/two-day modifier; bonding applies +2/two days, subject to shared modifier bounds. Record both actors and the producer origin. Do not accept arbitrary JSON state changes. |
| Twist injection | Unavailable in the first-release policy | SCOPE-04 controls all UI and API paths; a producer key cannot bypass the no-twist format. |
| Rewind | Existing action retained subject to SAVE-06's unresolved completed-season policy | Explain what is removed, restore causal state and viewing cursor together, then permit a different future intervention. Never secretly regenerate a previously revealed result. |
| Save backup, history and mode selection | Supported as viewing/storage operations | They do not change gameplay or mark the season as producer-modified. |

An opening producer social beat occurs before the ordinary Day 1 HoH, or before the final HoH where applicable; it does not add an extra day. Attribute modifiers may affect more than competitions, so the UI must explain their actual scope. Changing a modifier's duration or stacking policy is RULE-08 work rather than a hidden side effect of this scope decision.

### Queue, failures and history

Only the next unsimulated round can receive new gameplay interventions. Show its week number and whether it is an ordinary or final-three round. Drafting an instruction is not execution. A queued action can be edited or cancelled until execution starts. Reject requests made while a round is mutating state, and return a clear conflict for stale round/version references.

Validate again at execution. An invalid or no-longer-applicable action expires without partial mutation, with a recorded reason. Order accepted actions deterministically by their persistent sequence; reject conflicting nominations for the same prospective HoH instead of silently replacing one. Repeated submissions with the same request identity must not apply twice. Completed seasons reject gameplay edits; do not silently target an unrelated new season.

For each instruction retain request identity, target round, actors, before/after values, status (queued/applied/expired/cancelled), reason and producer origin. Applied interventions receive an explicit timeline label. A cancelled or expired instruction remains in the producer audit, not as a fictional event involving houseguests.

A season becomes **Producer-modified** when an intervention actually changes its simulation. Keep that provenance in saves, recaps, appearances and career profiles. Preserve the tag through rewinds so selective replays do not erase modification history. Legacy offers separate unmodified-only and all-seasons leaderboard views; career displays label their inclusion rule. Do not imply competitive fairness or online rankings for this local sandbox.

### Current differences and owners

Current producer routes can write attributes/events immediately, and forced nominations can replace the actual HoH in `weekly_loop.py`. Those behaviours must change to match the queue contract. Existing per-season locks and key checks are foundations, not complete queue/idempotency support. The current “probability adjustment” maps categories to attributes; rename/explain that behaviour rather than promising a direct odds control.

Owners: PROD-01 through PROD-05, PLAY-01 through PLAY-09, RULE-03/08/09, SAVE-01/03/05/10/16, REL-01/02/05, UI-09/11/12 and QA-04/05. This scope specifies the required presentation model but leaves PLAY-01's technical data/projection design and SAVE-06/08's storage decisions unchecked.

### SCOPE-03 QA

Review status: PASS (2026-09-06). Lead review traced the existing control inventory to the policy table and checked ordinary/final-three timing, cancellation, failure, repeat-request and history cases. A document coverage check confirmed every named control and provenance policy is present. Queue, projection and mutation tests remain implementation work.

## SCOPE-04: First-release twist policy

### Decision and unified interface policy

The supported first-release Classic format has **No Twists**. This keeps one complete ruleset while pacing, saves and normal endgame play are finished. Existing twist modules are retained as development/future work, not silently deleted or counted as release-ready.

| Surface | Required first-release policy |
|---|---|
| New Season | Display “Classic: No Twists” as format information. Do not show a fake choice or a “temporarily disabled during cleanup” promise. |
| Producer panel | Omit twist injection controls from the release UI; retain the other SCOPE-03 controls. |
| Season creation/API | Accept only the no-twist release configuration. Nonempty twist schedules, nonempty double-eviction-week lists and non-none twist choices fail before writes. Validate other legacy power flags/aliases too; unknown active-rule options must not bypass the format. |
| Producer API | Reject twist injection with an explicit unsupported-in-this-format response, even with a valid producer key. |
| Load/import | Identify a saved twist-enabled or unsupported custom ruleset. Do not strip its configuration and resume as Classic. Offer compatible-version guidance or read-only history/backup access until an explicit compatibility implementation supports it. |
| CLI/development | Experimental twist execution may remain available in developer tools, clearly labelled and isolated from release player saves. It is not advertised as a supported install/play path. |
| Narration/release claims | Do not promise a twist category firing in ordinary Classic seasons. Development templates remain in inventory but are excluded from first-release reachable-coverage claims. |

### Explicit disposition of the implemented modules

| Type | First-release disposition | Reason to retain for future review |
|---|---|---|
| Double eviction | Deferred | Quick-cycle HoH/veto/vote rules and career/event accounting need alignment. |
| Battle back | Deferred | Return eligibility, jury membership and days/finish records need additional lifecycle work. |
| Secret power | Deferred | Discovery, ownership, target restrictions and expiry require a complete release contract. |
| Pandora's Box | Deferred | Optional effects need validated timing, disclosure and persistence. |
| Hacker | Deferred | Nomination interference needs integration with the final nominee/eligibility history. |

The no-twist boundary is required release implementation. It is owned by UI-03/12, PROD-02, RULE-09, SAVE-02/12 and QA-02/03. Do not treat it as optional merely because twist implementation is deferred. Existing setup already offers only “No Twists,” but producer/API and load enforcement do not yet satisfy this unified policy.

TWIST-01 through TWIST-06 and CONTENT-06 are **inactive conditional tasks**, kept unchecked. Re-activating any requires a new explicit scope decision, the selected type's complete rules and integration tests, and a review of saves, pacing and content. The first-release template target becomes 330 reachable non-twist templates, subject to coverage quality; the 20-template twist budget is future work. The current 77-file inventory remains unchanged and includes six development twist templates.

### SCOPE-04 QA

Review status: PASS (2026-09-06). Lead review reconciled the selected UI/API/documentation policy, inventoried all five twist types and checked import/legacy-option bypasses and enforcement ownership. The reduced content budget was checked arithmetically. This is policy agreement; runtime enforcement remains an explicit required implementation gap.

## SCOPE-05: Returning casts and identity

### Decision

First release includes **rookie-only, mixed and all-returning casts** through the normal setup UI. Total cast size remains 12–18. For N slots the user may draft any number V of eligible veterans from zero through N and generate exactly N−V rookies. Do not impose an artificial rookie quota or silently replace a rejected veteran with a random new person.

Retain the current generated-rookie age range of 21–45. Returning guests use their current universe age, which may exceed 45; there is no new upper-age retirement cutoff in this scope. Age effects and mortality continue through existing universe systems subject to SAVE verification. The cast is adult-only.

### Eligibility and drafting rules

| Situation | Decision |
|---|---|
| Living, available guest with at least one completed season appearance | Eligible veteran if not otherwise reserved/active. |
| First-time/generated guest or identity from an abandoned week-zero setup with no completed appearance | Not presented as a veteran. New-generation and abandoned-save policies must prevent stray setup identities appearing as established contestants. |
| Deceased guest | Visible in memorial/history; never eligible for new casting. |
| Guest active in another season | Unavailable. Validate authoritative active-season membership as well as the global status flag so stale flags cannot permit duplicate casting. |
| Same global guest selected twice | Reject by global ID, regardless of displayed name. |
| Two different guests with identical names | Allowed, but disambiguate with profile/age/appearance context. Never merge their careers by name. |
| Requested veteran becomes unavailable before confirmation | Revalidate at commit and explain the affected slot. Do not partially create or silently substitute the cast. |
| Not enough eligible veterans for all-returning cast | Keep confirmation unavailable with a clear count; offer the deliberate choice to add rookies. |
| Manually retired guests | A manual retirement/unretirement feature is deferred; leaving a guest unselected is the first-release bench workflow. No existing retired status is assumed. If a future/imported format carries retirement state, fail compatibility validation rather than silently re-enable that guest. |

The setup preview lists rookies and veterans distinctly. Rookie names can be edited; returning identity and historical names are not rewritten by the first-release draft flow. Previewing, searching or cancelling a draft must not age the universe, reserve a guest permanently or create a completed appearance. Generate/commit the new season atomically on confirmation, and make that week-zero save resumable.

### Persistence and history contract

Use one global identity with a new season-local identity for each appearance. Copy the correct age-adjusted attributes, reputation and direction-specific relationship memory into the new season. Apply years-apart decay and partner/breakup consequences once at their defined lifecycle boundary, not every time the setup page is opened. Explain veteran status and previous results through the profile UI without showing the unrevealed future of an active appearance.

No cloud account or cross-universe identity merge is included. The exact universe chronology/concurrent-season rule remains SAVE-08; this eligibility contract must hold whichever implementation that decision selects. Opening another season cannot make an already active guest eligible.

### Current differences and owners

The engine supports global profiles and drafting; the setup currently sends an empty `draft` and generates the whole cast. `global_houseguests` currently has available, active-in-season and deceased statuses, not a retired state. The roster availability query filters status but does not by itself establish completed-appearance qualification or protect against stale membership data. These are frontend/validation integration requirements, not a new global-roster rewrite.

Owners: UI-03/04/07/15, SAVE-01/07/08/12/15/16, PROD-02, RULE-08/11 and QA-03/06/08. Manual retirement is tracked as a deferral in the release-scope matrix; age eligibility does not imply that mortality or age tuning has passed QA.

### SCOPE-05 QA

Review status: PASS (2026-09-06). Lead review covered every eligibility row and checked it against current roster/schema/setup paths. An executable check covered every rookie/veteran mix for cast sizes 12–18. Retirement, age limits, abandoned setup identities and unavailable-at-confirmation cases have explicit policies. Runtime draft/persistence tests remain open.

## SCOPE-06: Information visibility

### Modes and principles

Retain the existing three mode identifiers: `tv_viewer` (default), `feedster` and `production`. Present them as **TV Viewer**, **Feed Viewer** and **Producer**. Information mode and time position are separate: every mode respects the same reveal cursor. Choosing Producer does not reveal a future competition result or silently run the next week.

The television-style audience may see a private alliance or confessional after that beat is revealed; this is audience knowledge, not proof that every houseguest knows it. Do not feed viewer knowledge back into houseguest decisions. Progressive unlocking of hidden numeric attributes from observed behaviour is deferred.

### Attribute contract

| Attribute group | Exact members | Availability |
|---|---|---|
| Visible (6) | Strength, Endurance, Agility, Stamina, Intelligence, Charisma | All modes, on profile drill-down; story view avoids a wall of numbers. |
| Additional (7) | Memory, Creativity, Focus, Persuasion, Empathy, Adaptability, Composure | Feed Viewer and Producer, on drill-down. |
| Hidden (5) | Deceptiveness, Perceptiveness, Game Awareness, Risk Tolerance, Loyalty | Producer only. |

Profiles distinguish base, current and effective values where these are shown. Hidden fields are omitted, not replaced by fabricated estimates. Archetype labels may be shown as the game's casting archetype, not as evidence for an exact hidden stat. Narrative can describe an actual betrayal without exposing a hidden Loyalty score.

### Interface and API information matrix

| Information | TV Viewer | Feed Viewer | Producer |
|---|---|---|---|
| Revealed HoH, nominees, veto, evictee, jury/winner result | Story and readable records | Same, more detail available | Same reveal boundary |
| Competition win probabilities | Optional odds/wheel detail before the revealed competition result, with eligible contestants only | Same plus visible-input explanations | Same plus all relevant input diagnostics; no future result |
| Votes | Revealed tally; per-voter choice available after eviction reveal | Also optional recorded vote probabilities after that reveal | Also full input diagnostics after that reveal |
| Relationships | Factual descriptions tied to revealed interactions; no exact directional scales | Exact affinity, strategic assessment and trust on drill-down, labelled by direction | Same plus developer diagnostics |
| Alliances | Names and members at the viewed point once their formation/relevant beat is revealed | Also event-time strength, stability, integrity, secrecy and fracture risk on drill-down | Same plus full diagnostic factors |
| Threat | Low/medium/high label with a short factual explanation at the viewed point | Also exact heat and available historical changes | Also calculation details |
| Similarity bonuses | No exact bonus or hidden demographic weighting | No exact bonus | Inspectable explanation and values; changing them directly is not a release control |
| Confessionals | Authored lines at their reveal point | Same | Same plus selection diagnostics |
| Producer audit | Applied changes labelled in the story; season modification badge | Same | Also queued/cancelled/expired requests and full before/after records |
| Career/history | Completed-season facts; current appearance clipped to its reveal position | Same, respecting attribute visibility | Same, with full completed-history diagnostics |

Define qualitative threat labels from the engine's shared classification function so screens and templates agree. No UI-specific reimplementation of threshold numbers. Current-season career aggregates must not expose an unrevealed champion or future competition wins.

### API and persistence contract

The selected mode and reveal cursor determine a shared response projection for season state, profiles, attributes, relationships, alliances, competitions, narrative, archives and WebSocket messages. A correctly filtered list endpoint cannot be undermined by a raw full-state/profile endpoint. Producer-only diagnostics require the local producer access context; a query-string value alone must not grant that access. UI hiding is not the data contract.

This is consistency and spoiler protection for one local user, not a claim that someone with direct access to their own database cannot inspect it. Public-user authorisation remains outside this release. Mode changes are explicit and reversible, preserve playback position, and never mark a season as gameplay-modified.

Keep sufficient event-time facts to reconstruct the viewed position; do not expose current end-of-week alliance members as historical membership. Completed seasons can be read to their end deliberately, while stored text remains canonical. A replay view is a viewing action, not an implicit destructive rewind.

### Current differences and owners

The attribute helper already partitions all 18 attributes into these 6/7/5 groups. Some current API paths return full houseguest state or allow a production query directly, and the alliance endpoint returns raw database columns. A uniform time/mode projection is not implemented by those helpers alone.

Owners: PLAY-01/02/03/04/09, PROD-05, UI-01/05/06/07/09/12, REL-03/04/06, SAVE-05 and QA-04/06. Feed Viewer is a supported information mode; progressively revealing previously hidden scores is not.

### SCOPE-06 QA

Review status: PASS (2026-09-06). An AST-based check against AttributeName confirmed the 6/7/5 groups partition all 18 attributes exactly once. Lead review traced the matrix across profiles, events, archives and API/WebSocket projections, and checked mode switching against SCOPE-03. This establishes the policy; leakage and access-control implementation tests remain open.

## SCOPE-07: Narrative and broadcast experience

### Release ambition

Use the existing authored, condition-triggered event engine exclusively. No LLM, hosted generation or procedural text that can invent game facts is part of release. Narration explains the simulation and cannot apply state changes. Include truthful references to earlier events and a curated finale recap. Defer a persistent multi-week arc director, mood-based scheduling of gameplay events, voice acting and interactive speeches.

Characters should feel distinct through their archetype, traits, emotional state and actual history. A casting archetype is a starting point, not a license to make every guest of that type use the same catchphrase or pursue identical strategy. Preserve the agreed petty, performative, occasionally self-aware confessional style.

### Screen-level broadcast contract

The default dashboard opens on **The Week**, an ordered story feed at the saved reveal cursor. Its first screen contains the current week/phase, the newest meaningful beat with named participants, a concise cast-status strip and the primary next action. “Why this happened” opens a readable detail panel subject to SCOPE-06. Numbers, relationships, profiles and competition odds remain reachable without dominating the feed.

Mandatory beats are HoH, nominations, veto result/ceremony where applicable, eviction, final HoH, sole final-three eviction and jury/winner reveal. A final-three round must not fabricate a veto beat just to fill the usual layout. Interleave selected social beats and confessionals while preserving chronology. Events and their narration appear as one linked beat rather than duplicate records in separate feeds.

Keep Diary Room available as a filtered view of already revealed confessionals. Keep timeline/history navigation for earlier weeks, explicitly distinguish “view history” from “rewind simulation,” and preserve the current reading position. Fast-sim can open a complete season recap only by the user's explicit end-season choice.

### Content scope and reachability

The first-release planning budget is **330 non-twist templates across nine production categories**: competition 45, nomination 40, veto 30, eviction 40, social 45, diary room 50, betrayal 30, alliance 25 and jury/finale 25. The old 350 total includes a deferred 20-template twist allocation. Count current files separately from reachable release content: 77 current templates include six twist templates and may include additional suppressed or shadowed entries.

Keep the current rule that ordinary alliance exposure is not automatically narrated, to avoid repeating internal churn. Exposure templates may remain developer fixtures, but cannot count toward the 25 production alliance templates unless a later approved exposure policy makes them reachable. Formation, meaningful departure/collapse and betrayal provide the release alliance story. This specifies the release policy; NAR-04 still owns retiring/reclassifying dead production entries and verifying routing consistency.

Give capped/suppressed events a recorded disposition at their actual occurrence. Do not bring a week-two alliance formation forward as a week-five “new alliance” to fill a later budget. Continuity references must use recorded earlier state, not infer a relationship arc from two unrelated lines.

### Quality rubric and release gates

| Dimension | Required acceptance evidence |
|---|---|
| Factuality | Zero incorrect actors, fabricated coalitions/motives/achievements, unrevealed outcomes or unresolved placeholders in release acceptance scenarios. Each new conditional template has one matching and one near-miss negative scenario. |
| Coverage | Every mandatory beat has a truthful fallback. Common full contexts have at least three eligible alternatives before cooldowns. Runtime reports distinguish matching, selection, suppression and unavailable categories. |
| Voice | A reviewer scores character fit and distinctness from 1–5, using anchored examples: 1 means interchangeable/contradictory voice, 3 means fitting but generic, 5 means distinctive and fitting. Target at least 4 for both dimensions on the reviewed sample; rewrite any contradictory line regardless of average. |
| Readability | Story beats name the people and consequence without raw field names or unexplained numbers. Most primary commentary beats are one or two short paragraphs. Test long names and small layouts rather than enforcing an arbitrary word count on every situation. |
| Repetition | No avoidable adjacent identical commentary. Sample seasons report fallback share and template concentration; agree category thresholds from evidence under CONTENT-09 before final library acceptance. |
| Continuity | Earlier-eviction, alliance and repeat-nomination references resolve to real facts; required events remain chronological and quiet weeks are allowed. |
| Pacing and closure | At least ten full-season editorial reads across varied casts, plus QA-09/10 first-time playtests. Readers can identify people, a consequential move and why the winner won the jury tally; do not require one prescribed dramatic arc. |

Counts alone cannot pass the release gate. CONTENT-12 may record a smaller revised target only with explicit evidence and scope change, not by silently treating duplicates or unreachable templates as variety. Template thresholds, caps and voice examples remain configurable authoring details under TOOL/CONTENT, not undisclosed changes to simulation outcomes.

### Current differences and owners

The event engine already supports tiers, cooldowns and continuity. The current dashboard begins on the house panel, and `EventCard.tsx` exposes raw descriptions/JSON when expanded. Linking authored narration into the main feed and making history reflect the reveal cursor are required UI work. Current eventkit one-key coverage probes do not prove this rubric has passed.

Owners: NAR-01 through NAR-12, TOOL-01 through TOOL-08, CONTENT-01 through CONTENT-12 excluding inactive CONTENT-06, UI-01/02, PLAY-03/04/08 and QA-04/09/10. Future arcs remain FUTURE-02, not a hidden prerequisite for first-release continuity.

### SCOPE-07 QA

Review status: PASS (2026-09-06). Lead review checked consistency with SCOPE-02/04/06 and the earlier narrative pivot. The nine category budgets sum to 330; all seven rubric dimensions and the screen-level contract are present. Suppressed exposure templates and future arcs are excluded from release readiness claims. Content production and playtest gates remain open.

## SCOPE-08: Branding, audience and content boundaries

### Name and public copy brief

Use **BB-Sim** as the selected product name and **A reality-competition simulator** as its descriptive subtitle. Use **Legacy** as the player-facing archive/roster destination, replacing the current “Big Brother Legacy” label during UI finishing. Keep the technical project folder and local data namespace stable; a copy change must not orphan saves.

| Surface | Selected label / copy direction |
|---|---|
| Title | BB-Sim; subtitle “A reality-competition simulator” |
| Main menu | New Season; Legacy; Resume Season |
| Default live dashboard | The Week; current phase; Continue / Next Event as appropriate |
| Setup | Classic Season; 12–18 houseguests; No Twists; rookie/veteran draft |
| Archive subviews | Seasons; Houseguests; Memorials; Leaderboards |
| Information modes | TV Viewer; Feed Viewer; Producer |
| Modified save badge | Producer-modified, with a clear explanation |

Proposed product description: “Build a cast, watch the alliances shift, and follow a season to its jury verdict. Return to a universe that remembers its houseguests.” This is target copy to use only when the represented features pass their release gates. Do not claim official endorsement, a television-show licence, human-like general intelligence, infinite unique writing, perfect reproducibility across versions, online multiplayer or features outside the scope matrix.

The name choice is a creative/product decision, not trademark or asset clearance. SHIP-11/12 remain release checks for the intended distribution. If clearance requires a public-name revision, record a replacement decision and update copy without silently changing storage identifiers.

### Audience and writing boundaries

Target an **adult audience, 18+**, as an editorial positioning choice rather than a formal age-rating certification. All generated rookies remain 21–45 and returning cast members are adults under SCOPE-05. Do not claim a platform rating until the relevant release process establishes one.

| Content | Selected treatment |
|---|---|
| Strategy and arguments | Petty, cutting, performative dialogue, deception, jealousy and rivalry are welcome. Keep accusations anchored to fictional character behaviour and perspective. |
| Profanity | Allowed when it fits the speaker and moment; avoid using swearing as a substitute for distinct voice. A separate clean-language mode is deferred. |
| Showmances | Flirting, attraction, consensual adult romance, jealousy and non-graphic intimacy. Imply private sexual activity rather than describe explicit acts. Do not fabricate mutual attraction from only one person's state. |
| Betrayals and breakups | Emotional consequences and unpleasant behaviour are allowed; narrate what happened without turning a mechanic into an unsupported diagnosis. |
| Mortality | Non-graphic, off-season universe aging/mortality with a respectful memorial entry. No surprise in-house fatality mechanic, gore, or invented medical cause of death. |
| Identity and appearance | Character conflict should arise from behaviour, choices and relationships. Do not author demographic caricatures or identity-directed slurs as default entertainment. |
| Real people and affiliation | Release ships fictional generated guests. Do not imply that a user-entered name describes an actual person's conduct or that the game is officially affiliated with a broadcaster. |

Provide a concise first-run content note covering mature language, romance, interpersonal conflict and off-season mortality. It is informational, not a fabricated rating or age-verification system. Acknowledgement should not recur on every launch. Existing probability and personality systems remain responsible for gameplay; the content note does not change outcomes.

### Art and presentation brief

Keep the current dark/navy interface with gold and teal accents, legible text and restrained animated backgrounds. Use a clean BB-Sim wordmark and readable type. Prioritise houseguest names, status and story over decorative motion. Every relevant visual must pass ACCESS checks, especially contrast on changing photographs and reduced-motion behavior.

Use only assets with recorded permission/provenance suitable for the selected distribution, or create/obtain replacements. Existing house photographs and the current show-themed logo are reference/development assets until cleared; their presence on disk does not approve shipment. Original or cleared static room imagery is sufficient; video loops, portraits and sound are future work, not first-release requirements.

### Current differences and owners

Current title/menu assets still say “Big Brother Simulation,” setup names seasons “Big Brother Season,” and the archive menu says “Big Brother Legacy.” Apply the chosen naming consistently during UI finishing, including alt text, window/page titles, empty states and documentation. Do not rename player-entered names or rewrite historical season titles without an explicit migration/display policy.

Owners: UI-10/12/13, ACCESS-03/04/07, CONTENT-01/07/11, SAVE-02/11, SHIP-09/11/12 and QA-06/09. Clean-language mode, official ratings work where applicable, and further media remain explicit scope/release follow-ups rather than assumed shipped capabilities.

### SCOPE-08 QA

Review status: PASS (2026-09-06). Lead editorial review checked name/copy consistency against the preceding scope contracts and the shared voice principles. Audience, romance/profanity/mortality boundaries, asset clearance and storage-name preservation are all explicit. Current UI/art differences are assigned as work, not represented as already updated or legally cleared.

## Source and completion references

The contracts were reconciled against [weekly orchestration](../../backend/app/engine/weekly_loop.py), [season/finale orchestration](../../backend/app/engine/season_manager.py), [competition eligibility](../../backend/app/engine/competitions.py), [nomination/veto decisions](../../backend/app/engine/nominations.py), [eviction voting](../../backend/app/engine/voting.py), [producer routes](../../backend/app/api/routes_producer.py), [visibility helper](../../backend/app/engine/attributes.py), [houseguest routes](../../backend/app/api/routes_houseguest.py), [roster eligibility](../../backend/app/engine/roster.py), [schema](../../backend/db/schema.sql), [setup](../../frontend/src/pages/SeasonSetup.tsx), [main menu](../../frontend/src/pages/MainMenu.tsx) and the earlier [narrative pivot](2026-06-13-drop-llm-adopt-event-library.md).

The [accepted release-scope matrix](../release-scope.md) consolidates the decisions and records final cross-scope QA. The [completion ledger](../product-completion-checklist.md#22-completion-ledger-and-change-control) records each scope separately. All selected differences from current code remain assigned implementation work; this task changed documentation only.
