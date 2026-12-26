> Historical plan: retained for rationale and earlier implementation detail. For current status and release obligations, use [current state](current-state.md), [release scope](release-scope.md) and the [completion checklist](product-completion-checklist.md). Old checkmarks and counts are not current acceptance evidence.

# Phase 3 Plan: The Event Authoring Toolkit

*Senior plan. Date: 2026-06-13. Parent: docs/senior-review-and-event-library-plan.md.*

## End goal

A small command-line toolkit so that anyone (me, a junior, or Cal) can add event templates by the hundred and immediately know if a template is broken, redundant, unreachable, or leaves a gap, without running the whole game. It turns authoring from "write JSON and hope" into "write JSON, run one command, get told exactly what is wrong and what is missing." This is the safety net that must exist before Phase 4 mass authoring, so that scaling the library does not scale the bugs.

## Why now

The Phase 1 guardrails already reject the worst mistakes at load time (unknown condition keys, unknown text variables). The toolkit makes those guarantees usable during authoring rather than only at startup, and adds the things a guardrail cannot: telling an author which situations have too few lines, which templates can never fire, and what a template will actually read like in play.

## The toolkit (one CLI: `scripts/eventkit.py`)

1. **`validate`** — Full library check in one command: structural schema (wire the existing `data/events/_schema.json` via the `jsonschema` library), plus the Phase 1 allowlist checks (unknown condition keys, unknown text variables, duplicate ids across all files, missing fallback coverage). Output names the category, template id, and offending key for every problem. Exit non-zero on any error so it can gate commits/CI.

2. **`preview`** — Given a category and a scenario (a context supplied inline or from a named preset like "competition: huge upset, high-threat winner, jury phase"), show which template wins selection and the fully rendered text. This is the single most effective way to catch unreachable conditions and bad variables before they ship, and to feel the tone of a new template.

3. **`coverage`** — For each category and each meaningful condition value, report how many templates can fire across the three tiers, and flag "black holes": situations served only by the generic fallback. This tells authors exactly where the library is thin and where to write next.

4. **`lint`** — Catch the quieter problems: duplicate ids, templates whose conditions can never match (contradictory or impossible values), near-duplicate text (so we do not ship three lines that read the same), and tags or continuity refs that are declared but never used.

5. **`stats`** — Counts per category, tier, and tag, plus total library size, so we can track progress toward the Phase 4 target (~350 templates).

## Deliverables

The `scripts/eventkit.py` CLI with the five subcommands, a short `docs/eventkit-usage.md`, and tests in `backend/tests/` that exercise each subcommand against the real library and against crafted bad input.

## Constraints

The toolkit only reads the engine; it does not change game logic. It reuses the engine's existing load, validation, selection, and render functions so it can never disagree with what the game actually does. Narrative still explains the math; the toolkit just makes authoring that narrative safe and fast.

## Definition of done

All five subcommands work against the live library; `validate` passes clean on the current library and fails loudly on injected bad templates; `coverage` flags at least the known-thin categories; the usage doc exists; tests are green; QA has signed off.
