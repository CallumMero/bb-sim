-- 014 give older alliance/betrayal events the week they happened in.
-- They were stored without a week. Event ids are chronological and every week
-- opens with a week-owned event, so the nearest earlier owned event has the week.
UPDATE events
SET week_id = (
    SELECT earlier.week_id
    FROM events earlier
    WHERE earlier.season_id = events.season_id
      AND earlier.id < events.id
      AND earlier.week_id IS NOT NULL
    ORDER BY earlier.id DESC
    LIMIT 1
)
WHERE week_id IS NULL
  AND event_type IN ('alliance_formed', 'alliance_dissolved', 'alliance_exposed', 'betrayal');
