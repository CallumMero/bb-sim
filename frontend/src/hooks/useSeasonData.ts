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
        if (message.type === "week_complete" || message.type === "season_complete") {
          void loadSeason(seasonId);
        }
        setCurrentPhase(message.type.replaceAll("_", " "));
      },
      () => setCurrentPhase("connected"),
      () => setCurrentPhase("disconnected"),
    );
    return () => {
      seasonWebSocketClient.disconnect();
    };
  }, [applyWebSocketMessage, enqueueEvent, loadSeason, seasonId, setCurrentDay, setCurrentPhase]);
}
