# Decision: Drop LLM track, adopt rule-based event library as the narrative source

Date: 2026-06-13

## What changed

The LLM narrative track (Section 32) has been removed. The `openai>=1.0.0` dependency is
gone from `backend/requirements.txt`. The stub files in `backend/app/llm/` are empty and
nothing imports them. The roadmap and docs have been updated to reflect this.

## Why

The LLM track was never started. The three files were 0 bytes and the dependency was never
imported. The rule-based event engine (Sections 46-47) already delivers condition-triggered,
tiered, cooldown-aware narrative. It is a better fit for the project because it is
deterministic, fast, testable, and does not require an API key or incur runtime costs.
At scale, variety comes from widening the engine's situational vocabulary and the template
pool, not from an LLM.

## What this means

No LLM is required to run the simulation. The event template library is the only narrative
source. Narrative quality grows by expanding templates and the condition vocabulary.

## Optional future seam

If a future narrative provider is ever wanted, the clean plug-in point is the
`generate_event_narrative` and `generate_diary_confessional` functions in
`backend/app/engine/event_engine.py`. A caller can pass its own rendering logic without
touching the simulation engine. Nothing in the current architecture blocks this.
