# Current State

This file describes the present bb-sim baseline. Last updated: 2026-06-13.

## What Exists Now
- Python simulation engine with weighted/probability-driven outcomes
- SQLite persistence layer
- FastAPI backend plus WebSocket updates
- React/TypeScript frontend
- Season setup, dashboard, stats, legacy/history, and active-season resume flows
- Persistent universe systems (aging, mortality, reputation, cross-season history)
- Rule-based event engine with condition-triggered template selection (Sections 46-47)
- 35 shipped event templates across six categories (competition, nomination, veto_ceremony, eviction, social, diary_room)
- Backend tests, ruff, mypy, and frontend lint/typecheck/build all passing

## Verified Baseline (2026-06-11 review pass)
- Full backend suite green after a code review pass that fixed:
  - a floating-point edge in `apply_floor` that could put floored participants
    marginally below the guaranteed minimum probability
  - a load-before-lock race in `advance-week`/`run-full` that could re-simulate
    a week under concurrent requests
- CI lint/type commands aligned with the local `pyproject.toml` configuration
- `docker-compose.yml` now passes `PRODUCER_API_KEY` through to the backend
- Planning docs (roadmap v3, gameplan v2) moved into `docs/`

## What Is Intentionally Not Active
- LLM-driven narrative: the LLM track is dropped and not required to run. The stubs
  in `backend/app/llm/` are empty and nothing imports them. See
  docs/decisions/2026-06-13-drop-llm-adopt-event-library.md for the decision record.
- Expanded twist configuration in the new season flow
- Several leaderboard metrics not yet tracked by stored data (see
  `docs/playthrough_notes_round1.md` follow-ups)

## Near-Term Direction
1. Leaderboard metric tracking (HoH/PoV/days survived) -- unblocks the
   Leaderboards page placeholders
2. Rich roster profile cards in Leaderboards
3. Cinematic room backgrounds (blocked on asset delivery)
4. Narrative comes from the rule-based event template library, not LLM. The next
   narrative work is expanding and hardening that library. See
   docs/senior-review-and-event-library-plan.md for the full plan.
