import type { Alliance } from "../../types/simulation";
import { AllianceCard } from "./AllianceCard";

interface AllianceTrackerProps {
  alliances: Alliance[];
}

export function AllianceTracker({ alliances }: AllianceTrackerProps) {
  const active = alliances.filter((alliance) => alliance.status === "active");
  const dissolved = alliances.filter((alliance) => alliance.status === "dissolved");
  return (
    <div className="space-y-4">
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
