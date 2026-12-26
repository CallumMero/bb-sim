import { useMemo, useState } from "react";

import type { Houseguest, NarrativeEntry } from "../../types/simulation";
import { SpeechBubble } from "./SpeechBubble";

/** Stored lines read `Name (DR): "..."`; the bubble already shows the name. */
function spokenText(content: string): string {
  return /^.+? \(DR\): "([\s\S]*)"$/.exec(content)?.[1] ?? content;
}

interface DiaryRoomProps {
  entries: NarrativeEntry[];
  houseguests: Houseguest[];
}

export function DiaryRoom({ entries, houseguests }: DiaryRoomProps) {
  const [filterHouseguestId, setFilterHouseguestId] = useState<number | "all">("all");
  const houseguestById = useMemo(
    () =>
      Object.fromEntries(
        houseguests.map((houseguest) => [houseguest.id, houseguest.name]),
      ),
    [houseguests],
  );

  const filtered = useMemo(
    () =>
      entries.filter(
        (entry) =>
          entry.narrative_type === "confessional" &&
          (filterHouseguestId === "all" || entry.houseguest_id === filterHouseguestId),
      ),
    [entries, filterHouseguestId],
  );

  const orderedEntries = useMemo(
    () =>
      [...filtered].sort((left, right) => {
        const leftCreatedAt = Date.parse(left.created_at);
        const rightCreatedAt = Date.parse(right.created_at);
        if (Number.isFinite(leftCreatedAt) && Number.isFinite(rightCreatedAt) && leftCreatedAt !== rightCreatedAt) {
          return leftCreatedAt - rightCreatedAt;
        }
        return left.id - right.id;
      }),
    [filtered],
  );

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="diary-filter" className="text-sm text-[var(--text-muted)]">
          Filter by houseguest
        </label>
        <select
          id="diary-filter"
          className="rounded-md border border-[var(--line)] bg-[var(--bg-soft)] px-3 py-1 text-sm"
          value={filterHouseguestId}
          onChange={(event) => {
            const next = event.target.value === "all" ? "all" : Number(event.target.value);
            setFilterHouseguestId(next);
          }}
        >
          <option value="all">All</option>
          {houseguests.map((houseguest) => (
            <option key={houseguest.id} value={houseguest.id}>
              {houseguest.name}
            </option>
          ))}
        </select>
      </div>
      <div className="soft-scrollbar max-h-[560px] space-y-2 overflow-y-auto pr-1">
        {orderedEntries.length === 0 && (
          <p className="panel-subtle">No confessionals to show yet.</p>
        )}
        {orderedEntries.map((entry) => (
          <SpeechBubble
            key={entry.id}
            speaker={(entry.houseguest_id !== null ? houseguestById[entry.houseguest_id] : undefined) ?? "A houseguest"}
            text={spokenText(entry.content)}
          />
        ))}
      </div>
    </div>
  );
}
