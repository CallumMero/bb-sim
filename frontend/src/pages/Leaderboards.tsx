import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { CinematicBackdrop } from "../components/layout/CinematicBackdrop";
import { RosterProfileModal } from "../components/roster/RosterProfileCard";
import { LoadingState } from "../components/system/LoadingState";
import { getRoster, getRosterProfile } from "../services/api";
import type { GlobalRosterEntry, RosterProfile } from "../types/simulation";
import { archetypeLabel } from "../utils/format";

type LeaderboardTab =
  | "seasons_played"
  | "comp_wins_total"
  | "best_finish"
  | "current_age"
  | "hoh_season"
  | "hoh_total"
  | "pov_season"
  | "pov_total"
  | "days_inside";

const TAB_LABELS: Record<LeaderboardTab, string> = {
  seasons_played: "Most Seasons Played",
  comp_wins_total: "Most Comp Wins Total",
  best_finish: "Best Career Finish",
  current_age: "Current Age (Proxy Only)",
  hoh_season: "Most HoH Wins (Season)",
  hoh_total: "Most HoH Wins (Total)",
  pov_season: "Most PoV Wins (Season)",
  pov_total: "Most PoV Wins (Total)",
  days_inside: "Most Days Inside BB",
};

interface RankedRow {
  id: number;
  name: string;
  archetype: string;
  value: number;
  valueLabel: string;
}

function rankByCount(
  items: GlobalRosterEntry[],
  metric: (item: GlobalRosterEntry) => number,
  formatValue: (value: number) => string = (value) => `${value}`,
): RankedRow[] {
  return [...items]
    .sort((a, b) => metric(b) - metric(a) || b.seasons_played - a.seasons_played || a.name.localeCompare(b.name))
    .map((item) => ({
      id: item.id,
      name: item.name,
      archetype: item.archetype,
      value: metric(item),
      valueLabel: formatValue(metric(item)),
    }));
}

function computeRows(items: GlobalRosterEntry[], tab: LeaderboardTab): RankedRow[] {
  switch (tab) {
    case "seasons_played":
      return [...items]
        .sort((a, b) => b.seasons_played - a.seasons_played || b.total_comp_wins - a.total_comp_wins || a.name.localeCompare(b.name))
        .map((item) => ({
          id: item.id,
          name: item.name,
          archetype: item.archetype,
          value: item.seasons_played,
          valueLabel: `${item.seasons_played}`,
        }));
    case "comp_wins_total":
      return [...items]
        .sort((a, b) => b.total_comp_wins - a.total_comp_wins || b.seasons_played - a.seasons_played || a.name.localeCompare(b.name))
        .map((item) => ({
          id: item.id,
          name: item.name,
          archetype: item.archetype,
          value: item.total_comp_wins,
          valueLabel: `${item.total_comp_wins}`,
        }));
    case "best_finish":
      return [...items]
        .filter((item) => item.best_finish !== null)
        .sort((a, b) => (a.best_finish ?? 999) - (b.best_finish ?? 999) || b.seasons_played - a.seasons_played || a.name.localeCompare(b.name))
        .map((item) => ({
          id: item.id,
          name: item.name,
          archetype: item.archetype,
          value: -(item.best_finish ?? 999),
          valueLabel: `#${item.best_finish}`,
        }));
    case "current_age":
      return [...items]
        .sort((a, b) => b.current_age - a.current_age || b.seasons_played - a.seasons_played || a.name.localeCompare(b.name))
        .map((item) => ({
          id: item.id,
          name: item.name,
          archetype: item.archetype,
          value: item.current_age,
          valueLabel: `${item.current_age}`,
        }));
    case "hoh_season":
      return rankByCount(items, (item) => item.best_season_hoh_wins);
    case "hoh_total":
      return rankByCount(items, (item) => item.total_hoh_wins);
    case "pov_season":
      return rankByCount(items, (item) => item.best_season_veto_wins);
    case "pov_total":
      return rankByCount(items, (item) => item.total_veto_wins);
    case "days_inside":
      return rankByCount(items, (item) => item.total_days_inside, (value) => `${value} days`);
    default:
      return [];
  }
}

