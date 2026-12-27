import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { AllianceTracker } from "../components/alliance/AllianceTracker";
import { CompetitionResults } from "../components/competition/CompetitionResults";
import { SpinningWheel, type WheelEntry } from "../components/competition/SpinningWheel";
import { SimulationControls } from "../components/controls/SimulationControls";
import { HouseguestCard } from "../components/houseguest/HouseguestCard";
import { ProfileModal } from "../components/houseguest/ProfileModal";
import { AppShell } from "../components/layout/AppShell";
import { DiaryRoom } from "../components/narrative/DiaryRoom";
import { ProducerPanel } from "../components/producer/ProducerPanel";
import { LoadingState } from "../components/system/LoadingState";
import { VotingHistoryGrid } from "../components/voting/VotingHistoryGrid";
import { WeeklyTimeline } from "../components/timeline/WeeklyTimeline";
import { useSeasonData } from "../hooks/useSeasonData";
import { rewindSeason } from "../services/api";
import { useProducerStore } from "../stores/producerStore";
import { useSeasonStore } from "../stores/seasonStore";
import { useSimulationStore } from "../stores/simulationStore";
import type { DashboardPanel, Houseguest } from "../types/simulation";

const WHEEL_COLORS = ["#f3b543", "#2ec4b6", "#4f7cac", "#f25f5c", "#6dd3ce", "#f7a278", "#9e7bb5", "#7be495"];
const PANEL_LOADING_LABELS: Record<DashboardPanel, string> = {
  house: "Loading house overview...",
  competition: "Loading competition center...",
  timeline: "Loading weekly timeline...",
  votes: "Loading voting history...",
  diary: "Loading diary room...",
  alliances: "Loading alliance tracker...",
  stats: "Loading season stats...",
  web: "Loading relationship web...",
  producer: "Loading producer panel...",
};

const CompWinsMiniChart = lazy(() =>
  import("../components/stats/CompWinsMiniChart").then((module) => ({ default: module.CompWinsMiniChart })),
);
const RelationshipSnapshotChart = lazy(() =>
  import("../components/stats/RelationshipSnapshotChart").then((module) => ({
    default: module.RelationshipSnapshotChart,
  })),
);
const RelationshipWeb = lazy(() =>
  import("../components/relationship/RelationshipWeb").then((module) => ({ default: module.RelationshipWeb })),
);

