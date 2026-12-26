import { create } from "zustand";

interface SimulationStoreState {
  /** Another view of this season is moving it right now. */
  running: boolean;
  /** This view is waiting for its own control press. */
  pressing: boolean;
  connected: boolean;
  autoAdvanceEnabled: boolean;
  autoAdvanceDelaySeconds: number;
  wheelAnimationEnabled: boolean;
  setRunning: (running: boolean) => void;
  setPressing: (pressing: boolean) => void;
  setConnected: (connected: boolean) => void;
  setAutoAdvanceEnabled: (enabled: boolean) => void;
  setAutoAdvanceDelaySeconds: (seconds: number) => void;
  setWheelAnimationEnabled: (enabled: boolean) => void;
}

export const useSimulationStore = create<SimulationStoreState>((set) => ({
  running: false,
  pressing: false,
  connected: false,
  autoAdvanceEnabled: false,
  autoAdvanceDelaySeconds: 2,
  wheelAnimationEnabled: true,

  setRunning: (running) => set({ running }),
  setPressing: (pressing) => set({ pressing }),
  setConnected: (connected) => set({ connected }),
  setAutoAdvanceEnabled: (autoAdvanceEnabled) => set({ autoAdvanceEnabled }),
  setAutoAdvanceDelaySeconds: (autoAdvanceDelaySeconds) => set({ autoAdvanceDelaySeconds }),
  setWheelAnimationEnabled: (wheelAnimationEnabled) => set({ wheelAnimationEnabled }),
}));
