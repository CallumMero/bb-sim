# Current State

This file describes the present bb-sim baseline after the renovation pass.

## What Exists Now
- Python simulation engine with weighted/probability-driven outcomes
- SQLite persistence layer
- FastAPI backend plus WebSocket updates
- React/TypeScript frontend
- Season setup, dashboard, stats, legacy/history, and active-season resume flows
- Persistent universe systems already present in the codebase
- Backend tests, linting, typing, and frontend lint/build checks all passing in the verified local workflow

## What Is Intentionally Not Active
- LLM-driven narrative/runtime decisions
- Expanded twist configuration in the new season flow
- Several leaderboard metrics that are not yet tracked by stored data

## What This Means
bb-sim is already a working simulation project.

The current cleanup baseline is focused on:
- making the repo easier to trust
- making docs match reality
- making local setup reproducible
- avoiding new scope until the baseline is stable
