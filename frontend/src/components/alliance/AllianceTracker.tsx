import type { Alliance } from "../../types/simulation";
import { AllianceCard } from "./AllianceCard";

interface AllianceTrackerProps {
  alliances: Alliance[];
}

export function AllianceTracker({ alliances }: AllianceTrackerProps) {
  const active = alliances.filter((alliance) => alliance.status === "active");
  const dissolved = alliances.filter((alliance) => alliance.status === "dissolved");
  const averageIntegrityRaw =
    active.length === 0 ? 0 : active.reduce((sum, alliance) => sum + alliance.integrity, 0) / active.length;
  const averageIntegrity = Number.isFinite(averageIntegrityRaw) ? averageIntegrityRaw : 0;
  const highRiskCount = active.filter((alliance) => alliance.fracture_risk >= 0.67).length;
  return (
    <div className="space-y-4">
      <section className="rounded-xl border border-[var(--line)] bg-[rgba(35,42,56,0.45)] p-3">
        <h3 className="panel-title mb-2">Alliance Stability Snapshot</h3>
        <div className="grid gap-2 text-sm md:grid-cols-3">
          <p className="panel-subtle">Active Alliances: {active.length}</p>
          <p className="panel-subtle">Avg Integrity: {averageIntegrity.toFixed(1)}</p>
          <p className="panel-subtle">High Risk Alliances: {highRiskCount}</p>
        </div>
      </section>
      <section>
        <h3 className="panel-title mb-2">Active Alliances</h3>
        <div className="grid gap-3 md:grid-cols-2">
          {active.length === 0 ? <p className="panel-subtle">No active alliances yet.</p> : active.map((alliance) => <AllianceCard key={alliance.id} alliance={alliance} />)}
        </div>
      </section>
      <section>
        <h3 className="panel-title mb-2">Alliance History</h3>
        <div className="grid gap-3 md:grid-cols-2">
          {dissolved.length === 0 ? <p className="panel-subtle">No dissolved alliances yet.</p> : dissolved.map((alliance) => <AllianceCard key={alliance.id} alliance={alliance} />)}
        </div>
      </section>
    </div>
  );
}
