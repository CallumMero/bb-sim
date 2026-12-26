import type { Alliance } from "../../types/simulation";

interface AllianceCardProps {
  alliance: Alliance;
}

export function AllianceCard({ alliance }: AllianceCardProps) {
  const secrecyPercent = Math.max(0, Math.min(100, alliance.secrecy));
  // Backend alliance strength is centered around -100..100, so convert to a 0..100 meter.
  const strengthPercent = Math.max(0, Math.min(100, (alliance.strength + 100) / 2));
  const integrityPercent = Math.max(0, Math.min(100, alliance.integrity));
  const fractureRiskPercent = Math.max(0, Math.min(100, alliance.fracture_risk * 100));
  const riskLabel =
    fractureRiskPercent >= 67 ? "High Risk" : fractureRiskPercent >= 34 ? "Moderate Risk" : "Low Risk";
  const riskClass =
    fractureRiskPercent >= 67
      ? "chip-evicted"
      : fractureRiskPercent >= 34
        ? "chip-warn"
        : "chip-safe";

  const isActive = alliance.status === "active";
  // An ended alliance lists everyone who was ever in it, not just whoever left last.
  const listedMembers = (alliance.members ?? []).filter((member) => !isActive || member.left_week === null);

  return (
    <article className="rounded-xl border border-[var(--line)] bg-[rgba(35,42,56,0.65)] p-3">
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-sm font-semibold">{alliance.name}</h3>
        <span className={`chip ${alliance.status === "active" ? "chip-safe" : "chip-evicted"}`}>{alliance.status}</span>
      </div>
      <p className="panel-subtle">Formed Week {alliance.formation_week}</p>
      <p className="panel-subtle">
        {isActive ? "Members" : "Everyone in it"}: {listedMembers.map((member) => member.name ?? `HG ${member.houseguest_id}`).join(", ") || "None left"}
      </p>
      <div className="mt-2 flex items-center gap-2">
        <span className={`chip ${riskClass}`}>{riskLabel}</span>
        {alliance.last_fracture_outcome ? (
          <span className="chip chip-warn">Last: {alliance.last_fracture_outcome.replace("_", " ")}</span>
        ) : null}
      </div>
      <div className="mt-2 space-y-2">
        <div>
          <p className="text-xs text-[var(--text-muted)]">Strength</p>
          <div className="h-2 rounded-full bg-[var(--bg-soft)]">
            <div className="h-full rounded-full bg-[var(--accent-gold)]" style={{ width: `${strengthPercent}%` }} />
          </div>
        </div>
        <div>
          <p className="text-xs text-[var(--text-muted)]">Integrity</p>
          <div className="h-2 rounded-full bg-[var(--bg-soft)]">
            <div className="h-full rounded-full bg-[var(--accent-gold)]" style={{ width: `${integrityPercent}%` }} />
          </div>
        </div>
        <div>
          <p className="text-xs text-[var(--text-muted)]">Secrecy</p>
          <div className="h-2 rounded-full bg-[var(--bg-soft)]">
            <div className="h-full rounded-full bg-[var(--accent-cyan)]" style={{ width: `${secrecyPercent}%` }} />
          </div>
        </div>
        <div>
          <p className="text-xs text-[var(--text-muted)]">Fracture Risk</p>
          <div className="h-2 rounded-full bg-[var(--bg-soft)]">
            <div className="h-full rounded-full bg-[var(--accent-rose)]" style={{ width: `${fractureRiskPercent}%` }} />
          </div>
        </div>
      </div>
    </article>
  );
}
