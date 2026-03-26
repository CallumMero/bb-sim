import type { EventLog, WeekSummary } from "../../types/simulation";
import { EventCard } from "./EventCard";

interface WeeklyTimelineProps {
  weeks: WeekSummary[];
  selectedWeek: number | null;
  events: EventLog[];
  onSelectWeek: (weekNumber: number) => void;
}

export function WeeklyTimeline({ weeks, selectedWeek, events, onSelectWeek }: WeeklyTimelineProps) {
  const weekEvents = selectedWeek === null ? [] : events.filter((event) => event.week_id === weeks.find((week) => week.week_number === selectedWeek)?.id);
  return (
    <div className="grid gap-3 lg:grid-cols-[220px_minmax(0,1fr)]">
      <aside className="card-shell soft-scrollbar max-h-[560px] space-y-1 overflow-y-auto p-2">
        {weeks.map((week) => (
          <button
            key={week.id}
            type="button"
            className={`w-full rounded px-2 py-2 text-left text-sm ${
              selectedWeek === week.week_number
                ? "border border-[var(--accent-gold)] bg-[rgba(243,181,67,0.1)] text-[var(--accent-gold)]"
                : "border border-transparent text-[var(--text-muted)] hover:border-[var(--line)] hover:text-[var(--text-main)]"
            }`}
            onClick={() => onSelectWeek(week.week_number)}
          >
            Week {week.week_number}
          </button>
        ))}
      </aside>
      <section className="soft-scrollbar max-h-[560px] space-y-2 overflow-y-auto pr-1">
        {weekEvents.length === 0 ? (
          <p className="panel-subtle">No events for this week yet.</p>
        ) : (
          weekEvents.map((event) => <EventCard key={event.id} event={event} />)
        )}
      </section>
    </div>
  );
}
