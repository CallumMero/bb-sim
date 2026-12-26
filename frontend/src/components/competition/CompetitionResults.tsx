import { useMemo, useState } from "react";

import type { Competition } from "../../types/simulation";
import { asPercent, competitionLabel } from "../../utils/format";

interface CompetitionResultsProps {
  competitions: Competition[];
}

export function CompetitionResults({ competitions }: CompetitionResultsProps) {
  const [expandedIds, setExpandedIds] = useState<Set<number>>(new Set());
  const sorted = useMemo(
    () =>
      [...competitions].sort((left, right) => {
        const weekDelta = (left.week_number ?? 0) - (right.week_number ?? 0);
        if (weekDelta !== 0) {
          return weekDelta;
        }
        return left.id - right.id;
      }),
    [competitions],
  );

  const toggleExpanded = (competitionId: number): void => {
    setExpandedIds((current) => {
      const next = new Set(current);
      if (next.has(competitionId)) {
        next.delete(competitionId);
      } else {
        next.add(competitionId);
      }
      return next;
    });
  };

  return (
    <div className="soft-scrollbar max-h-[340px] space-y-2 overflow-y-auto pr-1">
      {sorted.length === 0 && <p className="panel-subtle">No competitions have been played yet.</p>}
      {sorted.map((competition) => {
        const open = expandedIds.has(competition.id);
        const orderedEntries = [...(competition.entries ?? [])].sort((left, right) => {
          const leftProbability = Number.isFinite(left.probability) ? left.probability : 0;
          const rightProbability = Number.isFinite(right.probability) ? right.probability : 0;
          const probabilityDelta = rightProbability - leftProbability;
          if (probabilityDelta !== 0) {
            return probabilityDelta;
          }
          return left.final_rank - right.final_rank;
        });
        return (
          <div key={competition.id} className="rounded-lg border border-[var(--line)] bg-[rgba(24,29,41,0.6)]">
            <button
              type="button"
              className="flex w-full items-center justify-between px-3 py-2 text-left text-sm"
              onClick={() => toggleExpanded(competition.id)}
            >
              <span className="font-semibold">
                Week {competition.week_number ?? "?"} | {competition.comp_type === "hoh" ? "HoH" : "Veto"}: {competitionLabel(competition.category)}
              </span>
              <span className="panel-subtle">{open ? "Hide" : "Show"} odds</span>
            </button>
            {open && (
              <div className="space-y-1 border-t border-[var(--line)] px-3 py-2">
                {orderedEntries.map((entry) => (
                  <div key={`${competition.id}-${entry.houseguest_id}`} className="flex justify-between text-xs">
                    <span>{entry.name ?? `HG ${entry.houseguest_id}`}</span>
                    <span>{asPercent(entry.probability)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
