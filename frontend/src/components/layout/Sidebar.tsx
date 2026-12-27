import type { DashboardPanel } from "../../types/simulation";

interface SidebarProps {
  activePanel: DashboardPanel;
  onChangePanel: (panel: DashboardPanel) => void;
  showProducerPanel: boolean;
}

const PANELS: Array<{ id: DashboardPanel; label: string }> = [
  { id: "house", label: "House Overview" },
  { id: "competition", label: "Competition Center" },
  { id: "timeline", label: "Weekly Timeline" },
  { id: "votes", label: "Voting History" },
  { id: "diary", label: "Diary Room" },
  { id: "alliances", label: "Alliance Tracker" },
  { id: "stats", label: "Season Stats" },
  { id: "web", label: "Relationship Web" },
  { id: "producer", label: "Producer Panel" },
];

export function Sidebar({ activePanel, onChangePanel, showProducerPanel }: SidebarProps) {
  return (
    <aside className="card-shell h-full min-h-[420px] w-full p-3 lg:w-60">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-[0.12em] text-[var(--text-muted)]">Panels</h2>
      <nav className="flex flex-col gap-2">
        {PANELS.filter((panel) => showProducerPanel || panel.id !== "producer").map((panel) => {
          const active = activePanel === panel.id;
          return (
            <button
              key={panel.id}
              type="button"
              className={`rounded-lg px-3 py-2 text-left text-sm transition ${
                active
                  ? "border border-[var(--accent-gold)] bg-[rgba(243,181,67,0.1)] text-[var(--accent-gold)]"
                  : "border border-transparent text-[var(--text-muted)] hover:border-[var(--line)] hover:text-[var(--text-main)]"
              }`}
              onClick={() => onChangePanel(panel.id)}
            >
              {panel.label}
            </button>
          );
        })}
      </nav>
    </aside>
  );
}
