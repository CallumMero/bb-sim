import { useMemo, useState } from "react";

import { AttributeBar } from "../houseguest/AttributeBar";
import type { RosterKeyMoment, RosterProfile, RosterSeasonAppearance } from "../../types/simulation";
import { archetypeLabel, shortStatus } from "../../utils/format";

/** Career moments keep every stored event; only these are worth reading back. */
const MOMENT_TYPES = new Set([
  "competition",
  "nomination",
  "veto_ceremony",
  "eviction",
  "betrayal",
  "alliance_formed",
  "alliance_dissolved",
  "argument",
  "bonding",
  "finale",
]);

function readableMoments(moments: RosterKeyMoment[]): RosterKeyMoment[] {
  return moments
    .filter((moment) => MOMENT_TYPES.has(moment.event_type))
    .map((moment) => ({ ...moment, description: moment.description.replace(/\bHG \d+\b/g, "a houseguest") }));
}

interface RosterProfileCardProps {
  profile: RosterProfile;
}

interface StatTile {
  label: string;
  value: string;
  accent?: boolean;
}

function ordinal(position: number): string {
  const remainder10 = position % 10;
  const remainder100 = position % 100;
  if (remainder10 === 1 && remainder100 !== 11) {
    return `${position}st`;
  }
  if (remainder10 === 2 && remainder100 !== 12) {
    return `${position}nd`;
  }
  if (remainder10 === 3 && remainder100 !== 13) {
    return `${position}rd`;
  }
  return `${position}th`;
}

function appearanceResult(appearance: RosterSeasonAppearance): string {
  if (appearance.was_winner === 1) {
    return "Winner";
  }
  if (appearance.finish_position !== null) {
    return ordinal(appearance.finish_position);
  }
  return "-";
}

