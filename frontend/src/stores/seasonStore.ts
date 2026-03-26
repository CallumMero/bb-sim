import { create } from "zustand";

import {
  advanceWeek,
  getAlliances,
  getCompetitions,
  getNarrative,
  getRelationships,
  getSeasonState,
  getSeasonWeeks,
  getWeekDetail,
} from "../services/api";
import type {
  Alliance,
  Competition,
  EventLog,
  Houseguest,
  NarrativeEntry,
  Relationship,
  SeasonMeta,
  WebSocketEnvelope,
  WeekSummary,
} from "../types/simulation";

function normalizeHouseguest(rawHouseguest: Record<string, unknown>): Houseguest {
  const base = rawHouseguest as unknown as Houseguest & {
    attributes?: Record<string, unknown> | { attributes: Record<string, unknown> };
  };
  const nested = base.attributes as { attributes?: Record<string, unknown> } | undefined;
  const attributeMap = nested && "attributes" in nested ? (nested.attributes ?? {}) : (base.attributes ?? {});

  const normalizedAttributes = Object.fromEntries(
    Object.entries(attributeMap as Record<string, Record<string, unknown>>).map(([statName, value]) => [
      statName,
      {
        base_value: Number(value.base_value ?? value["base_value"] ?? 50),
        current_value: Number(value.current_value ?? value["current_value"] ?? 50),
        effective_value: Number(value.effective_value ?? value["effective_value"] ?? value.current_value ?? 50),
      },
    ]),
  );

  return {
    ...base,
    attributes: normalizedAttributes,
  } as Houseguest;
}

interface SeasonStoreState {
  seasonId: number | null;
  season: SeasonMeta | null;
  houseguests: Houseguest[];
  relationships: Relationship[];
  alliances: Alliance[];
  weeks: WeekSummary[];
  competitions: Competition[];
  events: EventLog[];
  narrative: NarrativeEntry[];
  selectedWeek: number | null;
  loading: boolean;
  error: string | null;
  setSeasonId: (seasonId: number | null) => void;
  setSelectedWeek: (weekNumber: number | null) => void;
  loadSeason: (seasonId: number) => Promise<void>;
  refreshCurrentWeek: () => Promise<void>;
  advanceOneWeek: () => Promise<void>;
  applyWebSocketMessage: (message: WebSocketEnvelope) => void;
}

export const useSeasonStore = create<SeasonStoreState>((set, get) => ({
  seasonId: null,
  season: null,
  houseguests: [],
  relationships: [],
  alliances: [],
  weeks: [],
  competitions: [],
  events: [],
  narrative: [],
  selectedWeek: null,
  loading: false,
  error: null,

  setSeasonId: (seasonId) => set({ seasonId }),
  setSelectedWeek: (selectedWeek) => set({ selectedWeek }),

  loadSeason: async (seasonId) => {
    set({ loading: true, error: null });
    try {
      const [state, weeks, competitions, relationships, alliances, narrative] = await Promise.all([
        getSeasonState(seasonId),
        getSeasonWeeks(seasonId),
        getCompetitions(seasonId),
        getRelationships(seasonId),
        getAlliances(seasonId),
        getNarrative(seasonId),
      ]);

      set({
        seasonId,
        season: state.season,
        houseguests: state.houseguests.map((houseguest) => normalizeHouseguest(houseguest as unknown as Record<string, unknown>)),
        relationships,
        alliances,
        weeks,
        competitions: competitions.map((competition) => ({ ...competition, entries: competition.entries ?? [] })),
        events: state.events,
        narrative,
        selectedWeek: state.season.current_week > 0 ? state.season.current_week : null,
        loading: false,
      });
    } catch (error) {
      set({
        loading: false,
        error: error instanceof Error ? error.message : "Failed to load season.",
      });
    }
  },

  refreshCurrentWeek: async () => {
    const { seasonId, season } = get();
    if (seasonId === null || season === null || season.current_week <= 0) {
      return;
    }
    const detail = await getWeekDetail(seasonId, season.current_week);
    set((state) => ({
      events: [...state.events, ...detail.events],
      narrative: [...state.narrative, ...detail.narrative],
    }));
  },

  advanceOneWeek: async () => {
    const { seasonId } = get();
    if (seasonId === null) {
      return;
    }
    set({ loading: true });
    try {
      await advanceWeek(seasonId);
      await get().loadSeason(seasonId);
    } finally {
      set({ loading: false });
    }
  },

  applyWebSocketMessage: (message) => {
    const { type, data } = message;
    if (type === "week_complete") {
      set((state) => ({
        season: state.season
          ? { ...state.season, current_week: Number(data.week_number ?? state.season.current_week) }
          : state.season,
      }));
      return;
    }
    if (type === "social_event" || type === "competition_result" || type === "nomination" || type === "eviction") {
      const maybeEvent = data.event as EventLog | undefined;
      if (maybeEvent !== undefined) {
        set((state) => ({ events: [...state.events, maybeEvent] }));
      }
    }
  },
}));
