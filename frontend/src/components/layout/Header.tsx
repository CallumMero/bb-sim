import { Link } from "react-router-dom";

import { shortStatus } from "../../utils/format";

interface HeaderProps {
  seasonName: string;
  currentWeek: number;
  remainingCount: number;
  simulationStatus: string;
}

function statusChipClass(simulationStatus: string): string {
  const normalized = simulationStatus.trim().toLowerCase();
  if (normalized === "active") {
    return "chip-safe";
  }
  if (normalized === "setup") {
    return "chip-hoh";
  }
  if (normalized === "complete") {
    return "chip-evicted";
  }
  return "chip-safe";
}

export function Header({ seasonName, currentWeek, remainingCount, simulationStatus }: HeaderProps) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--line)] px-5 py-4">
      <div>
        <h1 className="brand-heading text-3xl text-[var(--text-main)]">{seasonName}</h1>
        <p className="panel-subtle">Week {currentWeek} | {remainingCount} remaining</p>
      </div>
      <div className="flex items-center gap-3">
        <span className={`chip ${statusChipClass(simulationStatus)}`}>{shortStatus(simulationStatus)}</span>
        <Link
          to="/history"
          className="rounded-md border border-[var(--line)] px-3 py-1 text-sm text-[var(--text-muted)] transition hover:text-[var(--text-main)]"
        >
          Legacy
        </Link>
        <Link
          to="/new-season"
          className="rounded-md border border-[var(--line)] px-3 py-1 text-sm text-[var(--text-muted)] transition hover:text-[var(--text-main)]"
        >
          New Season
        </Link>
      </div>
    </header>
  );
}
