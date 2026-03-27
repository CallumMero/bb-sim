import { useEffect } from "react";

import { seasonWebSocketClient } from "../services/websocket";
import { useSeasonStore } from "../stores/seasonStore";
import { useSimulationStore } from "../stores/simulationStore";

export function useSeasonData(seasonId: number | null): void {
  const loadSeason = useSeasonStore((state) => state.loadSeason);
  const applyWebSocketMessage = useSeasonStore((state) => state.applyWebSocketMessage);
  const enqueueEvent = useSimulationStore((state) => state.enqueueEvent);
  const setCurrentPhase = useSimulationStore((state) => state.setCurrentPhase);
  const setCurrentDay = useSimulationStore((state) => state.setCurrentDay);
  const setRunning = useSimulationStore((state) => state.setRunning);

  useEffect(() => {
    if (seasonId === null) {
      return;
    }
    void loadSeason(seasonId);
    seasonWebSocketClient.connect(
      seasonId,
      (message) => {
        enqueueEvent(message);
        applyWebSocketMessage(message);
        if (typeof message.data.day_number === "number") {
          setCurrentDay(Number(message.data.day_number));
        }
        if (message.type === "simulation_started") {
          setRunning(true);
        }
        if (message.type === "week_complete" || message.type === "season_complete") {
          setRunning(false);
          void loadSeason(seasonId);
        }
        if (message.type === "season_rewound") {
          setRunning(false);
          void loadSeason(seasonId);
        }
        setCurrentPhase(message.type.replaceAll("_", " "));
      },
      () => setCurrentPhase("connected"),
      () => {
        setRunning(false);
        setCurrentPhase("disconnected");
      },
    );
    return () => {
      seasonWebSocketClient.disconnect();
      setRunning(false);
    };
  }, [applyWebSocketMessage, enqueueEvent, loadSeason, seasonId, setCurrentDay, setCurrentPhase, setRunning]);
}
