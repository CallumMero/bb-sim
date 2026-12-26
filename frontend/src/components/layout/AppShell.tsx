import { type ReactNode } from "react";

import { Header } from "./Header";
import { Sidebar } from "./Sidebar";
import type { DashboardPanel } from "../../types/simulation";

interface AppShellProps {
  activePanel: DashboardPanel;
  onChangePanel: (panel: DashboardPanel) => void;
  showProducerPanel: boolean;
  seasonName: string;
  currentWeek: number;
  remainingCount: number;
  simulationStatus: string;
  controls: ReactNode;
  children: ReactNode;
}

export function AppShell({
  activePanel,
  onChangePanel,
  showProducerPanel,
  seasonName,
  currentWeek,
  remainingCount,
  simulationStatus,
  controls,
  children,
}: AppShellProps) {
  return (
    <div className="mx-auto flex min-h-screen max-w-[1500px] flex-col px-3 pb-4 pt-3 md:px-5">
      <div className="card-shell overflow-hidden">
        <Header
          seasonName={seasonName}
          currentWeek={currentWeek}
          remainingCount={remainingCount}
          simulationStatus={simulationStatus}
        />
        <main className="grid gap-4 p-4 lg:grid-cols-[240px_minmax(0,1fr)]">
          <Sidebar activePanel={activePanel} onChangePanel={onChangePanel} showProducerPanel={showProducerPanel} />
          <div className="min-w-0 space-y-4">
            <section className="card-shell p-3">{controls}</section>
            <section className="card-shell min-h-[600px] p-4">{children}</section>
          </div>
        </main>
      </div>
    </div>
  );
}
