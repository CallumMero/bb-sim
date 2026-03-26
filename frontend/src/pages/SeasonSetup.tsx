import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { LoadingState } from "../components/system/LoadingState";
import { createSeason, listSeasons } from "../services/api";
import type { SeasonMeta } from "../types/simulation";

export function SeasonSetupPage() {
  const navigate = useNavigate();
  const [name, setName] = useState("Big Brother Season");
  const [houseguestCount, setHouseguestCount] = useState(14);
  const [loading, setLoading] = useState(false);
  const [recentSeasons, setRecentSeasons] = useState<SeasonMeta[]>([]);
  const [recentLoading, setRecentLoading] = useState(false);

  useEffect(() => {
    setRecentLoading(true);
    void listSeasons()
      .then(setRecentSeasons)
      .catch(() => setRecentSeasons([]))
      .finally(() => setRecentLoading(false));
  }, []);

  const submit = async (): Promise<void> => {
    setLoading(true);
    try {
      const response = await createSeason({
        name,
        houseguest_count: houseguestCount,
        config: { animation_enabled: true, llm_enabled: false },
      });
      navigate(`/dashboard/${response.season.id}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto flex min-h-screen w-full max-w-5xl items-center p-4">
      <div className="grid w-full gap-4 md:grid-cols-2">
        <section className="card-shell p-5">
          <h1 className="brand-heading mb-1 text-4xl">BB Sim Control Room</h1>
          <p className="panel-subtle mb-4">Create a season mix, then jump straight into live observation.</p>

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
                onChange={(event) => setHouseguestCount(Number(event.target.value))}
                className="w-full rounded-md border border-[var(--line)] bg-[var(--bg-soft)] px-3 py-2"
              />
            </label>
            <button
              type="button"
              disabled={loading}
              onClick={() => void submit()}
              className="w-full rounded-md border border-[var(--accent-gold)] bg-[rgba(243,181,67,0.12)] px-3 py-2 font-semibold text-[var(--accent-gold)] disabled:opacity-50"
            >
              {loading ? "Creating..." : "Launch Season"}
            </button>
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
