export type ViewerMode = "tv_viewer" | "feedster" | "production";

export interface AttributeValue {
  base_value: number;
  current_value: number;
  effective_value: number;
}

export interface Houseguest {
  id: number;
  season_id: number;
  name: string;
  age: number;
  hometown: string;
  occupation: string;
  archetype: string;
  secondary_archetype?: string;
  status: "active" | "evicted" | "jury";
  eviction_week: number | null;
  finish_position: number | null;
  drift_total_delta: number;
  drift_total_magnitude: number;
  drift_last_week_magnitude: number;
  drift_last_week: number | null;
  attributes: Record<string, AttributeValue>;
}

export interface Relationship {
  id?: number;
  season_id: number;
  houseguest_a_id: number;
  houseguest_b_id: number;
  personal_affinity: number;
  strategic_assessment: number;
  trust: number;
}

export interface AllianceMember {
  id: number;
  alliance_id: number;
  houseguest_id: number;
  joined_week: number;
  left_week: number | null;
  role: "leader" | "member";
  name?: string;
}

export interface Alliance {
  id: number;
  season_id: number;
  name: string;
  formation_week: number;
  strength: number;
  secrecy: number;
  integrity: number;
  fracture_risk: number;
  last_fracture_week: number | null;
  last_fracture_outcome: "departure" | "subgroup_split" | "dissolution" | "confrontation" | null;
  status: "active" | "dissolved";
  dissolved_week: number | null;
  members?: AllianceMember[];
}

export interface WeekSummary {
  id: number;
  season_id: number;
  week_number: number;
  hoh_id: number | null;
  nominee_1_id: number | null;
  nominee_2_id: number | null;
  veto_winner_id: number | null;
  veto_used: boolean;
  replacement_nominee_id: number | null;
  evicted_id: number | null;
  is_double_eviction: boolean;
  status: "pending" | "active" | "complete";
}

export interface CompetitionDistributionEntry {
  houseguest_id: number;
  probability: number;
}

export interface CompetitionEntry {
  competition_id?: number;
  houseguest_id: number;
  name?: string;
  raw_score: number;
  probability: number;
  final_rank: number;
}

export interface Competition {
  id: number;
  week_id: number;
  week_number?: number;
  comp_type: "hoh" | "veto" | "special";
  category:
    | "pure_strength"
    | "endurance"
    | "physical"
    | "obstacle"
    | "mental"
    | "skill"
    | "endurance_mental"
    | "physical_mental"
    | "social"
    | "full_blend"
    | "crapshoot";
  winner_id: number | null;
  roll_value: number;
  probability_distribution: CompetitionDistributionEntry[];
  entries?: CompetitionEntry[];
}

export interface EventLog {
  id: number;
  season_id: number;
  week_id: number | null;
  day_number: number;
  event_type: string;
  description: string;
  involved_houseguests_json?: string;
  data_json?: string;
}

export interface NarrativeEntry {
  id: number;
  event_id: number | null;
  week_id: number | null;
  houseguest_id: number | null;
  narrative_type: "confessional" | "speech" | "dialogue" | "commentary";
  content: string;
  source: "template" | "llm";
  created_at: string;
}

export type ViewingPhase =
  | "preseason"
  | "hoh"
  | "nominations"
  | "veto_competition"
  | "veto_ceremony"
  | "eviction"
  | "finale"
  | "complete";

/** What the viewer has been shown so far. It never says how much is left. */
export interface ViewingState {
  season_id: number;
  revision: number;
  week_number: number;
  day_number: number;
  phase: ViewingPhase;
  phase_label: string;
  week_complete: boolean;
  season_revealed: boolean;
  next_step: "reveal" | "simulate_week" | "finale" | "none";
}

export interface StoryParticipant {
  id: number;
  name: string;
  role: string;
}

export interface StoryDetail {
  label: string;
  value: string;
}

export interface StoryNarration {
  type: NarrativeEntry["narrative_type"];
  speaker_id: number | null;
  speaker: string | null;
  text: string;
}

