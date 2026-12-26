import { useCallback, useEffect, useState } from "react";

import {
  pacingEndDay,
  pacingEndSeason,
  pacingEndWeek,
  pacingNextCeremony,
  pacingNextCompetition,
  pacingNextEvent,
  pacingSkipWeeks,
} from "../../services/api";
import { useSeasonStore } from "../../stores/seasonStore";
import { useSimulationStore } from "../../stores/simulationStore";
import type { PacingResponse, ViewingState } from "../../types/simulation";
import { PacingButtons } from "./PacingButtons";

interface SimulationControlsProps {
  seasonId: number | null;
}

type PacingAction = (seasonId: number, expectedRevision?: number) => Promise<PacingResponse>;

function parseBoundedInteger(rawValue: string, min: number, max: number): number {
  const parsed = Number(rawValue);
  return Number.isFinite(parsed) ? Math.max(min, Math.min(max, Math.trunc(parsed))) : min;
}

function describePosition(viewing: ViewingState): string {
  if (viewing.season_revealed || viewing.week_number === 0) {
    return viewing.phase_label;
  }
  return `Week ${viewing.week_number} | Day ${viewing.day_number} | ${viewing.phase_label}`;
}

function describeNextStep(viewing: ViewingState): string | null {
  switch (viewing.next_step) {
    case "simulate_week":
      return viewing.week_number === 0
        ? "The house is ready. Start week 1 with any button."
        : `Week ${viewing.week_number} is over. Any button starts week ${viewing.week_number + 1}.`;
    case "finale":
      return "The final two are set. Any button starts the finale.";
    default:
      return null;
  }
}

export function SimulationControls({ seasonId }: SimulationControlsProps) {
  const [skipCount, setSkipCount] = useState(2);
  const [actionError, setActionError] = useState<string | null>(null);
  const loadSeason = useSeasonStore((state) => state.loadSeason);
  const viewing = useSeasonStore((state) => state.viewing);
  const autoAdvanceEnabled = useSimulationStore((state) => state.autoAdvanceEnabled);
  const autoAdvanceDelaySeconds = useSimulationStore((state) => state.autoAdvanceDelaySeconds);
  const wheelAnimationEnabled = useSimulationStore((state) => state.wheelAnimationEnabled);
  const running = useSimulationStore((state) => state.running);
  const pressing = useSimulationStore((state) => state.pressing);
  const connected = useSimulationStore((state) => state.connected);
  const setPressing = useSimulationStore((state) => state.setPressing);
  const setAutoAdvanceEnabled = useSimulationStore((state) => state.setAutoAdvanceEnabled);
  const setAutoAdvanceDelaySeconds = useSimulationStore((state) => state.setAutoAdvanceDelaySeconds);
  const setWheelAnimationEnabled = useSimulationStore((state) => state.setWheelAnimationEnabled);

  const busy = pressing || running;
  const seasonOver = viewing?.season_revealed ?? false;
  const revision = viewing?.revision;

  const runAction = useCallback(async (action: PacingAction): Promise<void> => {
    // Read the store directly: a second click can arrive before React re-renders.
    if (seasonId === null || useSimulationStore.getState().pressing) {
      return;
    }
    setPressing(true);
    setActionError(null);
    try {
      await action(seasonId, useSeasonStore.getState().viewing?.revision);
    } catch (error) {
      setAutoAdvanceEnabled(false);
      setActionError(error instanceof Error ? error.message : "Failed to move the season on.");
    }
    // Also after a failure: the usual cause is that the season moved in another tab.
    await loadSeason(seasonId);
    setPressing(false);
  }, [loadSeason, seasonId, setAutoAdvanceEnabled, setPressing]);

  useEffect(() => {
    if (!autoAdvanceEnabled || seasonId === null || busy || revision === undefined) {
      return;
    }
    if (seasonOver) {
      setAutoAdvanceEnabled(false);
      return;
    }
    // One press per revision: the next timer starts only when this one has been answered.
    const handle = window.setTimeout(() => void runAction(pacingNextEvent), autoAdvanceDelaySeconds * 1000);
    return () => window.clearTimeout(handle);
  }, [autoAdvanceDelaySeconds, autoAdvanceEnabled, busy, revision, runAction, seasonId, seasonOver, setAutoAdvanceEnabled]);

  const nextStep = viewing === null ? null : describeNextStep(viewing);

  return (
    <div className="space-y-3">
      {viewing !== null && (
        <div>
          <p className="text-sm font-semibold">{describePosition(viewing)}</p>
          {nextStep !== null && <p className="panel-subtle">{nextStep}</p>}
        </div>
      )}
      <PacingButtons
        disabled={seasonId === null || busy || seasonOver}
        skipCount={skipCount}
        onNextEvent={() => void runAction(pacingNextEvent)}
        onNextCompetition={() => void runAction(pacingNextCompetition)}
        onNextCeremony={() => void runAction(pacingNextCeremony)}
        onEndDay={() => void runAction(pacingEndDay)}
        onEndWeek={() => void runAction(pacingEndWeek)}
        onSkipWeeks={() => void runAction((id, expected) => pacingSkipWeeks(id, skipCount, expected))}
        onEndSeason={() => void runAction(pacingEndSeason)}
      />

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <label className="flex items-center gap-2">
          Auto advance
          <input
            type="checkbox"
            checked={autoAdvanceEnabled}
            disabled={seasonOver}
            onChange={(event) => setAutoAdvanceEnabled(event.target.checked)}
          />
        </label>
        <details>
          <summary className="cursor-pointer text-[var(--text-muted)]">Playback options</summary>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2">
              Weeks to skip
              <input
                type="number"
                min={1}
                max={12}
                value={skipCount}
                onChange={(event) => setSkipCount(parseBoundedInteger(event.target.value, 1, 12))}
                className="w-16 rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1"
              />
            </label>
            <label className="flex items-center gap-2">
              Auto advance delay (sec)
              <input
                type="number"
                min={1}
                max={5}
                value={autoAdvanceDelaySeconds}
                onChange={(event) => setAutoAdvanceDelaySeconds(parseBoundedInteger(event.target.value, 1, 5))}
                className="w-16 rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1"
              />
            </label>
            <label className="flex items-center gap-2">
              Wheel animation
              <input
                type="checkbox"
                checked={wheelAnimationEnabled}
                onChange={(event) => setWheelAnimationEnabled(event.target.checked)}
              />
            </label>
          </div>
        </details>
      </div>

      {busy && <p className="panel-subtle">Working on it...</p>}
      {viewing !== null && !connected && (
        <p className="panel-subtle">Live updates are reconnecting. The buttons still work.</p>
      )}
      {actionError !== null && (
        <p className="rounded border border-[var(--accent-rose)] bg-[rgba(242,95,92,0.1)] px-2 py-1 text-xs text-[var(--accent-rose)]">
          {actionError}
        </p>
      )}
    </div>
  );
}
