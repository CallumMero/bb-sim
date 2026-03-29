import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { LoadingState } from "../components/system/LoadingState";
import { createSeason, getRoster, listSeasons } from "../services/api";
import type { GlobalRosterEntry, SeasonMeta } from "../types/simulation";

export function SeasonSetupPage() {
  const navigate = useNavigate();
  const [name, setName] = useState("Big Brother Season");
  const [houseguestCount, setHouseguestCount] = useState(14);
  const [seedInput, setSeedInput] = useState("");
  const [draftSearch, setDraftSearch] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [recentSeasons, setRecentSeasons] = useState<SeasonMeta[]>([]);
  const [recentLoading, setRecentLoading] = useState(false);
  const [recentLoadFailed, setRecentLoadFailed] = useState(false);
  const [rosterLoading, setRosterLoading] = useState(false);
  const [rosterLoadFailed, setRosterLoadFailed] = useState(false);
  const [availableRoster, setAvailableRoster] = useState<GlobalRosterEntry[]>([]);
  const [selectedVeteranIds, setSelectedVeteranIds] = useState<number[]>([]);

  const parseBoundedInteger = (rawValue: string, min: number, max: number): number => {
    const parsed = Number(rawValue);
    if (!Number.isFinite(parsed)) {
      return min;
    }
    const normalized = Math.trunc(parsed);
    return Math.max(min, Math.min(max, normalized));
  };

  useEffect(() => {
    let cancelled = false;
    setRecentLoading(true);
    void listSeasons()
      .then((seasons) => {
        if (!cancelled) {
          setRecentSeasons(seasons);
          setRecentLoadFailed(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setRecentSeasons([]);
          setRecentLoadFailed(true);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setRecentLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setRosterLoading(true);
    void getRoster({ page_size: 200, status: "available" })
      .then((response) => {
        if (!cancelled) {
          setAvailableRoster(response.items);
          setRosterLoadFailed(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAvailableRoster([]);
          setRosterLoadFailed(true);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setRosterLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setSelectedVeteranIds((previous) => previous.filter((globalId) => availableRoster.some((item) => item.id === globalId)).slice(0, houseguestCount));
  }, [availableRoster, houseguestCount]);

  const filteredRoster = useMemo(() => {
    const token = draftSearch.trim().toLowerCase();
    if (!token) {
      return availableRoster;
    }
    return availableRoster.filter((item) => {
      return (
        item.name.toLowerCase().includes(token)
        || item.archetype.toLowerCase().includes(token)
        || item.occupation.toLowerCase().includes(token)
      );
    });
  }, [availableRoster, draftSearch]);

  const rookieSlots = Math.max(0, houseguestCount - selectedVeteranIds.length);

  const toggleVeteran = (globalId: number): void => {
    setSelectedVeteranIds((previous) => {
      if (previous.includes(globalId)) {
        return previous.filter((id) => id !== globalId);
      }
      if (previous.length >= houseguestCount) {
        return previous;
      }
      return [...previous, globalId];
    });
  };

  const submit = async (): Promise<void> => {
    const normalizedName = name.trim();
    if (normalizedName.length === 0) {
      setError("Season name cannot be empty.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const parsedSeed = seedInput.trim() === "" ? null : Number(seedInput);
      const seed = parsedSeed !== null && Number.isFinite(parsedSeed) ? parsedSeed : null;
      const response = await createSeason({
        name: normalizedName,
        houseguest_count: houseguestCount,
        config: {
          animation_enabled: true,
          llm_enabled: false,
          ...(seed !== null ? { seed } : {}),
          draft: selectedVeteranIds.map((global_houseguest_id) => ({ global_houseguest_id })),
          generate: { generate: true, count: rookieSlots },
        },
      });
      navigate(`/dashboard/${response.season.id}`);
    } catch (caughtError: unknown) {
      setError(caughtError instanceof Error ? caughtError.message : "Failed to create season.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-6xl items-center p-4">
      <div className="grid w-full gap-4 md:grid-cols-3">
        <section className="card-shell p-5">
          <h1 className="brand-heading mb-1 text-4xl">BB Sim Control Room</h1>
          <p className="panel-subtle mb-4">Draft veterans, auto-generate rookies, and launch a seeded universe.</p>
          <Link to="/universe" className="mb-4 inline-flex rounded border border-[var(--line)] px-3 py-1 text-xs text-[var(--text-muted)] hover:text-[var(--text-main)]">
            Open Universe Archive
          </Link>

          <div className="space-y-3">
            <label className="block space-y-1">
              <span className="text-sm text-[var(--text-muted)]">Season Name</span>
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                className="w-full rounded-md border border-[var(--line)] bg-[var(--bg-soft)] px-3 py-2"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-sm text-[var(--text-muted)]">Houseguest Count</span>
              <input
                type="number"
                min={8}
                max={20}
                value={houseguestCount}
                onChange={(event) => setHouseguestCount(parseBoundedInteger(event.target.value, 8, 20))}
                className="w-full rounded-md border border-[var(--line)] bg-[var(--bg-soft)] px-3 py-2"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-sm text-[var(--text-muted)]">Seed (optional, deterministic replay)</span>
              <input
                type="number"
                value={seedInput}
                onChange={(event) => setSeedInput(event.target.value)}
                placeholder="Auto-generate if blank"
                className="w-full rounded-md border border-[var(--line)] bg-[var(--bg-soft)] px-3 py-2"
              />
            </label>
            <div className="rounded-md border border-[var(--line)] bg-[rgba(24,29,41,0.5)] p-3 text-sm">
              <p>Total Slots: {houseguestCount}</p>
              <p>Drafted Veterans: {selectedVeteranIds.length}</p>
              <p>Rookie Slots (auto-generated): {rookieSlots}</p>
            </div>
            <button
              type="button"
              disabled={loading}
              onClick={() => void submit()}
              className="w-full rounded-md border border-[var(--accent-gold)] bg-[rgba(243,181,67,0.12)] px-3 py-2 font-semibold text-[var(--accent-gold)] disabled:opacity-50"
            >
              {loading ? "Creating..." : "Launch Season"}
            </button>
            {error !== null && (
              <p className="rounded-md border border-[var(--accent-rose)] bg-[rgba(242,95,92,0.1)] px-2 py-2 text-xs text-[var(--accent-rose)]">
                {error}
              </p>
            )}
            {(recentLoadFailed || rosterLoadFailed) && (
              <p className="rounded-md border border-[var(--line)] bg-[rgba(35,42,56,0.6)] px-2 py-2 text-xs text-[var(--text-muted)]">
                Some setup data could not be loaded. You can still launch a season.
              </p>
            )}
          </div>
        </section>

        <section className="card-shell p-5">
          <h2 className="panel-title mb-2">Draft Veterans</h2>
          <input
            value={draftSearch}
            onChange={(event) => setDraftSearch(event.target.value)}
            placeholder="Search name, archetype, occupation..."
            className="mb-3 w-full rounded-md border border-[var(--line)] bg-[var(--bg-soft)] px-3 py-2 text-sm"
          />
          <div className="soft-scrollbar max-h-[420px] space-y-2 overflow-y-auto pr-1">
            {rosterLoading ? (
              <LoadingState label="Loading roster..." />
            ) : (
              <>
                {filteredRoster.map((houseguest) => {
                  const selected = selectedVeteranIds.includes(houseguest.id);
                  const selectable = selected || selectedVeteranIds.length < houseguestCount;
                  return (
                    <label
                      key={houseguest.id}
                      className={`flex cursor-pointer items-start justify-between rounded-lg border p-3 ${
                        selected
                          ? "border-[var(--accent-gold)] bg-[rgba(243,181,67,0.1)]"
                          : "border-[var(--line)] bg-[rgba(24,29,41,0.6)]"
                      }`}
                    >
                      <div>
                        <p className="font-semibold">{houseguest.name}</p>
                        <p className="panel-subtle">
                          Age {houseguest.current_age} | {houseguest.archetype}
                        </p>
                        <p className="panel-subtle">
                          Seasons: {houseguest.seasons_played} | Best Finish: {houseguest.best_finish ?? "N/A"}
                        </p>
                      </div>
                      <input
                        type="checkbox"
                        checked={selected}
                        disabled={!selectable}
                        onChange={() => toggleVeteran(houseguest.id)}
                      />
                    </label>
                  );
                })}
                {filteredRoster.length === 0 && <p className="panel-subtle">No available veterans match your filters.</p>}
              </>
            )}
          </div>
        </section>

        <section className="card-shell p-5">
          <h2 className="panel-title mb-2">Recent Seasons</h2>
          <div className="soft-scrollbar max-h-[420px] space-y-2 overflow-y-auto pr-1">
            {recentLoading ? (
              <LoadingState label="Loading seasons..." />
            ) : (
              <>
                {recentSeasons.map((season) => (
                  <button
                    key={season.id}
                    type="button"
                    onClick={() => navigate(`/dashboard/${season.id}`)}
                    className="w-full rounded-lg border border-[var(--line)] bg-[rgba(24,29,41,0.6)] p-3 text-left hover:border-[var(--accent-cyan)]"
                  >
                    <p className="font-semibold">{season.name}</p>
                    <p className="panel-subtle">
                      Week {season.current_week} | {season.status}
                    </p>
                  </button>
                ))}
                {recentSeasons.length === 0 && <p className="panel-subtle">No seasons yet. Start one now.</p>}
              </>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
