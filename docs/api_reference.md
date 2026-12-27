# API Reference

All endpoints are served by the FastAPI backend.

- Base URL (local): `http://localhost:8000`
- Interactive docs: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## System

- `GET /health` -> health check

## Seasons

- `GET /api/seasons` -> list seasons
- `POST /api/seasons` -> create season
- `GET /api/seasons/{season_id}` -> full season state
- `GET /api/seasons/{season_id}/weeks` -> week list
- `GET /api/seasons/{season_id}/voting-history` -> revealed eviction and jury ballots by week
- `GET /api/seasons/{season_id}/weeks/{week_num}` -> week detail
- `POST /api/seasons/{season_id}/advance` -> advance one full week
- `POST /api/seasons/{season_id}/run-full` -> run remaining season
- `GET /api/seasons/{season_id}/narrative` -> season narrative feed

State-mutating season endpoints require header:

- `X-Producer-Key: <PRODUCER_API_KEY>`

## Pacing Controls

- `POST /api/seasons/{season_id}/pacing/next-event`
- `POST /api/seasons/{season_id}/pacing/next-competition`
- `POST /api/seasons/{season_id}/pacing/next-ceremony`
- `POST /api/seasons/{season_id}/pacing/end-day`
- `POST /api/seasons/{season_id}/pacing/end-week`
- `POST /api/seasons/{season_id}/pacing/skip-weeks` body: `{ "count": number }`
- `POST /api/seasons/{season_id}/pacing/end-season`

## Houseguests

- `GET /api/seasons/{season_id}/houseguests?mode=tv_viewer|feedster|production`
- `GET /api/seasons/{season_id}/houseguests/{houseguest_id}`
- `GET /api/seasons/{season_id}/houseguests/{houseguest_id}/attributes?mode=tv_viewer|feedster|production`

## Competitions

- `GET /api/seasons/{season_id}/competitions`
- `GET /api/seasons/{season_id}/competitions/{competition_id}`

## Relationships and Alliances

- `GET /api/seasons/{season_id}/relationships`
- `GET /api/seasons/{season_id}/relationships/{houseguest_id}`
- `GET /api/seasons/{season_id}/alliances`

## Producer Controls

- `POST /api/seasons/{season_id}/producer/inject-twist`
- `POST /api/seasons/{season_id}/producer/modify-attribute`
- `POST /api/seasons/{season_id}/producer/force-nomination`
- `POST /api/seasons/{season_id}/producer/trigger-event`
- `POST /api/seasons/{season_id}/producer/adjust-probability`

All producer-control endpoints require:

- `X-Producer-Key: <PRODUCER_API_KEY>`

## WebSocket

- `GET ws://localhost:8000/ws/seasons/{season_id}`

Client-originated messages are not rebroadcast to all viewers.
The server only accepts lightweight keepalive-style client messages and may return `client_ack` or `client_error`.

Event envelope:

```json
{
  "type": "event_name",
  "data": {},
  "timestamp": "2026-03-26T00:00:00+00:00"
}
```

Primary event types:

- `simulation_started`
- `week_started`
- `probability_distribution`
- `competition_result`
- `nomination`
- `veto_ceremony`
- `vote_cast`
- `eviction`
- `social_event`
- `confessional`
- `alliance_event`
- `modifier_applied`
- `twist_activated`
- `week_complete`
- `season_complete`

## Error Response Shape

The backend normalizes errors into:

```json
{
  "detail": "Error message or validation details",
  "error_type": "http_error | validation_error | internal_error"
}
```
