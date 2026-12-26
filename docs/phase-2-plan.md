> Historical plan: retained for rationale and earlier implementation detail. For current status and release obligations, use [current state](current-state.md), [release scope](release-scope.md) and the [completion checklist](product-completion-checklist.md). Old checkmarks and counts are not current acceptance evidence.

# Phase 2 Plan: Widen the Engine's Vocabulary and Give the Big Moments a Voice

*Senior plan, grounded in the current code. Date: 2026-06-13. Parent plan: docs/senior-review-and-event-library-plan.md.*

## Why this phase exists

A season feels fresh only if the engine can tell different situations apart. Today the narrative layer sees roughly 18 signals, and four of the show's most dramatic event types (betrayals, alliance moves, twists, the finale) are either flattened into generic "social" text or not narrated at all. Phase 2 fixes both: it widens what the engine can notice, and it gives the dramatic moments their own narration. This is the work that turns "hundreds of paraphrases" into "hundreds of distinct moments," and it must come before bulk authoring.

## Goals

**Goal 1: Richer condition vocabulary.** Expose signals the engine already computes but does not pass to the narrative layer:

- `threat_level` (low / medium / high) for the key actor, from the existing per-houseguest threat-heat state.
- `season_phase` (premiere / early / mid / jury / late / finale) and `house_size`, derived from week number and active-houseguest count.
- Archetypes of the key actors (`winner_archetype`, `evicted_archetype`, `hoh_archetype`, nominee archetypes) from the houseguest lookup that is already passed in.
- Light nomination history: `is_repeat_nominee` and `times_nominated`, from a small read of prior events.
- Optional if cheap: `is_returning` / veteran status from the global roster. Deferred without penalty if it needs more than a trivial lookup.

Each new signal ships with: the value computed in the context builder, an entry in the per-category allowlist (so the Phase 1 guardrails accept it), and at least one seed template that uses it.

**Goal 2: Four new event categories.** Each gets its own folder under `data/events/`, a routing entry in `category_for_event`, a dedicated context builder, allowlists, and a seed set with mandatory fallback coverage.

- `betrayal` — uses betrayer/betrayed names, alliance context, and the `is_blindside` flag the sim already sets.
- `alliance` — formed / exposed / dissolved, with member names and alliance size.
- `twist` — keyed by twist type (battle-back, double eviction, hacker, Pandora's Box, secret power).
- `jury_finale` — winner, runner-up, jury vote split, and whether it was unanimous.

**Goal 3: Make the new moments appear.** Betrayal and twist events are created but not narrated; the finale is not narrated at all. Phase 2 wires narration for these so they surface in the recap feed.

**Goal 4: Keep the guarantees.** Narrative explains the math and never drives it (no new state-change wiring). Cooldowns, tags, and tiers apply to the new categories. Every new template passes the Phase 1 validation. Everything is tested and QA-verified.

## Out of scope (deferred on purpose)

Bulk authoring of the full hundreds (Phase 4). Authoring tooling such as the preview CLI and coverage report (Phase 3). Player-controlled houseguest (future). Phase 2 delivers capability plus a modest seed set per category, not the finished library.

## The plan, in two passes

**Pass A: the signal layer.** Add the Goal 1 signals to the shared and per-category context builders, extend the allowlists, and add seed templates in the existing categories that exercise each new signal. Tests prove the signals compute correctly and that a template gated on, say, `threat_level: high` only fires when it should. QA verifies before Pass B builds on it.

**Pass B: the new categories and narration wiring.** Add the four categories (routing, context builders, allowlists, seed `core.json` per category with fallback coverage), wire narration for betrayal/alliance/twist events and the finale, and test that each new category selects, renders with no leftover placeholders, and actually appears in a simulated season. QA verifies.

## Team and sequencing

Senior (me) owns the design contracts in this doc and integrates. A junior implements each pass to spec. The standing QA agent independently verifies each pass before the next begins. After Pass B passes QA, I commit and brief in plain English.

## Risks and how we handle them

- **Signals that need data the sim does not track yet.** Mitigation: every signal above maps to data that already exists. Anything that would need new tracking (veteran history) is marked optional and deferred rather than forced.
- **Finale narration is a new emission point, not just a new template.** Mitigation: treated as explicit Pass B work with its own test that a finished season produces a finale line.
- **New categories breaking the mandatory-fallback rule.** Mitigation: each new category folder ships with a fallback-tier template from day one; the Phase 1 validator enforces it.
- **Diff sprawl in event_engine.py.** Mitigation: two scoped passes with QA between, each a focused, reviewable change.

## Definition of done for Phase 2

The engine exposes the Goal 1 signals; the four new categories exist, validate, select, and render; betrayals, alliances, twists, and the finale are narrated in a simulated season with no leftover placeholders; all guardrails and tests are green; QA has signed off; the change is committed and you have a plain-English briefing.
