import { useEffect } from "react";

import { seasonWebSocketClient } from "../services/websocket";
import { useSeasonStore } from "../stores/seasonStore";
import { useSimulationStore } from "../stores/simulationStore";
import type { ViewingState } from "../types/simulation";

/**
 * Loads a season and keeps it current.
 *
 * Socket messages only say that something moved. Everything shown is fetched
 * from the API, which limits it to what has been revealed.
 */
export function useSeasonData(seasonId: number | null): void {
  const loadSeason = useSeasonStore((state) => state.loadSeason);
  const setRunning = useSimulationStore((state) => state.setRunning);
  const setConnected = useSimulationStore((state) => state.setConnected);
  const setAutoAdvanceEnabled = useSimulationStore((state) => state.setAutoAdvanceEnabled);

  useEffect(() => {
    if (seasonId === null) {
      return;
    }
    let openedBefore = false;
    void loadSeason(seasonId);
    seasonWebSocketClient.connect(
      seasonId,
      (message) => {
        if (message.type === "simulation_started" && typeof message.data.mode === "string") {
          setRunning(true);
        } else if (message.type === "simulation_finished") {
          setRunning(false);
        } else if (message.type === "cursor_changed" || message.type === "season_rewound") {
          const viewing = message.data.viewing as ViewingState | undefined;
          const known = useSeasonStore.getState().viewing?.revision;
          // A press made here reloads by itself once it has been answered.
          if (!useSimulationStore.getState().pressing && viewing?.revision !== known) {
            void loadSeason(seasonId);
          }
        }
      },
      () => {
        setConnected(true);
        if (openedBefore) {
          // Whatever happened while disconnected was missed.
          void loadSeason(seasonId);
        }
        openedBefore = true;
      },
      () => {
        setRunning(false);
        setConnected(false);
      },
    );
    return () => {
      seasonWebSocketClient.disconnect();
      setRunning(false);
      setConnected(false);
      setAutoAdvanceEnabled(false);
    };
  }, [loadSeason, seasonId, setAutoAdvanceEnabled, setConnected, setRunning]);
}