export function DashboardPage() {
  const params = useParams();
  const seasonId = Number(params.seasonId ?? 0);
  const season = useSeasonStore((state) => state.season);
  const viewing = useSeasonStore((state) => state.viewing);
  const beats = useSeasonStore((state) => state.beats);
  const votingHistory = useSeasonStore((state) => state.votingHistory);
  const houseguests = useSeasonStore((state) => state.houseguests);
  const relationships = useSeasonStore((state) => state.relationships);
  const alliances = useSeasonStore((state) => state.alliances);
  const weeks = useSeasonStore((state) => state.weeks);
  const competitions = useSeasonStore((state) => state.competitions);
  const events = useSeasonStore((state) => state.events);
  const narrative = useSeasonStore((state) => state.narrative);
  const selectedWeek = useSeasonStore((state) => state.selectedWeek);
  const setSelectedWeek = useSeasonStore((state) => state.setSelectedWeek);
  const loadSeason = useSeasonStore((state) => state.loadSeason);
  const loading = useSeasonStore((state) => state.loading);
  const error = useSeasonStore((state) => state.error);
  const wheelAnimationEnabled = useSimulationStore((state) => state.wheelAnimationEnabled);
  const producerModeEnabled = useProducerStore((state) => state.producerModeEnabled);
  const setProducerModeEnabled = useProducerStore((state) => state.setProducerModeEnabled);
  const [activePanel, setActivePanel] = useState<DashboardPanel>("house");
  const [profileTarget, setProfileTarget] = useState<Houseguest | null>(null);
  const [rewindBusy, setRewindBusy] = useState(false);
  const [rewindError, setRewindError] = useState<string | null>(null);
  const handleWheelSpinComplete = useCallback((): void => {
    // Reserved for future UI hooks (e.g. celebratory animation chaining).
  }, []);

  useEffect(() => {
    if (!producerModeEnabled && activePanel === "producer") {
      setActivePanel("house");
    }
  }, [activePanel, producerModeEnabled]);

  useSeasonData(Number.isFinite(seasonId) && seasonId > 0 ? seasonId : null);

  const houseguestNameById = useMemo(
    () => Object.fromEntries(houseguests.map((houseguest) => [houseguest.id, houseguest.name])),
    [houseguests],
  );

  const remainingCount = useMemo(
    () => houseguests.filter((houseguest) => houseguest.status === "active").length,
    [houseguests],
  );

  // Only weeks watched to the end can be rewound to, and a finished season cannot be.
  const rewindableWeek = viewing === null || viewing.season_revealed
    ? 0
    : viewing.week_number - (viewing.week_complete ? 0 : 1);

  const latestCompetition = useMemo(
    () =>
      [...competitions]
        .sort((left, right) => {
          const weekDelta = (left.week_number ?? 0) - (right.week_number ?? 0);
          if (weekDelta !== 0) {
            return weekDelta;
          }
          return left.id - right.id;
        })
        .at(-1) ?? null,
    [competitions],
  );

  const wheelEntries = useMemo((): WheelEntry[] => {
    if (latestCompetition === null) {
      return [];
    }
    return (latestCompetition.entries ?? []).map((entry, index) => ({
      id: entry.houseguest_id,
      name: houseguestNameById[entry.houseguest_id] ?? `HG ${entry.houseguest_id}`,
      probability: entry.probability,
      color: WHEEL_COLORS[index % WHEEL_COLORS.length],
    }));
  }, [houseguestNameById, latestCompetition]);

  const compWinData = useMemo(() => {
    const tally = new Map<number, number>();
    for (const competition of competitions) {
      if (competition.winner_id !== null) {
        tally.set(competition.winner_id, (tally.get(competition.winner_id) ?? 0) + 1);
      }
    }
    return houseguests.map((houseguest) => ({
      name: houseguest.name,
      wins: tally.get(houseguest.id) ?? 0,
    }));
  }, [competitions, houseguests]);

  const relationshipAverageData = useMemo(() => {
    if (relationships.length === 0) {
      return [];
    }
    const average = (key: "personal_affinity" | "strategic_assessment" | "trust"): number =>
      relationships.reduce((total, relationship) => total + relationship[key], 0) / relationships.length;
    return [
      { label: "Personal", value: average("personal_affinity") },
      { label: "Strategic", value: average("strategic_assessment") },
      { label: "Trust", value: average("trust") },
    ];
  }, [relationships]);

  const handleRewindWeek = useCallback(
    async (weekNumber: number): Promise<void> => {
      if (seasonId <= 0 || rewindBusy) {
        return;
      }
      if (!window.confirm(`Rewind Season ${seasonId} to week ${weekNumber}? Future weeks will be deleted.`)) {
        return;
      }
      setRewindBusy(true);
      setRewindError(null);
      try {
        await rewindSeason(seasonId, weekNumber);
        await loadSeason(seasonId);
        setSelectedWeek(weekNumber);
      } catch (error) {
        setRewindError(error instanceof Error ? error.message : "Failed to rewind season.");
      } finally {
        setRewindBusy(false);
      }
    },
    [loadSeason, rewindBusy, seasonId, setSelectedWeek],
  );

  const renderPanel = () => {
    if (error !== null) {
      return <p className="text-sm text-[var(--accent-rose)]">{error}</p>;
    }
    if (loading) {
      return <LoadingState label={PANEL_LOADING_LABELS[activePanel]} />;
    }

    switch (activePanel) {
      case "house":
        return (
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {houseguests.map((houseguest) => (
              <HouseguestCard key={houseguest.id} houseguest={houseguest} onClick={setProfileTarget} />
            ))}
          </div>
        );
      case "competition":
        return (
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
            <div className="space-y-3">
              {latestCompetition !== null ? (
                <SpinningWheel
                  key={`${latestCompetition.id}-${wheelAnimationEnabled ? "anim" : "skip"}`}
                  entries={wheelEntries}
                  winnerId={latestCompetition.winner_id}
                  skipEnabled={wheelAnimationEnabled}
                  onSpinComplete={handleWheelSpinComplete}
                />
              ) : (
                <p className="panel-subtle">No competition results yet.</p>
              )}
              <div className="card-shell h-[220px] p-3">
                <h3 className="panel-title mb-2">Comp Wins</h3>
                <Suspense fallback={<LoadingState label="Loading competition chart..." />}>
                  <CompWinsMiniChart data={compWinData} />
                </Suspense>
              </div>
            </div>
            <CompetitionResults competitions={competitions} />
          </div>
        );
      case "timeline":
        return (
          <WeeklyTimeline
            weeks={weeks}
            currentWeek={rewindableWeek}
            selectedWeek={selectedWeek}
            events={events}
            beats={beats}
            onSelectWeek={setSelectedWeek}
            onRewindWeek={handleRewindWeek}
            rewindBusy={rewindBusy}
          />
        );
      case "votes":
        return <VotingHistoryGrid history={votingHistory} houseguests={houseguests} />;
      case "diary":
        return <DiaryRoom entries={narrative} houseguests={houseguests} />;
      case "alliances":
        return <AllianceTracker alliances={alliances} />;
      case "stats":
        return (
          <div className="grid gap-3 xl:grid-cols-2">
            <section className="card-shell p-3">
              <h3 className="panel-title mb-2">Comp Wins Over Time</h3>
              <div className="h-[250px]">
                <Suspense fallback={<LoadingState label="Loading competition chart..." />}>
                  <CompWinsMiniChart data={compWinData} barColor="#f3b543" />
                </Suspense>
              </div>
            </section>
            <section className="card-shell p-3">
              <h3 className="panel-title mb-2">Relationship Evolution Snapshot</h3>
              <div className="h-[250px]">
                <Suspense fallback={<LoadingState label="Loading relationship chart..." />}>
                  <RelationshipSnapshotChart data={relationshipAverageData} />
                </Suspense>
              </div>
              <Link
                to={`/stats/${seasonId}`}
                className="mt-2 inline-flex rounded border border-[var(--accent-gold)] px-3 py-1 text-sm text-[var(--accent-gold)]"
              >
                Open Full Stats
              </Link>
            </section>
          </div>
        );
      case "web":
        return (
          <Suspense fallback={<LoadingState label="Loading relationship web..." />}>
            <RelationshipWeb houseguests={houseguests} relationships={relationships} />
          </Suspense>
        );
      case "producer":
        return seasonId > 0 ? (
          <ProducerPanel seasonId={seasonId} houseguests={houseguests} />
        ) : (
          <p className="panel-subtle">No active season selected.</p>
        );
      default:
        return <p className="panel-subtle">Panel not implemented.</p>;
    }
  };

  return (
    <>
      <AppShell
        activePanel={activePanel}
        onChangePanel={setActivePanel}
        showProducerPanel={producerModeEnabled}
        seasonName={season?.name ?? "Season"}
        currentWeek={season?.current_week ?? 0}
        remainingCount={remainingCount}
        simulationStatus={season?.status ?? "setup"}
        controls={
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="panel-title">Simulation Controls</h2>
              <label className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                Producer Mode
                <input
                  type="checkbox"
                  checked={producerModeEnabled}
                  onChange={(event) => setProducerModeEnabled(event.target.checked)}
                />
              </label>
            </div>
            <SimulationControls seasonId={seasonId > 0 ? seasonId : null} />
            {rewindBusy && <p className="panel-subtle">Rewinding season...</p>}
            {rewindError !== null && (
              <p className="rounded border border-[var(--accent-rose)] bg-[rgba(242,95,92,0.1)] px-2 py-1 text-xs text-[var(--accent-rose)]">
                {rewindError}
              </p>
            )}
            <p className="panel-subtle">Seed: {String((season?.config?.seed ?? season?.config?.rng_seed ?? "n/a"))}</p>
          </div>
        }
      >
        {renderPanel()}
      </AppShell>

      <ProfileModal
        open={profileTarget !== null}
        houseguest={profileTarget}
        relationships={relationships}
        houseguestNameById={houseguestNameById}
        onClose={() => setProfileTarget(null)}
      />
    </>
  );
}
