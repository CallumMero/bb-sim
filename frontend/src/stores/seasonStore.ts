import { create } from "zustand";

import {
  getAlliances,
  getCompetitions,
  getNarrative,
  getRelationships,
  getSeasonState,
  getSeasonWeeks,
  getStory,
  getViewing,
  getVotingHistory,
} from "../services/api";
import type {
  Alliance,
  Competition,
  EventLog,
  Houseguest,
  NarrativeEntry,
  Relationship,
  SeasonMeta,
  StoryBeat,
  ViewingState,
  VotingHistory,
  WeekSummary,
} from "../types/simulation";

/** The season kept moving under every attempt to read it, so give up rather than mix moments. */
const MAX_CONSISTENT_READS = 4;

let latestLoadRequestId = 0;

function toFiniteNumber(value: unknown, fallback: number): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return fallback;
  }
  return parsed;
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

/** Fetches everything the dashboard shows, all from the same revision. */
async function fetchSeason(seasonId: number) {
  for (let attempt = 0; attempt < MAX_CONSISTENT_READS; attempt += 1) {
    const [state, weeks, competitions, relationships, alliances, narrative, beats, votingHistory] = await Promise.all([
      getSeasonState(seasonId),
      getSeasonWeeks(seasonId),
      getCompetitions(seasonId),
      getRelationships(seasonId),
      getAlliances(seasonId),
      getNarrative(seasonId),
      getStory(seasonId),
      getVotingHistory(seasonId),
    ]);
    const after = await getViewing(seasonId);
    if (after.revision === state.viewing.revision) {
      return { state, weeks, competitions, relationships, alliances, narrative, beats, votingHistory };
    }
  }
  throw new Error("This season is moving in another window. Try again in a moment.");
}

const EMPTY_SEASON = {
  season: null,
  viewing: null,
  houseguests: [],
  relationships: [],
  alliances: [],
  weeks: [],
  competitions: [],
  events: [],
  narrative: [],
  beats: [],
  votingHistory: null,
  selectedWeek: null,
};

interface SeasonStoreState {
  seasonId: number | null;
  season: SeasonMeta | null;
  /** How far this season has been watched. Null until loaded. */
  viewing: ViewingState | null;
  houseguests: Houseguest[];
  relationships: Relationship[];
  alliances: Alliance[];
  weeks: WeekSummary[];
  competitions: Competition[];
  events: EventLog[];
  narrative: NarrativeEntry[];
  beats: StoryBeat[];
  votingHistory: VotingHistory | null;
  selectedWeek: number | null;
  /** True only while there is nothing to show yet; a refresh keeps the current view. */
  loading: boolean;
  error: string | null;
  setSelectedWeek: (weekNumber: number | null) => void;
  loadSeason: (seasonId: number) => Promise<void>;
}

export const useSeasonStore = create<SeasonStoreState>((set, get) => ({
  seasonId: null,
  ...EMPTY_SEASON,
  loading: false,
  error: null,

  setSelectedWeek: (selectedWeek) => set({ selectedWeek }),

  loadSeason: async (seasonId) => {
    const requestId = ++latestLoadRequestId;
    if (get().seasonId !== seasonId) {
      set({ seasonId, ...EMPTY_SEASON });
    }
    set({ loading: get().season === null, error: null });
    try {
      const { state, weeks, competitions, relationships, alliances, narrative, beats, votingHistory } =
        await fetchSeason(seasonId);
      if (requestId !== latestLoadRequestId) {
        return;
      }
      set((current) => {
        const viewedWeek = state.season.current_week > 0 ? state.season.current_week : null;
        // Follow the season, unless an earlier week was deliberately opened.
        const readingHistory = current.selectedWeek !== null
          && current.selectedWeek !== current.season?.current_week
          && weeks.some((week) => week.week_number === current.selectedWeek);
        return {
          season: state.season,
          viewing: state.viewing,
          houseguests: state.houseguests.map((houseguest) =>
            normalizeHouseguest(houseguest as unknown as Record<string, unknown>)),
          relationships,
          alliances,
          weeks,
          competitions: competitions.map((competition) => ({ ...competition, entries: competition.entries ?? [] })),
          events: state.events,
          narrative,
          beats,
          votingHistory,
          selectedWeek: readingHistory ? current.selectedWeek : viewedWeek,
          loading: false,
        };
      });
    } catch (error) {
      // The position is still worth having: it keeps the controls working when a view is withheld.
      const viewing = await getViewing(seasonId).catch(() => get().viewing);
      if (requestId !== latestLoadRequestId) {
        return;
      }
      set({
        viewing,
        loading: false,
        error: error instanceof Error ? error.message : "Failed to load season.",
      });
    }
  },
}));
