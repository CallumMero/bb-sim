import { useEffect } from "react";

import { seasonWebSocketClient } from "../services/websocket";
import { useSeasonStore } from "../stores/seasonStore";
import { useSimulationStore } from "../stores/simulationStore";

function extractDayNumber(data: unknown): number | null {
  if (data === null || typeof data !== "object") {
    return null;
  }
  const record = data as Record<string, unknown>;
  const direct = record.day_number;
  if (typeof direct === "number" && Number.isFinite(direct) && direct > 0) {
    return direct;
  }
  if (typeof direct === "string") {
    const parsed = Number(direct);
    if (Number.isFinite(parsed) && parsed > 0) {
      return parsed;
    }
  }
  const nestedEvent = record.event;
  if (nestedEvent !== null && typeof nestedEvent === "object") {
    const nestedDay = (nestedEvent as Record<string, unknown>).day_number;
    if (typeof nestedDay === "number" && Number.isFinite(nestedDay) && nestedDay > 0) {
      return nestedDay;
    }
    if (typeof nestedDay === "string") {
      const parsed = Number(nestedDay);
      if (Number.isFinite(parsed) && parsed > 0) {
        return parsed;
      }
    }
  }
  return null;
}

function isSimulationRunStartPayload(data: unknown): boolean {
  if (data === null || typeof data !== "object") {
    return false;
  }
  const mode = (data as Record<string, unknown>).mode;
  return typeof mode === "string" && mode.trim().length > 0;
}

export function useSeasonData(seasonId: number | null): void {
  const loadSeason = useSeasonStore((state) => state.loadSeason);
  const applyWebSocketMessage = useSeasonStore((state) => state.applyWebSocketMessage);
  const enqueueEvent = useSimulationStore((state) => state.enqueueEvent);
  const clearEventQueue = useSimulationStore((state) => state.clearEventQueue);
  const setCurrentPhase = useSimulationStore((state) => state.setCurrentPhase);
  const setCurrentDay = useSimulationStore((state) => state.setCurrentDay);
  const setRunning = useSimulationStore((state) => state.setRunning);

  useEffect(() => {
    if (seasonId === null) {
      clearEventQueue();
      setCurrentDay(0);
      setCurrentPhase("Idle");
      setRunning(false);
      return;
    }
    clearEventQueue();
    setCurrentDay(0);
    void loadSeason(seasonId);
    seasonWebSocketClient.connect(
      seasonId,
      (message) => {
        enqueueEvent(message);
        applyWebSocketMessage(message);
        const dayNumber = extractDayNumber(message.data);
        if (dayNumber !== null) {
          setCurrentDay(dayNumber);
        }
        const isRunStart = message.type === "simulation_started" && isSimulationRunStartPayload(message.data);
        if (isRunStart) {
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
        if (message.type === "simulation_started" && !isRunStart) {
          // Connection heartbeat should not lock UI controls as "running".
          setCurrentPhase("Connected");
          return;
        }
        setCurrentPhase(message.type.replaceAll("_", " "));
      },
      () => setCurrentPhase("Connected"),
      () => {
        setRunning(false);
        setCurrentPhase("Disconnected");
      },
    );
    return () => {
      seasonWebSocketClient.disconnect();
      setRunning(false);
      setCurrentDay(0);
      setCurrentPhase("Idle");
    };
  }, [
    applyWebSocketMessage,
    clearEventQueue,
    enqueueEvent,
    loadSeason,
    seasonId,
    setCurrentDay,
    setCurrentPhase,
    setRunning,
  ]);
}
