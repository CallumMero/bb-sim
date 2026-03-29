import axios from "axios";

import type {
  Alliance,
  ArchiveSeasonDetail,
  ArchiveSeasonSummary,
  Competition,
  Houseguest,
  NarrativeEntry,
  Relationship,
  RosterListResponse,
  SeasonMeta,
  SeasonStateResponse,
  ViewerMode,
  WeekDetailResponse,
  WeekSummary,
} from "../types/simulation";
import { useProducerStore } from "../stores/producerStore";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api";

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30_000,
});

function normalizeApiError(error: unknown): Error {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error ? error : new Error("Unexpected request error.");
  }

  const responseData = error.response?.data;
  const statusCode = error.response?.status;

  const stringifyUnknown = (value: unknown): string | null => {
    if (typeof value === "string" && value.trim().length > 0) {
      return value;
    }
    if (value !== null && typeof value === "object") {
      try {
        return JSON.stringify(value);
      } catch {
        return null;
      }
    }
    return null;
  };

  const detail = (() => {
    if (responseData !== null && typeof responseData === "object") {
      const detailValue = (responseData as { detail?: unknown }).detail;
      if (typeof detailValue === "string" && detailValue.trim().length > 0) {
        return detailValue;
      }
      if (Array.isArray(detailValue) && detailValue.length > 0) {
        const first = detailValue[0];
        if (first !== null && typeof first === "object" && "msg" in first) {
          const msg = (first as { msg?: unknown }).msg;
          if (typeof msg === "string" && msg.trim().length > 0) {
            return msg;
          }
        }
        const serialized = stringifyUnknown(first);
        if (serialized !== null) {
          return serialized;
        }
      }
      const messageValue = (responseData as { message?: unknown }).message;
      if (typeof messageValue === "string" && messageValue.trim().length > 0) {
        return messageValue;
      }
    }
    return stringifyUnknown(responseData);
  })();

  if (detail !== null) {
    return statusCode !== undefined ? new Error(`${detail} (HTTP ${statusCode})`) : new Error(detail);
  }

  if (error.message.trim().length > 0) {
    return statusCode !== undefined ? new Error(`${error.message} (HTTP ${statusCode})`) : new Error(error.message);
  }

  return new Error(statusCode !== undefined ? `Request failed (HTTP ${statusCode}).` : "Network request failed.");
}

api.interceptors.response.use(
  (response) => response,
  (error: unknown) => Promise.reject(normalizeApiError(error)),
);

function producerHeaders(): Record<string, string> {
  const key = useProducerStore.getState().producerApiKey.trim();
  return key ? { "X-Producer-Key": key } : {};
}

function producerRequestConfig(): { headers: Record<string, string> } {
  return { headers: producerHeaders() };
}

export interface CreateSeasonInput {
  name: string;
  houseguest_count: number;
  config?: Record<string, unknown>;
}

export interface InjectTwistInput {
  twist_type: string;
  target_week: number;
  params?: Record<string, unknown>;
}

export interface ModifyAttributeInput {
  houseguest_id: number;
  stat_name: string;
  new_value: number;
  update_base?: boolean;
}

export interface ForceNominationInput {
  week_number?: number;
  hoh_id: number;
  nominee_1_id: number;
  nominee_2_id: number;
}

export interface TriggerEventInput {
  event_type: string;
  day_number?: number;
  involved_houseguest_ids?: number[];
  description?: string;
  data?: Record<string, unknown>;
}

export interface AdjustProbabilityInput {
  houseguest_id: number;
  competition_category: string;
  magnitude: number;
  duration_days: number;
}

export async function listSeasons(): Promise<SeasonMeta[]> {
  const response = await api.get<{ seasons: SeasonMeta[] }>("/seasons");
  return response.data.seasons;
}

export async function createSeason(payload: CreateSeasonInput): Promise<SeasonStateResponse> {
  const response = await api.post<SeasonStateResponse>("/seasons", payload, producerRequestConfig());
  return response.data;
}

export async function getSeasonState(seasonId: number): Promise<SeasonStateResponse> {
  const response = await api.get<SeasonStateResponse>(`/seasons/${seasonId}`);
  return response.data;
}

export async function getSeasonWeeks(seasonId: number): Promise<WeekSummary[]> {
  const response = await api.get<{ weeks: WeekSummary[] }>(`/seasons/${seasonId}/weeks`);
  return response.data.weeks;
}

export async function getWeekDetail(seasonId: number, weekNumber: number): Promise<WeekDetailResponse> {
  const response = await api.get<WeekDetailResponse>(`/seasons/${seasonId}/weeks/${weekNumber}`);
  return response.data;
}

export async function advanceWeek(seasonId: number): Promise<WeekDetailResponse> {
  const response = await api.post<WeekDetailResponse>(
    `/seasons/${seasonId}/advance`,
    undefined,
    producerRequestConfig(),
  );
  return response.data;
}

