import { AttributeBar } from "./AttributeBar";
import type { Houseguest } from "../../types/simulation";
import { archetypeLabel } from "../../utils/format";

interface HouseguestCardProps {
  houseguest: Houseguest;
  onClick: (houseguest: Houseguest) => void;
}

function statusClass(status: Houseguest["status"]): string {
  if (status === "active") {
    return "chip chip-safe";
  }
  if (status === "jury") {
    return "chip chip-nominated";
  }
  return "chip chip-evicted";
}

/** The two finalists stay "active" in the data, so name how they finished once that is known. */
function statusLabel(houseguest: Houseguest): string {
  if (houseguest.finish_position === 1) {
    return "winner";
  }
  if (houseguest.finish_position === 2) {
    return "runner up";
  }
  return houseguest.status;
}

export function HouseguestCard({ houseguest, onClick }: HouseguestCardProps) {
  const visible = houseguest.attributes;
  const statEntries = Object.entries(visible).slice(0, 3);
  return (
    <button
      type="button"
      onClick={() => onClick(houseguest)}
      className="card-shell flex h-full flex-col gap-3 p-3 text-left transition hover:-translate-y-0.5"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[var(--text-main)]">{houseguest.name}</h3>
          <p className="text-xs text-[var(--text-muted)]">{archetypeLabel(houseguest.archetype)}</p>
        </div>
        <span className={statusClass(houseguest.status)}>{statusLabel(houseguest)}</span>
      </div>
      <div className="space-y-2">
        {statEntries.map(([name, value]) => (
          <AttributeBar key={name} label={name} value={Number(value.effective_value)} />
        ))}
      </div>
    </button>
  );
}
