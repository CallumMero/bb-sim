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
import { PacingButtons } from "./PacingButtons";

interface SimulationControlsProps {
  seasonId: number | null;
  currentPhase: string;
  currentDay: number;
}

export function SimulationControls({ seasonId, currentPhase, currentDay }: SimulationControlsProps) {
  const [skipCount, setSkipCount] = useState(2);
  const [requestInFlight, setRequestInFlight] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const loadSeason = useSeasonStore((state) => state.loadSeason);
  const autoAdvanceEnabled = useSimulationStore((state) => state.autoAdvanceEnabled);
  const autoAdvanceDelaySeconds = useSimulationStore((state) => state.autoAdvanceDelaySeconds);
  const wheelAnimationEnabled = useSimulationStore((state) => state.wheelAnimationEnabled);
  const running = useSimulationStore((state) => state.running);
  const setAutoAdvanceEnabled = useSimulationStore((state) => state.setAutoAdvanceEnabled);
  const setAutoAdvanceDelaySeconds = useSimulationStore((state) => state.setAutoAdvanceDelaySeconds);
  const setWheelAnimationEnabled = useSimulationStore((state) => state.setWheelAnimationEnabled);
  const setRunning = useSimulationStore((state) => state.setRunning);

  const parseBoundedInteger = (rawValue: string, min: number, max: number): number => {
    const parsed = Number(rawValue);
    if (!Number.isFinite(parsed)) {
      return min;
    }
    const normalized = Math.trunc(parsed);
    return Math.max(min, Math.min(max, normalized));
  };

  const runAction = useCallback(async (runner: () => Promise<unknown>): Promise<void> => {
    if (seasonId === null || requestInFlight || running) {
      return;
    }
    setRequestInFlight(true);
    setRunning(true);
    setActionError(null);
    try {
      await runner();
      await loadSeason(seasonId);
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Failed to apply simulation action.");
    } finally {
      setRunning(false);
      setRequestInFlight(false);
    }
  }, [loadSeason, requestInFlight, running, seasonId, setRunning]);

  useEffect(() => {
    if (!autoAdvanceEnabled || seasonId === null) {
      return;
    }
    const handle = window.setInterval(() => {
      void runAction(() => pacingNextEvent(seasonId));
    }, autoAdvanceDelaySeconds * 1000);
    return () => window.clearInterval(handle);
  }, [autoAdvanceDelaySeconds, autoAdvanceEnabled, runAction, seasonId]);

  return (
    <div className="space-y-3">
      <PacingButtons
        disabled={requestInFlight || seasonId === null || running}
        onNextEvent={() => {
          if (seasonId !== null) {
            void runAction(() => pacingNextEvent(seasonId));
          }
        }}
        onNextCompetition={() => {
          if (seasonId !== null) {
            void runAction(() => pacingNextCompetition(seasonId));
          }
        }}
        onNextCeremony={() => {
          if (seasonId !== null) {
            void runAction(() => pacingNextCeremony(seasonId));
          }
        }}
        onEndDay={() => {
          if (seasonId !== null) {
            void runAction(() => pacingEndDay(seasonId));
          }
        }}
        onEndWeek={() => {
          if (seasonId !== null) {
            void runAction(() => pacingEndWeek(seasonId));
          }
        }}
        onSkipWeeks={() => {
          if (seasonId !== null) {
            void runAction(() => pacingSkipWeeks(seasonId, skipCount));
          }
        }}
        onEndSeason={() => {
          if (seasonId !== null) {
            void runAction(() => pacingEndSeason(seasonId));
          }
        }}
      />

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <label className="flex items-center gap-2">
          Skip count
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
          Auto advance
          <input
            type="checkbox"
            checked={autoAdvanceEnabled}
            onChange={(event) => setAutoAdvanceEnabled(event.target.checked)}
          />
        </label>

        <label className="flex items-center gap-2">
          Delay (sec)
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

      <div className="grid gap-1 text-xs text-[var(--text-muted)] md:grid-cols-2">
        <p>Current phase: {currentPhase}</p>
        <p>Current day: {currentDay}</p>
      </div>
      {(requestInFlight || running) && <p className="panel-subtle">Applying simulation action...</p>}
      {actionError !== null && (
        <p className="rounded border border-[var(--accent-rose)] bg-[rgba(242,95,92,0.1)] px-2 py-1 text-xs text-[var(--accent-rose)]">
          {actionError}
        </p>
      )}
    </div>
  );
}