export function RosterProfileCard({ profile }: RosterProfileCardProps) {
  const [expandedSeasonId, setExpandedSeasonId] = useState<number | null>(null);
  const houseguest = profile.global_houseguest;
  const deceased = houseguest.status === "deceased";

  const statTiles = useMemo<StatTile[]>(() => [
    { label: "Seasons", value: `${houseguest.seasons_played}` },
    { label: "Championships", value: `${houseguest.total_wins}`, accent: houseguest.total_wins > 0 },
    {
      label: "Best Finish",
      value: houseguest.best_finish !== null ? ordinal(houseguest.best_finish) : "-",
    },
    { label: "Comp Wins", value: `${houseguest.total_comp_wins}` },
    { label: "HoH Wins", value: `${houseguest.total_hoh_wins}` },
    { label: "PoV Wins", value: `${houseguest.total_veto_wins}` },
    { label: "Days Inside", value: `${houseguest.total_days_inside}` },
    {
      label: "Best Season",
      value: `${houseguest.best_season_hoh_wins} HoH / ${houseguest.best_season_veto_wins} PoV`,
    },
  ], [houseguest]);

  return (
    <div>
      <header className="mb-4">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-2xl font-semibold">{houseguest.name}</h3>
          {houseguest.total_wins > 0 && (
            <span className="rounded-full border border-[var(--accent-gold)] px-2 py-0.5 text-xs text-[var(--accent-gold)]">
              {houseguest.total_wins === 1 ? "Champion" : `${houseguest.total_wins}x Champion`}
            </span>
          )}
          {deceased && (
            <span className="rounded-full border border-[var(--line)] px-2 py-0.5 text-xs text-[var(--text-muted)]">
              In Memoriam{houseguest.deceased_at_season !== null ? ` · Season ${houseguest.deceased_at_season}` : ""}
            </span>
          )}
        </div>
        <p className="panel-subtle mt-1">
          {archetypeLabel(houseguest.archetype)} | Age {profile.current_age} | {houseguest.hometown} | {houseguest.occupation}
        </p>
      </header>

      <section className="mb-5 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {statTiles.map((tile) => (
          <div key={tile.label} className="rounded-lg border border-[var(--line)] bg-[rgba(24,29,41,0.6)] p-2 text-center">
            <p className={`text-lg font-semibold ${tile.accent === true ? "text-[var(--accent-gold)]" : ""}`}>{tile.value}</p>
            <p className="text-xs uppercase tracking-[0.08em] text-[var(--text-muted)]">{tile.label}</p>
          </div>
        ))}
      </section>

      <section className="mb-5">
        <h4 className="panel-title mb-2">Season History</h4>
        {profile.season_appearances.length === 0 ? (
          <p className="panel-subtle">No completed seasons yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--line)] text-left text-xs uppercase tracking-[0.08em] text-[var(--text-muted)]">
                  <th className="px-2 py-1">Season</th>
                  <th className="px-2 py-1">Age</th>
                  <th className="px-2 py-1">Result</th>
                  <th className="px-2 py-1 text-right">HoH</th>
                  <th className="px-2 py-1 text-right">PoV</th>
                  <th className="px-2 py-1 text-right">Comps</th>
                  <th className="px-2 py-1 text-right">Days</th>
                  <th className="px-2 py-1">Jury</th>
                  <th className="px-2 py-1" aria-label="Key moments toggle" />
                </tr>
              </thead>
              <tbody>
                {profile.season_appearances.map((appearance) => (
                  <SeasonHistoryRow
                    key={appearance.season_id}
                    appearance={appearance}
                    expanded={expandedSeasonId === appearance.season_id}
                    onToggle={() =>
                      setExpandedSeasonId(
                        expandedSeasonId === appearance.season_id ? null : appearance.season_id,
                      )
                    }
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section>
        <h4 className="panel-title mb-2">Attributes (Age-Adjusted)</h4>
        <div className="grid gap-2 md:grid-cols-2">
          {Object.entries(profile.effective_attributes).map(([name, value]) => (
            <AttributeBar key={name} label={name} value={Number(value)} />
          ))}
        </div>
      </section>
    </div>
  );
}

interface SeasonHistoryRowProps {
  appearance: RosterSeasonAppearance;
  expanded: boolean;
  onToggle: () => void;
}

function SeasonHistoryRow({ appearance, expanded, onToggle }: SeasonHistoryRowProps) {
  const moments = readableMoments(appearance.key_moments);
  const result = appearanceResult(appearance);
  return (
    <>
      <tr className="border-b border-[rgba(255,255,255,0.06)]">
        <td className="px-2 py-1.5">Season {appearance.season_id}</td>
        <td className="px-2 py-1.5">{appearance.age_at_entry}</td>
        <td className={`px-2 py-1.5 ${appearance.was_winner === 1 ? "font-semibold text-[var(--accent-gold)]" : ""}`}>
          {result}
        </td>
        <td className="px-2 py-1.5 text-right">{appearance.hoh_wins}</td>
        <td className="px-2 py-1.5 text-right">{appearance.veto_wins}</td>
        <td className="px-2 py-1.5 text-right">{appearance.comp_wins}</td>
        <td className="px-2 py-1.5 text-right">{appearance.days_inside}</td>
        <td className="px-2 py-1.5">{appearance.was_jury === 1 ? "Yes" : "-"}</td>
        <td className="px-2 py-1.5 text-right">
          {moments.length > 0 && (
            <button
              type="button"
              onClick={onToggle}
              className="rounded border border-[var(--line)] px-2 py-0.5 text-xs text-[var(--text-muted)] hover:text-[var(--text-main)]"
            >
              {expanded ? "Hide" : `Moments (${moments.length})`}
            </button>
          )}
        </td>
      </tr>
      {expanded && moments.length > 0 && (
        <tr className="border-b border-[rgba(255,255,255,0.06)] bg-[rgba(16,19,26,0.5)]">
          <td colSpan={9} className="px-3 py-2">
            <ul className="space-y-1 text-xs text-[var(--text-muted)]">
              {moments.slice(0, 6).map((moment, index) => (
                <li key={`${appearance.season_id}-${index}`}>
                  <span className="text-[var(--accent-cyan)]">{shortStatus(moment.event_type)}:</span> {moment.description}
                </li>
              ))}
              {moments.length > 6 && <li>...and {moments.length - 6} more.</li>}
            </ul>
          </td>
        </tr>
      )}
    </>
  );
}

interface RosterProfileModalProps {
  profile: RosterProfile | null;
  open: boolean;
  onClose: () => void;
}

export function RosterProfileModal({ profile, open, onClose }: RosterProfileModalProps) {
  if (!open || profile === null) {
    return null;
  }
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4"
      onClick={onClose}
      role="presentation"
    >
      <div
        className="card-shell soft-scrollbar max-h-[88vh] w-full max-w-3xl overflow-y-auto p-5"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={`${profile.global_houseguest.name} profile`}
      >
        <div className="mb-2 flex justify-end">
          <button
            type="button"
            className="rounded border border-[var(--line)] px-2 py-1 text-sm text-[var(--text-muted)] hover:text-[var(--text-main)]"
            onClick={onClose}
          >
            Close
          </button>
        </div>
        <RosterProfileCard profile={profile} />
      </div>
    </div>
  );
}