export async function runFullSeason(seasonId: number): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/run-full`,
    undefined,
    producerRequestConfig(),
  );
  return response.data;
}

export async function getNarrative(seasonId: number): Promise<NarrativeEntry[]> {
  const response = await api.get<{ narrative: NarrativeEntry[] }>(`/seasons/${seasonId}/narrative`);
  return response.data.narrative;
}

export async function getHouseguests(seasonId: number, mode: ViewerMode = "tv_viewer"): Promise<Houseguest[]> {
  const response = await api.get<{ houseguests: Houseguest[] }>(`/seasons/${seasonId}/houseguests`, {
    params: { mode },
  });
  return response.data.houseguests;
}

export async function getHouseguestProfile(seasonId: number, houseguestId: number): Promise<Record<string, unknown>> {
  const response = await api.get<Record<string, unknown>>(`/seasons/${seasonId}/houseguests/${houseguestId}`);
  return response.data;
}

export async function getHouseguestAttributes(
  seasonId: number,
  houseguestId: number,
  mode: ViewerMode = "production",
): Promise<Record<string, unknown>> {
  const response = await api.get<Record<string, unknown>>(
    `/seasons/${seasonId}/houseguests/${houseguestId}/attributes`,
    { params: { mode } },
  );
  return response.data;
}

export async function getCompetitions(seasonId: number): Promise<Competition[]> {
  const response = await api.get<{ competitions: Competition[] }>(`/seasons/${seasonId}/competitions`);
  return response.data.competitions;
}

export async function getCompetitionDetail(seasonId: number, competitionId: number): Promise<Competition> {
  const response = await api.get<Competition>(`/seasons/${seasonId}/competitions/${competitionId}`);
  return response.data;
}

export async function getRelationships(seasonId: number): Promise<Relationship[]> {
  const response = await api.get<{ relationships: Relationship[] }>(`/seasons/${seasonId}/relationships`);
  return response.data.relationships;
}

export async function getHouseguestRelationships(seasonId: number, houseguestId: number): Promise<Relationship[]> {
  const response = await api.get<{ relationships: Relationship[] }>(
    `/seasons/${seasonId}/relationships/${houseguestId}`,
  );
  return response.data.relationships;
}

export async function getAlliances(seasonId: number): Promise<Alliance[]> {
  const response = await api.get<{ alliances: Alliance[] }>(`/seasons/${seasonId}/alliances`);
  return response.data.alliances;
}

export async function injectTwist(seasonId: number, payload: InjectTwistInput): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/producer/inject-twist`,
    payload,
    producerRequestConfig(),
  );
  return response.data;
}

export async function modifyAttribute(
  seasonId: number,
  payload: ModifyAttributeInput,
): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/producer/modify-attribute`,
    payload,
    producerRequestConfig(),
  );
  return response.data;
}

export async function forceNomination(
  seasonId: number,
  payload: ForceNominationInput,
): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/producer/force-nomination`,
    payload,
    producerRequestConfig(),
  );
  return response.data;
}

export async function triggerEvent(seasonId: number, payload: TriggerEventInput): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/producer/trigger-event`,
    payload,
    producerRequestConfig(),
  );
  return response.data;
}

export async function adjustProbability(
  seasonId: number,
  payload: AdjustProbabilityInput,
): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/producer/adjust-probability`,
    payload,
    producerRequestConfig(),
  );
  return response.data;
}

export async function rewindSeason(seasonId: number, weekNumber: number): Promise<SeasonStateResponse> {
  const response = await api.post<SeasonStateResponse>(
    `/seasons/${seasonId}/rewind/${weekNumber}`,
    undefined,
    producerRequestConfig(),
  );
  return response.data;
}

export interface RosterQuery {
  page?: number;
  page_size?: number;
  search?: string;
  status?: string;
  archetype?: string;
  age_min?: number;
  age_max?: number;
  min_seasons_played?: number;
  max_seasons_played?: number;
  best_finish_max?: number;
  best_finish_min?: number;
}

export async function getRoster(query: RosterQuery = {}): Promise<RosterListResponse> {
  const response = await api.get<RosterListResponse>("/roster", { params: query });
  return response.data;
}

export async function getRosterProfile(globalId: number): Promise<Record<string, unknown>> {
  const response = await api.get<Record<string, unknown>>(`/roster/${globalId}`);
  return response.data;
}

export async function getArchive(): Promise<ArchiveSeasonSummary[]> {
  const response = await api.get<{ seasons: ArchiveSeasonSummary[] }>("/archive");
  return response.data.seasons;
}

export async function getArchiveSeason(seasonId: number): Promise<ArchiveSeasonDetail> {
  const response = await api.get<ArchiveSeasonDetail>(`/archive/${seasonId}`);
  return response.data;
}

export async function pacingNextEvent(seasonId: number): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/pacing/next-event`,
    undefined,
    producerRequestConfig(),
  );
  return response.data;
}

export async function pacingNextCompetition(seasonId: number): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/pacing/next-competition`,
    undefined,
    producerRequestConfig(),
  );
  return response.data;
}

export async function pacingNextCeremony(seasonId: number): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/pacing/next-ceremony`,
    undefined,
    producerRequestConfig(),
  );
  return response.data;
}

export async function pacingEndDay(seasonId: number): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/pacing/end-day`,
    undefined,
    producerRequestConfig(),
  );
  return response.data;
}

export async function pacingEndWeek(seasonId: number): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/pacing/end-week`,
    undefined,
    producerRequestConfig(),
  );
  return response.data;
}

export async function pacingSkipWeeks(seasonId: number, count: number): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/pacing/skip-weeks`,
    { count },
    producerRequestConfig(),
  );
  return response.data;
}

export async function pacingEndSeason(seasonId: number): Promise<Record<string, unknown>> {
  const response = await api.post<Record<string, unknown>>(
    `/seasons/${seasonId}/pacing/end-season`,
    undefined,
    producerRequestConfig(),
  );
  return response.data;
}
