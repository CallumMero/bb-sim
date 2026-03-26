import type { Alliance } from "../../types/simulation";

interface AllianceCardProps {
  alliance: Alliance;
}

export function AllianceCard({ alliance }: AllianceCardProps) {
  const secrecyPercent = Math.max(0, Math.min(100, alliance.secrecy));
  const strengthPercent = Math.max(0, Math.min(100, alliance.strength + 50));

  return (
    <article className="rounded-xl border border-[var(--line)] bg-[rgba(35,42,56,0.65)] p-3">
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-sm font-semibold">{alliance.name}</h3>
        <span className={`chip ${alliance.status === "active" ? "chip-safe" : "chip-evicted"}`}>{alliance.status}</span>
      </div>
      <p className="panel-subtle">Formed Week {alliance.formation_week}</p>
      <p className="panel-subtle">Members: {alliance.members?.length ?? 0}</p>
      <div className="mt-2 space-y-2">
        <div>
          <p className="text-xs text-[var(--text-muted)]">Strength</p>
          <div className="h-2 rounded-full bg-[var(--bg-soft)]">
            <div className="h-full rounded-full bg-[var(--accent-gold)]" style={{ width: `${strengthPercent}%` }} />
          </div>
        </div>
        <div>
          <p className="text-xs text-[var(--text-muted)]">Secrecy</p>
          <div className="h-2 rounded-full bg-[var(--bg-soft)]">
            <div className="h-full rounded-full bg-[var(--accent-cyan)]" style={{ width: `${secrecyPercent}%` }} />
          </div>
        </div>
      </div>
    </article>
  );
}
