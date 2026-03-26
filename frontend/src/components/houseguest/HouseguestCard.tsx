import { AttributeBar } from "./AttributeBar";
import type { Houseguest } from "../../types/simulation";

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
          <p className="text-xs text-[var(--text-muted)]">{houseguest.archetype}</p>
        </div>
        <span className={statusClass(houseguest.status)}>{houseguest.status}</span>
      </div>
      <div className="space-y-2">
        {statEntries.map(([name, value]) => (
          <AttributeBar key={name} label={name} value={Number(value.effective_value)} />
        ))}
      </div>
    </button>
  );
}