export interface StoryBeat {
  event_id: number;
  week_number: number | null;
  day_number: number;
  kind: string;
  title: string;
  summary: string;
  participants: StoryParticipant[];
  details: StoryDetail[];
  narration: StoryNarration[];
}

export interface SeasonMeta {
  id: number;
  name: string;
  status: "setup" | "active" | "complete";
  houseguest_count: number;
  current_week: number;
  config: Record<string, unknown>;
  rng_seed?: number | null;
}

export interface SeasonStateResponse {
  season: SeasonMeta;
  houseguests: Houseguest[];
  relationships: Relationship[];
  alliances: Alliance[];
  weeks: WeekSummary[];
  events: EventLog[];
  viewing: ViewingState;
}

/** Every pacing control answers with the new position; the rest depends on the control. */
export interface PacingResponse {
  mode: string;
  viewing: ViewingState;
}

export interface WeekDetailResponse {
  week: WeekSummary;
  competitions: Competition[];
  votes: Record<string, unknown>[];
  events: EventLog[];
  narrative: NarrativeEntry[];
}

export interface WebSocketEnvelope {
  type: string;
  data: Record<string, unknown>;
  timestamp: string;
}

export interface VotingWeek {
  week_number: number;
  hoh_id: number | null;
  /** The two people on the block at the vote, after any veto. */
  nominee_ids: number[];
  evicted_id: number | null;
  votes: Array<{ voter_id: number; voted_to_evict_id: number }>;
  /** Who the HoH chose when the house tied. */
  tiebreak_vote_id: number | null;
}

/** Only what has been watched so far; `jury` is null until its first ballot. */
export interface VotingHistory {
  weeks: VotingWeek[];
  jury: { votes: Array<{ juror_id: number; voted_for_id: number }>; winner_id: number | null } | null;
}

export type DashboardPanel =
  | "house"
  | "competition"
  | "timeline"
  | "votes"
  | "diary"
  | "alliances"
  | "stats"
  | "web"
  | "producer";

export interface GlobalRosterEntry {
  id: number;
  name: string;
  original_season_id: number;
  birth_age: number;
  archetype: string;
  hometown: string;
  occupation: string;
  status: "available" | "active_in_season" | "deceased";
  deceased_at_season: number | null;
  deceased_at_age: number | null;
  seasons_played: number;
  best_finish: number | null;
  total_comp_wins: number;
  total_hoh_wins: number;
  total_veto_wins: number;
  best_season_hoh_wins: number;
  best_season_veto_wins: number;
  total_days_inside: number;
  total_wins: number;
  current_age: number;
  is_draftable: boolean;
}

export interface RosterSeasonAppearance {
  season_id: number;
  age_at_entry: number;
  finish_position: number | null;
  comp_wins: number;
  hoh_wins: number;
  veto_wins: number;
  days_inside: number;
  was_jury: number;
  was_winner: number;
  key_moments: RosterKeyMoment[];
}

export interface RosterKeyMoment {
  event_type: string;
  description: string;
  day_number?: number;
}

export interface RosterProfile {
  global_houseguest: GlobalRosterEntry & { is_draftable?: boolean };
  current_age: number;
  effective_attributes: Record<string, number>;
  season_appearances: RosterSeasonAppearance[];
}

export interface RosterListResponse {
  items: GlobalRosterEntry[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ArchiveSeasonSummary {
  season_id: number;
  name: string;
  houseguest_count: number;
  weeks_played: number;
  winner_id: number | null;
  winner_name: string | null;
  key_moment_count: number;
  created_at: string;
  completed_at: string;
}

export interface ArchiveSeasonDetail {
  season: {
    id: number;
    name: string;
    houseguest_count: number;
    current_week: number;
    created_at: string;
    completed_at: string;
    config: Record<string, unknown>;
  };
  standings: Array<Record<string, unknown>>;
  key_moments: Array<Record<string, unknown>>;
  alliances: Array<Record<string, unknown>>;
  final_relationships: Relationship[];
}