export function LeaderboardsPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [activeTab, setActiveTab] = useState<LeaderboardTab>("seasons_played");
  const [items, setItems] = useState<GlobalRosterEntry[]>([]);
  const [profile, setProfile] = useState<RosterProfile | null>(null);
  const [profileOpen, setProfileOpen] = useState(false);
  const [profileBusyId, setProfileBusyId] = useState<number | null>(null);
  const profileRequestRef = useRef(0);

  const openProfile = async (globalId: number): Promise<void> => {
    const requestId = ++profileRequestRef.current;
    setProfileBusyId(globalId);
    try {
      const loadedProfile = await getRosterProfile(globalId);
      if (requestId !== profileRequestRef.current) {
        return;
      }
      setProfile(loadedProfile);
      setProfileOpen(true);
      setError(null);
    } catch (caughtError: unknown) {
      if (requestId !== profileRequestRef.current) {
        return;
      }
      setError(caughtError instanceof Error ? caughtError.message : "Failed to load houseguest profile.");
    } finally {
      if (requestId === profileRequestRef.current) {
        setProfileBusyId(null);
      }
    }
  };

  useEffect(() => {
    let cancelled = false;
    void getRoster({ page_size: 500 })
      .then((response) => {
        if (cancelled) {
          return;
        }
        setItems(response.items);
        setError(null);
      })
      .catch((caughtError: unknown) => {
        if (cancelled) {
          return;
        }
        setItems([]);
        setError(caughtError instanceof Error ? caughtError.message : "Failed to load leaderboard data.");
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const filteredItems = useMemo(() => {
    const token = search.trim().toLowerCase();
    if (!token) {
      return items;
    }
    return items.filter((item) => item.name.toLowerCase().includes(token));
  }, [items, search]);

  const rows = useMemo(() => computeRows(filteredItems, activeTab).slice(0, 100), [activeTab, filteredItems]);

  return (
    <main className="relative isolate flex min-h-screen items-center justify-center overflow-hidden px-4 py-8">
      <CinematicBackdrop />
      <section className="w-full max-w-6xl rounded-3xl border border-[var(--line)] bg-[rgba(15,19,29,0.6)] p-6 backdrop-blur-md">
        <header className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="brand-heading text-5xl">Leaderboards</h1>
            <p className="panel-subtle">Track long-term records across your Big Brother universe.</p>
          </div>
          <div className="flex items-center gap-2">
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search houseguest..."
              className="w-56 rounded border border-[var(--line)] bg-[var(--bg-soft)] px-3 py-2 text-sm"
            />
            <Link
              to="/history"
              className="rounded-md border border-[var(--line)] px-3 py-2 text-xs tracking-[0.16em] text-[var(--text-muted)] hover:text-[var(--text-main)]"
            >
              BACK
            </Link>
          </div>
        </header>

        <div className="mb-3 flex flex-wrap gap-2">
          {(Object.keys(TAB_LABELS) as LeaderboardTab[]).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setActiveTab(tab)}
              className={`rounded-full border px-3 py-1 text-xs transition ${
                activeTab === tab
                  ? "border-[var(--accent-gold)] text-[var(--accent-gold)]"
                  : "border-[var(--line)] text-[var(--text-muted)] hover:text-[var(--text-main)]"
              }`}
            >
              {TAB_LABELS[tab]}
            </button>
          ))}
        </div>

        {loading ? (
          <LoadingState label="Loading leaderboard data..." />
        ) : (
          <section className="rounded-xl border border-[var(--line)] bg-[rgba(24,29,41,0.66)] p-3">
            {error !== null && (
              <p className="mb-3 rounded-md border border-[var(--accent-rose)] bg-[rgba(242,95,92,0.08)] px-3 py-2 text-sm text-[var(--accent-rose)]">
                {error}
              </p>
            )}
            <div className="soft-scrollbar max-h-[560px] overflow-y-auto">
                {rows.map((row, index) => (
                  <button
                    key={row.id}
                    type="button"
                    disabled={profileBusyId === row.id}
                    onClick={() => void openProfile(row.id)}
                    className="grid w-full grid-cols-[60px_minmax(0,1fr)_120px] items-center gap-3 border-b border-[rgba(255,255,255,0.06)] px-2 py-2 text-left text-sm transition last:border-b-0 hover:bg-[rgba(255,255,255,0.04)]"
                  >
                    <span className="text-[var(--accent-gold)]">#{index + 1}</span>
                    <div>
                      <p className="font-semibold">{row.name}</p>
                      <p className="text-xs text-[var(--text-muted)]">
                        {profileBusyId === row.id ? "Loading profile..." : archetypeLabel(row.archetype)}
                      </p>
                    </div>
                    <span className="text-right font-semibold">{row.valueLabel}</span>
                  </button>
                ))}
                {rows.length === 0 && <p className="panel-subtle px-2 py-3">No matching houseguests found.</p>}
              </div>
          </section>
        )}
      </section>
      <RosterProfileModal profile={profile} open={profileOpen} onClose={() => setProfileOpen(false)} />
    </main>
  );
}
