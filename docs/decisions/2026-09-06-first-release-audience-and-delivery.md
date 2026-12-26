# SCOPE-01: First-release audience and delivery

Date: 6 September 2026

Status: Selected product direction; SCOPE-01 documentation QA passed on 6 September 2026. Packaging and platform validation remain future work.

Owner: BB-Sim lead developer, executing the user's instruction to complete the first checklist item. The selection adopts the local-first recommendation in the reviewed completion plan; it does not imply that every other proposed scope decision has been accepted.

Subsequent scope work is recorded in the [game-design decisions](2026-09-06-release-game-design.md) and [release-scope matrix](../release-scope.md). Statements below about other decisions being open describe the SCOPE-01 completion point, not the current status of those subsequent decisions.

## Decision

The first release is a **single-user, local Windows spectator simulation**, presented in a desktop browser, with a backend running on the same computer and saves stored locally. It is for people who enjoy reality-competition strategy, houseguest personalities and replayable season stories. Playing should not require programming knowledge, terminal commands, an account or a paid external service.

Producer controls remain part of the product direction. Their exact powers and effective-time rules belong to SCOPE-03. “Single-user” describes the operator and deployment model; it does not settle the separate question of whether several seasons may be active in one universe, which remains SAVE-08.

## Support targets

These are the combinations we commit to validate before release, not claims that today's working tree has already passed platform QA.

| Operating system / architecture | Browser | First-release status |
|---|---|---|
| Windows 11, x64 | Microsoft Edge, stable desktop channel | Primary acceptance target |
| Windows 11, x64 | Google Chrome, stable desktop channel | Secondary acceptance target, also required to pass |
| Windows 10, Windows on ARM, macOS, Linux | Any | Outside the first-release support commitment |
| Any platform | Firefox, Safari, mobile browsers or embedded third-party browsers | Outside the first-release support commitment |

QA will record the exact Windows build and browser version tested at release-candidate freeze under QA-07. Both selected browsers must pass on that reference Windows configuration. If a browser update changes the candidate's behaviour, retest before advertising compatibility. Other configurations may work, but are not advertised as supported without evidence.

The primary layout is desktop/laptop. The zoom, keyboard and narrow-layout checks in ACCESS-06 still apply; a narrow-layout check does not add mobile operating systems to the support commitment. Hardware and performance budgets remain REL-07/08 rather than invented requirements here.

## Installation and launch contract

The selected player distribution is a **versioned Windows x64 ZIP package with a local launcher**. The player downloads it, extracts it into a user-writable directory and runs the launcher. The package supplies the built frontend, backend runtime, required runtime dependencies, authored templates and approved static assets.

The release must not require a separate Python, Node.js, npm, Git or Docker installation, developer environment variables, or administrator privileges for ordinary launch. A supported browser must already be installed. The launcher must check prerequisites, start the local service, report startup errors clearly and open the game in a supported browser; an unsupported default browser needs clear guidance or a supported-browser choice.

The service must listen on the local loopback interface for the player package. Local port conflicts and repeated launcher invocations must be handled deliberately. Existing development/container launch commands are not evidence that this launcher or its lifecycle behaviour is implemented.

The packaging toolchain, executable signing decision, precise launcher implementation and lifecycle ownership are left to SHIP-01 and related release work. The route is decided here; the package is not built by this decision.

## Offline and network contract

After obtaining and extracting the release package on a computer with a supported browser, first launch and core gameplay must work without an external network connection. Cast generation, simulation, authored narration, local artwork, saving, loading, career history and accepted producer features must not depend on a remote API, account, activation check or hosted asset.

Downloading the package, obtaining a browser and voluntarily fetching a future update may require internet access. No in-game network service, cloud sync, remote telemetry or automatic updater is part of this decision. Such features require a separate explicit scope choice.

The browser still communicates with the local backend. “Offline” means no external network dependency; it does not mean removing the local HTTP/WebSocket service. The existing local producer-key safeguard is distinct from an external API key. How the package provisions local credentials without making the player configure them remains PROD-05 and SHIP-03; this decision does not remove the guard.

## Saves and updates

