import { create } from "zustand";

import type { WebSocketEnvelope } from "../types/simulation";

const EVENT_QUEUE_LIMIT = 500;

interface SimulationStoreState {
  running: boolean;
  currentPhase: string;
  currentDay: number;
  autoAdvanceEnabled: boolean;
  autoAdvanceDelaySeconds: number;
  wheelAnimationEnabled: boolean;
  eventQueue: WebSocketEnvelope[];
  setRunning: (running: boolean) => void;
  setCurrentPhase: (phase: string) => void;
  setCurrentDay: (day: number) => void;
  setAutoAdvanceEnabled: (enabled: boolean) => void;
  setAutoAdvanceDelaySeconds: (seconds: number) => void;
  setWheelAnimationEnabled: (enabled: boolean) => void;
  enqueueEvent: (event: WebSocketEnvelope) => void;
  clearEventQueue: () => void;
}

export const useSimulationStore = create<SimulationStoreState>((set) => ({
  running: false,
  currentPhase: "Idle",
  currentDay: 0,
  autoAdvanceEnabled: false,
  autoAdvanceDelaySeconds: 2,
  wheelAnimationEnabled: true,
  eventQueue: [],

  setRunning: (running) => set({ running }),
  setCurrentPhase: (currentPhase) => set({ currentPhase }),
  setCurrentDay: (currentDay) => set({ currentDay }),
  setAutoAdvanceEnabled: (autoAdvanceEnabled) => set({ autoAdvanceEnabled }),
  setAutoAdvanceDelaySeconds: (autoAdvanceDelaySeconds) => set({ autoAdvanceDelaySeconds }),
  setWheelAnimationEnabled: (wheelAnimationEnabled) => set({ wheelAnimationEnabled }),
  enqueueEvent: (event) =>
    set((state) => ({
      eventQueue: [...state.eventQueue, event].slice(-EVENT_QUEUE_LIMIT),
    })),
  clearEventQueue: () => set({ eventQueue: [] }),
}));
