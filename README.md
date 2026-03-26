# Big Brother Simulation (bb-sim)

A full-stack Big Brother season simulator with a probability-driven Python engine, SQLite persistence, FastAPI + WebSocket backend, and a React dashboard for live observation and producer controls.

## What This Project Does

- Simulates complete Big Brother seasons from cast generation through finale.
- Resolves outcomes using weighted probability math instead of hard scripts.
- Tracks social dynamics with **3 relationship scales**:
  - Personal Affinity
  - Strategic Assessment
  - Trust
- Supports alliances, modifiers, nominations, veto, voting, jury, and narrative logs.
- Streams live simulation events (including pre-result probability distributions) over WebSockets.
- Includes producer tools to inject twists, edit attributes, force nominations, and trigger events.

## Current Milestone Status

Implemented and validated through **Section 33** of the implementation gameplan:

- Core simulation engine (Sections 0-20)
- FastAPI + REST + WebSocket backend (Sections 21-23)
- React dashboard + wheel + relationship web + producer + pacing controls (Sections 24-29)
- Modular twist system (Section 30)
- End-to-end full-stack validation pass (Section 31)
- Production polish foundations: structured logging, error boundaries, reconnect/loading UX, deployment scaffolding (Section 33)

Still upcoming: persistent-universe phases and reliability hardening (Sections 34+), plus deferred AI narrative integration (Section 32).

## Architecture

The codebase follows the roadmap's layered architecture:

- `backend/app/models/` -> canonical domain models and enums
- `backend/app/engine/` -> simulation logic (probability, weekly loop, twists, etc.)
- `backend/db/` -> schema + migrations + query helpers
- `backend/app/api/` -> FastAPI routes and WebSocket stream
- `frontend/` -> React + TypeScript observer/producer dashboard
- `data/` -> names, hometowns, occupations, template narrative content

## Quick Start

## 1) Prerequisites

- Python 3.11+
- Node.js 18+
- npm

## 2) Clone and Enter Project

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

Create/update `.env` in project root (you can start from `.env.example`):

```env
DATABASE_PATH=data/bb_sim.db
OPENAI_API_KEY=your-key-here
LOG_LEVEL=INFO
# Optional:
# CORS_ORIGINS=http://localhost:3000,http://localhost:5173,https://bb-sim.example.com
# ANTHROPIC_API_KEY=your-key-here
```

## 5) Run Backend API

```powershell
venv\Scripts\python -m uvicorn backend.app.main:app --reload --port 8000
```

Docs:

- Swagger UI: `http://localhost:8000/docs`
- WebSocket: `ws://localhost:8000/ws/seasons/{season_id}`

## 6) Run Frontend

```powershell
cd frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:3000`.

## CLI Runner (Backend)

You can drive seasons from terminal via `backend/run.py`.

Examples:

```powershell
venv\Scripts\python backend/run.py new-season --count 14 --name "Season 1"
venv\Scripts\python backend/run.py run-week --season-id 1
venv\Scripts\python backend/run.py run-season --season-id 1
venv\Scripts\python backend/run.py status --season-id 1
venv\Scripts\python backend/run.py show-houseguests --season-id 1 --mode production
venv\Scripts\python backend/run.py show-relationships --season-id 1 --houseguest-id 3
venv\Scripts\python backend/run.py show-week --season-id 1 --week 2
```

## API Overview

Primary route groups:

- `/api/seasons/*` -> season lifecycle + pacing
- `/api/seasons/{id}/houseguests/*` -> roster and profile views
- `/api/seasons/{id}/competitions/*` -> comp history + distributions
- `/api/seasons/{id}/relationships/*` -> relationship graph data
- `/api/seasons/{id}/producer/*` -> producer mutation controls
- `/ws/seasons/{season_id}` -> live simulation stream

## Testing and Quality

## Backend tests

```powershell
venv\Scripts\python -m pytest backend/tests -q
```

## Frontend lint/build

```powershell
cd frontend
npm run lint
npm run build
```

Or run the helper script from repo root:

```powershell
.\scripts\build_frontend.ps1
```

```bash
./scripts/build_frontend.sh
```

## Docker Compose

One-command startup (backend + frontend):

```powershell
docker compose up --build
```

Services:

- Backend: `http://localhost:8000`
- Frontend: `http://localhost:3000`

## Project Docs

- Roadmap (architecture + product direction): [bb_simulation_roadmap_v2_FINAL.md](./bb_simulation_roadmap_v2_FINAL.md)
- Implementation checklist (section-by-section execution): [bb_sim_implementation_gameplan_FINAL.md](./bb_sim_implementation_gameplan_FINAL.md)
- API endpoint reference: [docs/api_reference.md](./docs/api_reference.md)
- Section 33 profiling notes: [docs/performance_profile.md](./docs/performance_profile.md)

## Notes

- The simulation is intentionally probabilistic; outcomes differ run-to-run unless deterministic seeding is introduced in later hardening sections.
- Narrative is currently template-driven with optional OpenAI hooks prepared for later Phase 6 integration.
- Backend logs are emitted as structured JSON to make debugging and deployment log ingestion easier.
