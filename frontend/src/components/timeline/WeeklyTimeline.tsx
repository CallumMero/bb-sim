import { useMemo } from "react";

import type { EventLog, StoryBeat, WeekSummary } from "../../types/simulation";
import { shortStatus } from "../../utils/format";
import { EventCard } from "./EventCard";

/** Bookkeeping events that are not something a viewer watches happen. */
const HIDDEN_EVENT_TYPES = new Set(["relationship_change", "alliance_exposed", "diary_room"]);

interface WeeklyTimelineProps {
  weeks: WeekSummary[];
  currentWeek: number;
  selectedWeek: number | null;
  events: EventLog[];
  /** Story beats for the season. When given, they replace the raw event list. */
  beats?: StoryBeat[];
  onSelectWeek: (weekNumber: number) => void;
  onRewindWeek: (weekNumber: number) => Promise<void>;
  rewindBusy?: boolean;
}

export function WeeklyTimeline({
  weeks,
  currentWeek,
  selectedWeek,
  events,
  beats,
  onSelectWeek,
  onRewindWeek,
  rewindBusy = false,
}: WeeklyTimelineProps) {
  const orderedWeeks = useMemo(
    () => [...weeks].sort((left, right) => left.week_number - right.week_number),
    [weeks],
  );
  const selectedWeekId = useMemo(
    () => (selectedWeek === null ? null : (orderedWeeks.find((week) => week.week_number === selectedWeek)?.id ?? null)),
    [orderedWeeks, selectedWeek],
  );
  const weekEvents = useMemo(
    () =>
      beats !== undefined || selectedWeekId === null
        ? []
        : events
            .filter((event) => event.week_id === selectedWeekId && !HIDDEN_EVENT_TYPES.has(event.event_type))
            .sort((left, right) => left.id - right.id),
    [beats, events, selectedWeekId],
  );
  const weekBeats = useMemo(
    () => (beats ?? []).filter((beat) => beat.week_number === selectedWeek),
    [beats, selectedWeek],
  );

  return (
    <div className="grid gap-3 lg:grid-cols-[220px_minmax(0,1fr)]">
      <aside className="card-shell soft-scrollbar max-h-[560px] space-y-1 overflow-y-auto p-2">
        {orderedWeeks.map((week) => (
          <div
            key={week.id}
            className={`rounded border px-2 py-2 text-sm ${
              selectedWeek === week.week_number
                ? "border-[var(--accent-gold)] bg-[rgba(243,181,67,0.1)] text-[var(--accent-gold)]"
                : "border-transparent text-[var(--text-muted)] hover:border-[var(--line)] hover:text-[var(--text-main)]"
            }`}
          >
            <button type="button" className="w-full text-left" onClick={() => onSelectWeek(week.week_number)}>
              Week {week.week_number}
            </button>
            {week.week_number <= currentWeek && (
              <button
                type="button"
                disabled={rewindBusy}
                className="mt-1 text-xs text-[var(--accent-cyan)] hover:underline disabled:cursor-not-allowed disabled:opacity-60"
                onClick={() => void onRewindWeek(week.week_number)}
              >
                {rewindBusy ? "Rewinding..." : "Rewind to this week"}
              </button>
            )}
          </div>
        ))}
      </aside>
      <section className="soft-scrollbar max-h-[560px] space-y-2 overflow-y-auto pr-1">
        {weekBeats.map((beat) => (
          <EventCard key={beat.event_id} beat={beat} />
        ))}
        {weekEvents.map((event) => (
          <article key={event.id} className="card-shell px-3 py-2">
            <p className="text-sm font-semibold">{shortStatus(event.event_type)}</p>
            <p className="panel-subtle">Day {event.day_number}</p>
            <p className="text-sm">{event.description}</p>
          </article>
        ))}
        {weekBeats.length === 0 && weekEvents.length === 0 && (
          <p className="panel-subtle">{selectedWeek === null ? "Choose a week." : "Nothing to show for this week yet."}</p>
        )}
      </section>
    </div>
  );
}
