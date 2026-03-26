import { useMemo, useState } from "react";

import type { Houseguest, NarrativeEntry } from "../../types/simulation";
import { SpeechBubble } from "./SpeechBubble";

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

  const filtered = useMemo(() => {
    if (filterHouseguestId === "all") {
      return entries;
    }
    return entries.filter((entry) => entry.houseguest_id === filterHouseguestId);
  }, [entries, filterHouseguestId]);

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
        {filtered.map((entry) => (
          <SpeechBubble
            key={entry.id}
            speaker={entry.houseguest_id !== null ? houseguestById[entry.houseguest_id] ?? `HG ${entry.houseguest_id}` : "Narrator"}
            text={entry.content}
            tag={entry.narrative_type}
          />
        ))}
      </div>
    </div>
  );
}
