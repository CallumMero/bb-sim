import { create } from "zustand";

interface ProducerStoreState {
  producerModeEnabled: boolean;
  producerApiKey: string;
  pending: boolean;
  setProducerModeEnabled: (enabled: boolean) => void;
  setProducerApiKey: (key: string) => void;
  setPending: (pending: boolean) => void;
}

export const useProducerStore = create<ProducerStoreState>((set) => ({
  producerModeEnabled: false,
  producerApiKey: "",
  pending: false,
  setProducerModeEnabled: (producerModeEnabled) => set({ producerModeEnabled }),
  setProducerApiKey: (producerApiKey) => set({ producerApiKey }),
  setPending: (pending) => set({ pending }),
}));
