# Performance Profile (Section 33)

## Test Scenario

- Runtime: local developer machine (Windows, Python 3.12 venv)
- Path: `POST /api/seasons/{id}/pacing/end-season`
- Input: newly created 14-houseguest season
- Measurement: wall-clock timing around API call

Observed run:

- Status: `200`
- Duration: `~6.61s`

This is comfortably under the Section 33 checkpoint target of 30 seconds for a fast-sim full season.

## Bottleneck Notes

Most repeated backend cost centers are DB lookups on:

- `events` by `(season_id, week_id)` and `(week_id, day_number)`
- `relationships` by `(season_id, houseguest_a_id)`
- `competitions` and `competition_entries` by `week_id` / `competition_id`
- `narrative_log` by `week_id`
- `alliances` and `alliance_members` by `season_id` / `alliance_id`

## Optimizations Applied

Added/expanded SQLite indexes in `backend/db/migrations.py`:

- `idx_houseguests_season_status`
- `idx_relationships_season_houseguest_a`
- `idx_events_week_day`
- `idx_competitions_week_type`
- `idx_competition_entries_competition_rank`
- `idx_votes_week_id`
- `idx_weeks_season_week_number`
- `idx_narrative_log_week_id`
- `idx_alliances_season_status`
- `idx_alliance_members_alliance_left_week`

These complement existing indexes and reduce read amplification during pacing and dashboard refresh flows.
