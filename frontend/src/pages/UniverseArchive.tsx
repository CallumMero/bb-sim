import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { LoadingState } from "../components/system/LoadingState";
import { RosterProfileCard } from "../components/roster/RosterProfileCard";
import { getArchive, getArchiveSeason, getRoster, getRosterProfile } from "../services/api";
import type { ArchiveSeasonDetail, ArchiveSeasonSummary, GlobalRosterEntry, RosterProfile } from "../types/simulation";
import { archetypeLabel } from "../utils/format";

type UniverseTab = "archive" | "roster";
interface LeaderboardHighlight {
  label: string;
  holder: string;
  value: string;
}

export function UniverseArchivePage() {
  const [activeTab, setActiveTab] = useState<UniverseTab>("archive");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [archiveSeasons, setArchiveSeasons] = useState<ArchiveSeasonSummary[]>([]);
  const [selectedArchive, setSelectedArchive] = useState<ArchiveSeasonDetail | null>(null);
  const [rosterItems, setRosterItems] = useState<GlobalRosterEntry[]>([]);
  const [selectedRosterProfile, setSelectedRosterProfile] = useState<RosterProfile | null>(null);
  const [rosterSearch, setRosterSearch] = useState("");
  const [memorialOnly, setMemorialOnly] = useState(false);
  const [archiveBusyId, setArchiveBusyId] = useState<number | null>(null);
  const [rosterBusyId, setRosterBusyId] = useState<number | null>(null);
  const [highlightIndex, setHighlightIndex] = useState(0);
  const archiveRequestRef = useRef(0);
  const rosterRequestRef = useRef(0);

  useEffect(() => {
    let cancelled = false;
    void Promise.all([getArchive(), getRoster({ page_size: 200 })])
      .then(([archive, roster]) => {
        if (cancelled) {
          return;
        }
        setArchiveSeasons(archive);
        setRosterItems(roster.items);
        setError(null);
      })
      .catch((caughtError: unknown) => {
        if (cancelled) {
          return;
        }
        setArchiveSeasons([]);
        setRosterItems([]);
        setError(caughtError instanceof Error ? caughtError.message : "Failed to load universe data.");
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

  useEffect(() => {
    const timer = window.setInterval(() => {
      setHighlightIndex((current) => current + 1);
    }, 4200);
    return () => window.clearInterval(timer);
  }, []);

  const filteredRoster = useMemo(() => {
    const token = rosterSearch.trim().toLowerCase();
    return rosterItems.filter((item) => {
      if (memorialOnly && item.status !== "deceased") {
        return false;
      }
      if (!token) {
        return true;
      }
      return (
        item.name.toLowerCase().includes(token)
        || item.archetype.toLowerCase().includes(token)
        || item.occupation.toLowerCase().includes(token)
      );
    });
  }, [memorialOnly, rosterItems, rosterSearch]);

  const leaderboardHighlights = useMemo<LeaderboardHighlight[]>(() => {
    if (rosterItems.length === 0) {
      return [
        { label: "Most Seasons Won", holder: "No data yet", value: "-" },
        { label: "Most HoH Wins in a Season", holder: "No data yet", value: "-" },
        { label: "Most HoH Wins Total", holder: "No data yet", value: "-" },
        { label: "Most PoV Wins in a Season", holder: "No data yet", value: "-" },
        { label: "Most PoV Wins Total", holder: "No data yet", value: "-" },
        { label: "Most Days Inside Big Brother", holder: "No data yet", value: "-" },
      ];
    }
    const bySeasonsPlayed = [...rosterItems].sort((a, b) => b.seasons_played - a.seasons_played)[0];
    const bySeasonsWon = [...rosterItems].sort((a, b) => b.total_wins - a.total_wins)[0];
    const byHohSeason = [...rosterItems].sort((a, b) => b.best_season_hoh_wins - a.best_season_hoh_wins)[0];
    const byHohTotal = [...rosterItems].sort((a, b) => b.total_hoh_wins - a.total_hoh_wins)[0];
    const byPovTotal = [...rosterItems].sort((a, b) => b.total_veto_wins - a.total_veto_wins)[0];
    const byDaysInside = [...rosterItems].sort((a, b) => b.total_days_inside - a.total_days_inside)[0];
    const byCompWins = [...rosterItems].sort((a, b) => b.total_comp_wins - a.total_comp_wins)[0];
    const byAge = [...rosterItems].sort((a, b) => b.current_age - a.current_age)[0];
    const bestFinish = [...rosterItems]
      .filter((item) => item.best_finish !== null)
      .sort((a, b) => (a.best_finish ?? 999) - (b.best_finish ?? 999))[0];

    return [
      {
        label: "Most Seasons Played",
        holder: bySeasonsPlayed?.name ?? "N/A",
        value: bySeasonsPlayed !== undefined ? `${bySeasonsPlayed.seasons_played}` : "-",
      },
      {
        label: "Most Competition Wins Total",
        holder: byCompWins?.name ?? "N/A",
        value: byCompWins !== undefined ? `${byCompWins.total_comp_wins}` : "-",
      },
      {
        label: "Best Career Finish",
        holder: bestFinish?.name ?? "N/A",
        value: bestFinish?.best_finish !== null && bestFinish?.best_finish !== undefined ? `#${bestFinish.best_finish}` : "-",
      },
      {
        label: "Current Age (Proxy Only)",
        holder: byAge?.name ?? "N/A",
        value: byAge !== undefined ? `${byAge.current_age}` : "-",
      },
      {
        label: "Most Seasons Won",
        holder: bySeasonsWon?.name ?? "N/A",
        value: bySeasonsWon !== undefined ? `${bySeasonsWon.total_wins}` : "-",
      },
      {
        label: "Most HoH Wins in a Season",
        holder: byHohSeason?.name ?? "N/A",
        value: byHohSeason !== undefined ? `${byHohSeason.best_season_hoh_wins}` : "-",
      },
      {
        label: "Most HoH Wins Total",
        holder: byHohTotal?.name ?? "N/A",
        value: byHohTotal !== undefined ? `${byHohTotal.total_hoh_wins}` : "-",
      },
      {
        label: "Most PoV Wins Total",
        holder: byPovTotal?.name ?? "N/A",
        value: byPovTotal !== undefined ? `${byPovTotal.total_veto_wins}` : "-",
      },
      {
        label: "Most Days Inside Big Brother",
        holder: byDaysInside?.name ?? "N/A",
        value: byDaysInside !== undefined ? `${byDaysInside.total_days_inside} days` : "-",
      },
    ];
  }, [rosterItems]);

  const activeHighlight = leaderboardHighlights[highlightIndex % leaderboardHighlights.length];

  const openArchiveSeason = async (seasonId: number): Promise<void> => {
    const requestId = ++archiveRequestRef.current;
    setArchiveBusyId(seasonId);
    try {
      const detail = await getArchiveSeason(seasonId);
      if (requestId !== archiveRequestRef.current) {
        return;
      }
      setSelectedArchive(detail);
      setError(null);
    } catch (caughtError: unknown) {
      if (requestId !== archiveRequestRef.current) {
        return;
      }
      setError(caughtError instanceof Error ? caughtError.message : "Failed to load season archive detail.");
    } finally {
      if (requestId === archiveRequestRef.current) {
        setArchiveBusyId(null);
      }
    }
  };

  const openRosterProfile = async (globalId: number): Promise<void> => {
    const requestId = ++rosterRequestRef.current;
    setRosterBusyId(globalId);
    try {
      const profile = await getRosterProfile(globalId);
      if (requestId !== rosterRequestRef.current) {
        return;
      }
      setSelectedRosterProfile(profile);
      setError(null);
    } catch (caughtError: unknown) {
      if (requestId !== rosterRequestRef.current) {
        return;
      }
      setError(caughtError instanceof Error ? caughtError.message : "Failed to load roster profile.");
    } finally {
      if (requestId === rosterRequestRef.current) {
        setRosterBusyId(null);
      }
    }
  };

  return (
    <div className="relative isolate mx-auto flex min-h-screen w-full max-w-7xl flex-col gap-4 overflow-hidden p-4">
      <header className="card-shell grid items-stretch gap-4 p-4 lg:grid-cols-[1fr_360px]">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h1 className="brand-heading text-3xl">Big Brother Legacy</h1>
            <p className="panel-subtle">Explore season history, winners, and houseguest legacies.</p>
          </div>
          <Link to="/menu" className="rounded-md border border-[var(--line)] px-3 py-1 text-sm text-[var(--text-muted)] hover:text-[var(--text-main)]">
            Main Menu
          </Link>
        </div>
        <section className="rounded-xl border border-[var(--line)] bg-[rgba(24,29,41,0.62)] p-3">
          <Link
            to="/leaderboards"
            className="mb-2 inline-flex items-center gap-2 text-sm font-semibold text-[var(--accent-gold)] hover:text-[var(--text-main)]"
          >
            Leaderboards <span aria-hidden>→</span>
          </Link>
          <p className="text-xs uppercase tracking-[0.08em] text-[var(--text-muted)]">{activeHighlight.label}</p>
          <p className="mt-1 text-base font-semibold">{activeHighlight.holder}</p>
          <p className="text-sm text-[var(--accent-cyan)]">{activeHighlight.value}</p>
        </section>
      </header>

      <section className="card-shell p-4">
        {error !== null && (
          <p className="mb-3 rounded border border-[var(--accent-rose)] bg-[rgba(242,95,92,0.08)] px-3 py-2 text-sm text-[var(--accent-rose)]">
            {error}
          </p>
        )}
        <div className="mb-3 flex gap-2">
          <button
            type="button"
            onClick={() => setActiveTab("archive")}
            className={`rounded px-3 py-1 text-sm ${activeTab === "archive" ? "border border-[var(--accent-gold)] text-[var(--accent-gold)]" : "border border-[var(--line)] text-[var(--text-muted)]"}`}
          >
            Season Archive
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("roster")}
            className={`rounded px-3 py-1 text-sm ${activeTab === "roster" ? "border border-[var(--accent-gold)] text-[var(--accent-gold)]" : "border border-[var(--line)] text-[var(--text-muted)]"}`}
          >
            Global Roster
          </button>
        </div>

        {loading ? (
          <LoadingState label="Loading universe data..." />
        ) : activeTab === "archive" ? (
          <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
            <aside className="soft-scrollbar max-h-[620px] space-y-2 overflow-y-auto pr-1">
              {archiveSeasons.map((season) => (
                <button
                  key={season.season_id}
                  type="button"
                  disabled={archiveBusyId === season.season_id}
                  onClick={() => void openArchiveSeason(season.season_id)}
                  className="w-full rounded-lg border border-[var(--line)] bg-[rgba(24,29,41,0.6)] p-3 text-left hover:border-[var(--accent-cyan)]"
                >
                  <p className="font-semibold">{season.name}</p>
                  <p className="panel-subtle">Winner: {season.winner_name ?? "TBD"} | Weeks: {season.weeks_played}</p>
                  <p className="panel-subtle">
                    Key Moments: {season.key_moment_count}
                    {archiveBusyId === season.season_id ? " | Loading..." : ""}
                  </p>
                </button>
              ))}
              {archiveSeasons.length === 0 && <p className="panel-subtle">No completed seasons yet.</p>}
            </aside>
            <section className="space-y-3">
              {selectedArchive === null ? (
                <p className="panel-subtle">Select a season to view full history.</p>
              ) : (
                <>
                  <h2 className="panel-title">{selectedArchive.season.name}</h2>
                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-lg border border-[var(--line)] p-3">
                      <h3 className="text-sm font-semibold">Final Standings</h3>
                      <ul className="mt-2 space-y-1 text-sm">
                        {selectedArchive.standings.map((entry) => (
                          <li key={String(entry.id)}>
                            #{String(entry.finish_position ?? "-")} {String(entry.name)}
                          </li>
                        ))}
                      </ul>
                    </div>
                    <div className="rounded-lg border border-[var(--line)] p-3">
                      <h3 className="text-sm font-semibold">Key Moments</h3>
                      <ul className="mt-2 max-h-[240px] space-y-2 overflow-y-auto text-sm">
                        {selectedArchive.key_moments.map((moment) => (
                          <li key={String(moment.event_id)}>
                            <span className="text-xs text-[var(--accent-cyan)]">
                              {String(moment.week_label)}: {String(moment.title)}
                            </span>
                            <br />
                            {String(moment.summary)}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </>
              )}
            </section>
          </div>
        ) : (
          <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
            <aside>
              <div className="mb-2 space-y-2">
                <input
                  value={rosterSearch}
                  onChange={(event) => setRosterSearch(event.target.value)}
                  placeholder="Search name/archetype/occupation..."
                  className="w-full rounded border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
                />
                <label className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                  <input type="checkbox" checked={memorialOnly} onChange={(event) => setMemorialOnly(event.target.checked)} />
                  Memorial only (deceased)
                </label>
              </div>
              <div className="soft-scrollbar max-h-[580px] space-y-2 overflow-y-auto pr-1">
                {filteredRoster.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    disabled={rosterBusyId === item.id}
                    onClick={() => void openRosterProfile(item.id)}
                    className={`w-full rounded-lg border p-3 text-left ${
                      item.status === "deceased"
                        ? "border-[var(--line)] bg-[rgba(120,120,120,0.25)] text-[var(--text-muted)]"
                        : "border-[var(--line)] bg-[rgba(24,29,41,0.6)] hover:border-[var(--accent-cyan)]"
                    }`}
                  >
                    <p className="font-semibold">{item.name}</p>
                    <p className="panel-subtle">
                      Age {item.current_age} | {archetypeLabel(item.archetype)}
                    </p>
                    <p className="panel-subtle">Status: {item.status}</p>
                    {rosterBusyId === item.id && <p className="panel-subtle">Loading profile...</p>}
                  </button>
                ))}
                {filteredRoster.length === 0 && (
                  <p className="panel-subtle">No roster profiles match your current filters.</p>
                )}
              </div>
            </aside>
            <section className="rounded-lg border border-[var(--line)] p-3">
              {selectedRosterProfile === null ? (
                <p className="panel-subtle">Select a houseguest to view full cross-season profile.</p>
              ) : (
                <div className="soft-scrollbar max-h-[620px] overflow-y-auto pr-1">
                  <RosterProfileCard profile={selectedRosterProfile} />
                </div>
              )}
            </section>
          </div>
        )}
      </section>
    </div>
  );
}
