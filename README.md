# Big Brother Simulation (`bb-sim`)

A full-stack Big Brother season simulator with:

- A probability-driven Python engine
- SQLite persistence
- FastAPI + WebSocket backend
- React + TypeScript frontend for live observer and producer controls

## Project Status

Core roadmap and implementation are complete through **Sections 0-39** of the gameplan, including the Persistent Universe and hardening tracks.

- Completed: Sections 0-39
- Deferred: Section 32 (LLM narrative integration), by design

See:
- [bb_simulation_roadmap_v2_FINAL.md](./bb_simulation_roadmap_v2_FINAL.md)
- [bb_sim_implementation_gameplan_FINAL.md](./bb_sim_implementation_gameplan_FINAL.md)

## What It Can Do

- Simulate full seasons from cast creation to finale
- Resolve outcomes with weighted probabilities (not scripted winners)
- Track social dynamics across 3 scales:
  - `personal_affinity`
  - `strategic_assessment`
  - `trust`
- Run competitions, nominations, veto, voting, alliances, twists, and narrative logs
- Stream live updates over WebSocket to the dashboard
- Support producer interventions (twists, attribute edits, forced nominations, event triggers, hidden probability adjustments)

### Persistent Universe Features

- Global houseguest pool across seasons
- Veteran drafting + rookie generation in one season setup flow
- Cross-season history and archive browsing
- Aging + age-based attribute decline
- Mortality system with memorial handling
- Reputation and veteran threat modifiers
- Between-season relationship decay and showmance resolution

### Reliability and Reproducibility Features

- Per-season concurrency locks (`409` conflict on double-advance)
- Weekly snapshots + rewind endpoint and UI workflow
- Persisted `rng_seed` for deterministic replay
- Producer API key guard for all state-mutating season controls
- Forward-only numbered SQL migration system
- CI checks for backend + frontend

## Architecture

- `backend/app/models/` - canonical domain models and enums
- `backend/app/engine/` - simulation logic
- `backend/db/` - schema, migrations, and SQL helpers
- `backend/app/api/` - FastAPI routes + WebSocket handling
- `frontend/` - React UI (dashboard, setup, archive/roster views)
- `data/` - generated data, templates, and SQLite DB file
- `docs/` - reference docs and implementation notes

## Quick Start (Local)

## 1) Prerequisites

- Python 3.11+
- Node.js 18+
- npm

## 2) Clone

```powershell
git clone https://github.com/CallumMero/bb-sim.git
cd bb-sim
```

## 3) Backend Setup

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r backend/requirements.txt
venv\Scripts\python backend/run.py init-db
```

## 4) Environment Variables

Copy `.env.example` to `.env` and set values as needed.

Required and commonly used:

```env
DATABASE_PATH=data/bb_sim.db
LOG_LEVEL=INFO

# Producer guard key (backend)
PRODUCER_API_KEY=replace-with-a-strong-secret

# Same key used by frontend producer/rewind calls
VITE_PRODUCER_API_KEY=replace-with-a-strong-secret

# Optional CORS override
# CORS_ORIGINS=http://localhost:3000,http://localhost:5173,https://bb-sim.example.com

# Deferred AI track (Section 32)
# OPENAI_API_KEY=
# ANTHROPIC_API_KEY=
```

## 5) Run Backend

```powershell
venv\Scripts\python -m uvicorn backend.app.main:app --reload --port 8000
```

- Swagger: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health`

## 6) Run Frontend

```powershell
cd frontend
npm install
npm run dev
```

Vite dev default is typically `http://localhost:5173`.

## CLI Runner

You can also control seasons from terminal using `backend/run.py`.

```powershell
venv\Scripts\python backend/run.py new-season --count 14 --name "Season 1"
venv\Scripts\python backend/run.py run-week --season-id 1
venv\Scripts\python backend/run.py run-season --season-id 1
venv\Scripts\python backend/run.py status --season-id 1
```

## API Surface (High-Level)

- `/api/seasons/*` - season lifecycle, pacing, rewind
- `/api/seasons/{id}/houseguests/*` - cast and profile views
- `/api/seasons/{id}/competitions/*` - competition history + probabilities
- `/api/seasons/{id}/relationships/*` - social graph data
- `/api/seasons/{id}/producer/*` - producer controls (requires `X-Producer-Key`)
- `/api/roster*` - global roster and cross-season profiles
- `/api/archive*` - completed season archive
- `/ws/seasons/{season_id}` - real-time simulation event stream

See [docs/api_reference.md](./docs/api_reference.md) for endpoint details.

## Frontend Views

- `/` - season setup (veteran draft + rookie generation + optional seed)
- `/dashboard/:seasonId` - live season dashboard and controls
- `/stats/:seasonId` - season stats
- `/universe` - archive + global roster + memorial filtering

## Testing and Quality

## Backend tests

```powershell
venv\Scripts\python -m pytest backend/tests -q
```

## Backend lint/type checks

```powershell
venv\Scripts\python -m ruff check backend/
venv\Scripts\python -m mypy backend/app/ --ignore-missing-imports
```

## Frontend checks

```powershell
cd frontend
npm run lint
npm run build
```

## Optional pre-commit

```powershell
venv\Scripts\python -m pip install pre-commit
venv\Scripts\pre-commit install
```

## Docker Compose

```powershell
docker compose up --build
```

Services:

- Backend: `http://localhost:8000`
- Frontend: `http://localhost:3000`

## Notes

- The simulation is probabilistic by default, but now supports deterministic replay through season seed persistence.
- LLM integration is intentionally deferred to Section 32; template narrative is active and stable now.
