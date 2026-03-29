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

let nextSyntheticEventId = -1;
let latestLoadRequestId = 0;

function toFiniteNumber(value: unknown, fallback: number): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return fallback;
  }
  return parsed;
}

function eventDedupKey(event: EventLog): string {
  return [
    event.season_id,
    event.week_id ?? "null",
    event.day_number,
    event.event_type,
    event.description,
    event.involved_houseguests_json ?? "",
    event.data_json ?? "",
  ].join("|");
}

function normalizeHouseguest(rawHouseguest: Record<string, unknown>): Houseguest {
  const base = rawHouseguest as unknown as Houseguest & {
    attributes?: Record<string, unknown> | { attributes: Record<string, unknown> };
  };
  const nested = base.attributes as { attributes?: Record<string, unknown> } | undefined;
  const attributeMap = nested && "attributes" in nested ? (nested.attributes ?? {}) : (base.attributes ?? {});

  const normalizedAttributes = Object.fromEntries(
    Object.entries(attributeMap as Record<string, unknown>).map(([statName, rawValue]) => {
      if (rawValue !== null && typeof rawValue === "object") {
        const value = rawValue as Record<string, unknown>;
        const baseValue = toFiniteNumber(value.base_value ?? value["base_value"], 50);
        const currentValue = toFiniteNumber(value.current_value ?? value["current_value"], baseValue);
        const effectiveValue = toFiniteNumber(
          value.effective_value ?? value["effective_value"],
          currentValue,
        );
        return [
          statName,
          {
            base_value: baseValue,
            current_value: currentValue,
            effective_value: effectiveValue,
          },
        ];
      }
      const scalarValue = toFiniteNumber(rawValue, 50);
      return [
        statName,
        {
          base_value: scalarValue,
          current_value: scalarValue,
          effective_value: scalarValue,
        },
      ];
    }),
  );

  return {
    ...base,
    attributes: normalizedAttributes,
  } as Houseguest;
}

function normalizeIncomingEvent(rawEvent: unknown, fallbackSeasonId: number | null): EventLog | null {
  if (rawEvent === null || typeof rawEvent !== "object") {
    return null;
  }
  const event = rawEvent as Record<string, unknown>;
  const parsedSeasonId = Number(event.season_id ?? fallbackSeasonId ?? 0);
  const parsedDayNumber = Number(event.day_number ?? 0);
  const eventType = typeof event.event_type === "string" ? event.event_type : null;
  const description = typeof event.description === "string" ? event.description : null;

  if (!Number.isFinite(parsedSeasonId) || parsedSeasonId <= 0) {
    return null;
  }
  if (!Number.isFinite(parsedDayNumber) || parsedDayNumber <= 0) {
    return null;
  }
  if (eventType === null || description === null) {
    return null;
  }

  const parsedEventId = Number(event.id);
  const eventId = Number.isFinite(parsedEventId) && parsedEventId > 0 ? parsedEventId : nextSyntheticEventId--;
  const parsedWeekId = Number(event.week_id);
  const weekId = Number.isFinite(parsedWeekId) && parsedWeekId > 0 ? parsedWeekId : null;

  const involvedHouseguestsJson = typeof event.involved_houseguests_json === "string"
    ? event.involved_houseguests_json
    : Array.isArray(event.involved_houseguests)
      ? JSON.stringify(event.involved_houseguests)
      : undefined;

  const dataJson = typeof event.data_json === "string"
    ? event.data_json
    : event.data !== undefined
      ? JSON.stringify(event.data)
      : undefined;

  return {
    id: eventId,
    season_id: parsedSeasonId,
    week_id: weekId,
    day_number: parsedDayNumber,
    event_type: eventType,
    description,
    involved_houseguests_json: involvedHouseguestsJson,
    data_json: dataJson,
  };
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
    const requestId = ++latestLoadRequestId;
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

      if (requestId !== latestLoadRequestId) {
        return;
      }

      const weekNumbers = new Set(weeks.map((week) => week.week_number));
      set((current) => {
        const defaultSelectedWeek = state.season.current_week > 0 ? state.season.current_week : null;
        const preserveSelection = current.seasonId === seasonId
          && current.selectedWeek !== null
          && weekNumbers.has(current.selectedWeek);
        return {
          seasonId,
          season: state.season,
          houseguests: state.houseguests.map((houseguest) =>
            normalizeHouseguest(houseguest as unknown as Record<string, unknown>)),
          relationships,
          alliances,
          weeks,
          competitions: competitions.map((competition) => ({ ...competition, entries: competition.entries ?? [] })),
          events: state.events,
          narrative,
          selectedWeek: preserveSelection ? current.selectedWeek : defaultSelectedWeek,
          loading: false,
        };
      });
    } catch (error) {
      if (requestId !== latestLoadRequestId) {
        return;
      }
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
      events: [
        ...state.events,
        ...detail.events.filter((event) => !state.events.some((existingEvent) => existingEvent.id === event.id)),
      ],
      narrative: [
        ...state.narrative,
        ...detail.narrative.filter((entry) => !state.narrative.some((existingEntry) => existingEntry.id === entry.id)),
      ],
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
    }
    const rawEvent = data.event ?? data;
    const normalizedEvent = normalizeIncomingEvent(rawEvent, get().seasonId);
    if (normalizedEvent !== null) {
      set((state) => {
        const hasIdCollision = state.events.some((existingEvent) => existingEvent.id === normalizedEvent.id);
        const normalizedDedupKey = eventDedupKey(normalizedEvent);
        const hasSignatureCollision = state.events.some((existingEvent) => eventDedupKey(existingEvent) === normalizedDedupKey);
        if (hasIdCollision || hasSignatureCollision) {
          return state;
        }
        return { events: [...state.events, normalizedEvent] };
      });
    }
  },
}));
