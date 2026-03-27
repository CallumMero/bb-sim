import { create } from "zustand";

const DEFAULT_PRODUCER_API_KEY = (import.meta.env.VITE_PRODUCER_API_KEY as string | undefined) ?? "dev-producer-key";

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
  producerApiKey: DEFAULT_PRODUCER_API_KEY,
  pending: false,
  setProducerModeEnabled: (producerModeEnabled) => set({ producerModeEnabled }),
  setProducerApiKey: (producerApiKey) => set({ producerApiKey }),
  setPending: (pending) => set({ pending }),
}));
