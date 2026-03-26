import { useState } from "react";

import type { EventLog } from "../../types/simulation";
import { parseEventData, shortStatus } from "../../utils/format";

interface EventCardProps {
  event: EventLog;
}

export function EventCard({ event }: EventCardProps) {
  const [open, setOpen] = useState(false);
  const data = parseEventData(event.data_json);

  return (
    <article className="rounded-lg border border-[var(--line)] bg-[rgba(24,29,41,0.6)]">
      <button
        type="button"
        onClick={() => setOpen((current) => !current)}
        className="flex w-full items-center justify-between px-3 py-2 text-left"
      >
        <div>
          <p className="text-sm font-semibold">{shortStatus(event.event_type)}</p>
          <p className="panel-subtle">Day {event.day_number}</p>
        </div>
        <span className="panel-subtle">{open ? "Collapse" : "Expand"}</span>
      </button>
      {open && (
        <div className="space-y-2 border-t border-[var(--line)] px-3 py-2">
          <p className="text-sm">{event.description}</p>
          {Object.keys(data).length > 0 && (
            <pre className="overflow-x-auto rounded bg-[rgba(0,0,0,0.2)] p-2 text-xs text-[var(--text-muted)]">
              {JSON.stringify(data, null, 2)}
            </pre>
          )}
        </div>
      )}
    </article>
  );
}
