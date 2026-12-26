import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { CinematicBackdrop } from "../components/layout/CinematicBackdrop";
import { LoadingState } from "../components/system/LoadingState";
import { listSeasons } from "../services/api";
import type { SeasonMeta } from "../types/simulation";

export function LoadActiveSeasonPage() {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [seasons, setSeasons] = useState<SeasonMeta[]>([]);

  useEffect(() => {
    let cancelled = false;
    void listSeasons()
      .then((payload) => {
        if (cancelled) {
          return;
        }
        setSeasons(payload);
        setError(null);
      })
      .catch((caughtError: unknown) => {
        if (cancelled) {
          return;
        }
        setSeasons([]);
        setError(caughtError instanceof Error ? caughtError.message : "Failed to load season list.");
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

  const activePlayableSeasons = useMemo(() => seasons.filter((season) => season.status === "active"), [seasons]);

  return (
    <main className="relative isolate flex min-h-screen items-center justify-center overflow-hidden px-4 py-8">
      <CinematicBackdrop />
      <section className="w-full max-w-4xl rounded-3xl border border-[var(--line)] bg-[rgba(15,19,29,0.6)] p-6 backdrop-blur-md">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h1 className="brand-heading text-5xl">Load Active Season</h1>
            <p className="panel-subtle">Resume your current in-progress Big Brother playthroughs.</p>
          </div>
          <Link
            to="/menu"
            className="rounded-md border border-[var(--line)] px-3 py-1 text-xs tracking-[0.16em] text-[var(--text-muted)] hover:text-[var(--text-main)]"
          >
            MAIN MENU
          </Link>
        </div>

        {loading ? (
          <LoadingState label="Loading your active seasons..." />
        ) : (
          <div className="space-y-3">
            {error !== null && (
              <p className="rounded-md border border-[var(--accent-rose)] bg-[rgba(242,95,92,0.08)] px-3 py-2 text-sm text-[var(--accent-rose)]">
                {error}
              </p>
            )}
            {activePlayableSeasons.length === 0 ? (
              <p className="rounded-md border border-[var(--line)] bg-[rgba(24,29,41,0.58)] px-3 py-3 text-sm text-[var(--text-muted)]">
                No Currently Active Seasons
              </p>
            ) : (
              activePlayableSeasons.map((season) => (
                <button
                  key={season.id}
                  type="button"
                  onClick={() => navigate(`/dashboard/${season.id}`)}
                  className="w-full rounded-lg border border-[var(--line)] bg-[rgba(24,29,41,0.66)] p-4 text-left transition hover:border-[var(--accent-cyan)]"
                >
                  <p className="text-lg font-semibold">{season.name}</p>
                  <p className="panel-subtle">
                    {season.current_week > 0 ? `Week ${season.current_week}` : "Not started yet"} | {season.houseguest_count} houseguests
                  </p>
                </button>
              ))
            )}
          </div>
        )}
      </section>
    </main>
  );
}