Persist the universe in local storage owned by the current Windows user, separate from the extracted application folder. The intended data root is `%LOCALAPPDATA%\BB-Sim`; final file layout and backup mechanics belong to SAVE and SHIP implementation tasks. Keep that internal data location stable or migrate it explicitly if public branding changes under SCOPE-08.

Replacing or deleting the application package must not silently delete saves. Provide a discoverable save location and a tested backup/restore procedure before release. Do not promise cloud backup, cross-device synchronisation or multi-user ownership. No existing database is moved or migrated by this documentation task.

## Why this route

The existing Python/FastAPI, React and SQLite architecture already suits local simulation. Keeping that architecture avoids adding hosted accounts, operating costs and shared-server coordination before the core season experience is complete. A bundled launcher removes the developer setup burden while preserving the existing browser interface.

A source checkout remains a development workflow. Docker can remain an optional developer recipe, but it is not a supported first-release player distribution. Public downloadable software is distinct from a public hosted service: a downloadable local package still requires release-artifact and asset-provenance checks, while the HOST work is not activated by distributing that package.

## Checklist consequences

| Checklist area | Effect of this decision |
|---|---|
| SCOPE-01 | Can close once this decision's completeness and consistency QA passes. |
| SCOPE-02 through SCOPE-08 | Remain unresolved; season rules, feature boundaries, branding and content policy are not approved here. |
| SCOPE-09 | Must incorporate this selected audience/delivery row when assembling the full scope matrix. The full matrix remains open. |
| SHIP-01 | Finalise the toolchain and lifecycle responsibilities for the selected ZIP/launcher route. |
| SHIP-02/03/05/06/07/08/09/10 | Still require clean-machine installation, configuration, artifact, offline and update evidence. |
| SHIP-04 | Docker support condition is inactive for first release. Leave the task unfulfilled and explicitly inactive, not checked as implemented. |
| HOST-01 through HOST-04 | Hosted-service condition is inactive. These tasks are not release blockers for this local route and are not completed. |
| QA-07 and ACCESS tasks | Must verify the declared platform targets and accessible core journey. |
| SAVE tasks | Continue to own save correctness, recovery, chronology and migration. |
| SHIP-11/12 and SCOPE-08 | Public asset/branding decisions remain necessary where applicable; local execution does not settle them. |

## SCOPE-01 QA evidence at its completion point

The completion criterion is to record audience, OS/browser targets, installation method and offline expectations, including whether hosting requirements activate. It does not require a working installer or a freshly passing game test suite.

| Review check | Required evidence | Result |
|---|---|---|
| Audience | Identifies intended players, single local operator and nontechnical installation expectations | Pass: decision content reviewed |
| OS/browser combinations | Explicit Windows/architecture/browser matrix; target versus verified status distinguished | Pass: support targets and future version capture are explicit |
| Installation method | Versioned ZIP, bundled runtime/assets and local launcher responsibilities | Pass: player workflow and remaining packaging decisions are explicit |
| Offline expectations | First-run/core-play boundary, download exception and local service/key distinction | Pass: external-network independence is distinguished from the local service |
| Save ownership | Per-user local data outside replaceable application files | Pass: data target is specified without claiming migration has occurred |
| Scope consequences | Hosting/Docker conditions and unresolved neighbouring decisions are explicit | Pass: conditional work remains inactive; other decisions remain open |
| Documentation integrity | Checklist/README/memory agree; evidence links resolve; only SCOPE-01 is completed | Pass: content review and final structural checks |
| Change isolation | Six pre-existing gameplay/content modifications match their pre-task SHA-256 hashes | Pass: final before/after hash comparison |

QA method: lead-developer reread against SCOPE-01's exact acceptance criterion, targeted checks against existing frontend/backend/deployment configuration, automated document-link and checklist-ID checks, and a before/after file-hash comparison. This is task-level documentation QA by the implementing assistant, not an independent tester's playthrough.

No new gameplay or packaging tests are required to validate this documentation-only decision. Platform, offline-install and save promises remain acceptance targets with their own unchecked implementation/QA items.

References: [completion checklist](../product-completion-checklist.md), [existing narrative direction](2026-06-13-drop-llm-adopt-event-library.md), [README](../../README.md).
