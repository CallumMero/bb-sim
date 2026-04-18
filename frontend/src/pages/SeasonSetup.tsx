import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { CinematicBackdrop } from "../components/layout/CinematicBackdrop";
import { createSeason, listSeasons } from "../services/api";
import type { SeasonMeta } from "../types/simulation";

const MIN_HOUSEGUESTS = 12;
const MAX_HOUSEGUESTS = 18;
const DEFAULT_HOUSEGUEST_COUNT = 14;

const FIRST_NAMES = [
  "Alex",
  "Jordan",
  "Taylor",
  "Riley",
  "Parker",
  "Quinn",
  "Morgan",
  "Avery",
  "Logan",
  "Casey",
  "Dakota",
  "Harper",
  "Skyler",
  "Emerson",
  "Finley",
  "Reese",
  "Sydney",
  "Cameron",
];

const LAST_NAMES = [
  "Brooks",
  "Monroe",
  "Hayes",
  "Walker",
  "Pierce",
  "Coleman",
  "Rivers",
  "Frost",
  "Bennett",
  "Morgan",
  "Lane",
  "Knight",
  "Hart",
  "Stone",
  "Cross",
  "Wren",
  "Powers",
  "Quill",
];

function clampHouseguestCount(rawValue: string): number {
  const parsed = Number(rawValue);
  if (!Number.isFinite(parsed)) {
    return MIN_HOUSEGUESTS;
  }
  return Math.max(MIN_HOUSEGUESTS, Math.min(MAX_HOUSEGUESTS, Math.trunc(parsed)));
}

function suggestedNameForIndex(index: number): string {
  const first = FIRST_NAMES[index % FIRST_NAMES.length];
  const last = LAST_NAMES[Math.floor(index / FIRST_NAMES.length) % LAST_NAMES.length];
  return `${first} ${last}`;
}

function buildDefaultProfileNames(count: number): string[] {
  return Array.from({ length: count }, (_, index) => suggestedNameForIndex(index));
}

export function SeasonSetupPage() {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [allSeasons, setAllSeasons] = useState<SeasonMeta[]>([]);
  const [houseguestCount, setHouseguestCount] = useState(DEFAULT_HOUSEGUEST_COUNT);
  const [houseguestNames, setHouseguestNames] = useState<string[]>(buildDefaultProfileNames(DEFAULT_HOUSEGUEST_COUNT));
  const [showTwistPanel, setShowTwistPanel] = useState(false);
  const [twistChoice, setTwistChoice] = useState("none");

  useEffect(() => {
    let cancelled = false;
    void listSeasons()
      .then((seasons) => {
        if (!cancelled) {
          setAllSeasons(seasons);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAllSeasons([]);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setHouseguestNames((current) => {
      if (current.length === houseguestCount) {
        return current;
      }
      if (current.length > houseguestCount) {
        return current.slice(0, houseguestCount);
      }
      const next = [...current];
      while (next.length < houseguestCount) {
        next.push(suggestedNameForIndex(next.length));
      }
      return next;
    });
  }, [houseguestCount]);

  const nextSeasonNumber = useMemo(() => {
    if (allSeasons.length === 0) {
      return 1;
    }
    return Math.max(...allSeasons.map((season) => season.id)) + 1;
  }, [allSeasons]);

  const submit = async (): Promise<void> => {
    setLoading(true);
    setError(null);
    try {
      const cleanedNames = houseguestNames.map((name, index) => {
        const trimmed = name.trim();
        return trimmed.length > 0 ? trimmed : `Houseguest ${index + 1}`;
      });
      const response = await createSeason({
        name: `Big Brother Season ${nextSeasonNumber}`,
        houseguest_count: houseguestCount,
        config: {
          animation_enabled: true,
          llm_enabled: false,
          draft: [],
          generate: { generate: true, count: houseguestCount },
          custom_rookie_names: cleanedNames,
          twist_schedule: [],
          twists_choice: twistChoice,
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
    <main className="relative isolate flex min-h-screen items-center justify-center overflow-hidden px-4 py-8">
      <CinematicBackdrop />
      <section className="w-full max-w-6xl rounded-3xl border border-[var(--line)] bg-[rgba(15,19,29,0.62)] p-6 backdrop-blur-md">
        <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="brand-heading text-5xl">BIG BROTHER SEASON {nextSeasonNumber}</h1>
            <p className="panel-subtle">Set your cast, edit names, and begin a brand-new season.</p>
          </div>
          <Link
            to="/menu"
            className="rounded-md border border-[var(--line)] px-3 py-2 text-xs tracking-[0.16em] text-[var(--text-muted)] hover:text-[var(--text-main)]"
          >
            MAIN MENU
          </Link>
        </header>

        <section className="mb-4 rounded-xl border border-[var(--line)] bg-[rgba(24,29,41,0.66)] p-4">
          <div className="grid gap-3 md:grid-cols-[1fr_auto] md:items-end">
            <label className="block space-y-1">
              <span className="text-sm text-[var(--text-muted)]">Houseguest Count ({MIN_HOUSEGUESTS}-{MAX_HOUSEGUESTS})</span>
              <input
                type="number"
                min={MIN_HOUSEGUESTS}
                max={MAX_HOUSEGUESTS}
                value={houseguestCount}
                onChange={(event) => setHouseguestCount(clampHouseguestCount(event.target.value))}
                className="w-full rounded-md border border-[var(--line)] bg-[var(--bg-soft)] px-3 py-2"
              />
            </label>

            <button
              type="button"
              onClick={() => setShowTwistPanel((current) => !current)}
              className="rounded-md border border-[var(--line)] px-3 py-2 text-sm text-[var(--text-main)] transition hover:border-[var(--accent-gold)]"
            >
              Twists? {showTwistPanel ? "▲" : "▼"}
            </button>
          </div>

          {showTwistPanel && (
            <div className="mt-3 rounded-md border border-[var(--line)] bg-[rgba(15,19,29,0.56)] p-3">
              <label className="block space-y-1">
                <span className="text-sm text-[var(--text-muted)]">Twist Selection</span>
                <select
                  value={twistChoice}
                  onChange={(event) => setTwistChoice(event.target.value)}
                  className="w-full rounded-md border border-[var(--line)] bg-[var(--bg-soft)] px-3 py-2 text-sm"
                >
                  <option value="none">No Twists (current build)</option>
                </select>
              </label>
              <p className="panel-subtle mt-2">Twist configuration is intentionally disabled during the current cleanup baseline.</p>
            </div>
          )}
        </section>

        <section className="rounded-xl border border-[var(--line)] bg-[rgba(24,29,41,0.66)] p-4">
          <h2 className="panel-title mb-3">Houseguest Profiles (Names Editable)</h2>
          <div className="soft-scrollbar grid max-h-[420px] gap-3 overflow-y-auto pr-1 sm:grid-cols-2 lg:grid-cols-3">
            {houseguestNames.map((houseguestName, index) => (
              <label
                key={index}
                className="rounded-lg border border-[var(--line)] bg-[rgba(15,19,29,0.58)] p-3"
              >
                <span className="mb-1 block text-xs tracking-[0.08em] text-[var(--text-muted)]">
                  HOUSEGUEST {index + 1}
                </span>
                <input
                  value={houseguestName}
                  onChange={(event) =>
                    setHouseguestNames((current) => {
                      const next = [...current];
                      next[index] = event.target.value;
                      return next;
                    })}
                  className="w-full rounded-md border border-[var(--line)] bg-[var(--bg-soft)] px-2 py-1 text-sm"
                />
                <p className="mt-2 text-xs text-[var(--text-muted)]">Attributes are generated automatically.</p>
              </label>
            ))}
          </div>

          <button
            type="button"
            disabled={loading}
            onClick={() => void submit()}
            className="mt-4 w-full rounded-md border border-[var(--accent-gold)] bg-[rgba(243,181,67,0.12)] px-3 py-3 text-lg font-semibold text-[var(--accent-gold)] disabled:opacity-50"
          >
            {loading ? "Creating Season..." : `Begin Big Brother Season ${nextSeasonNumber}`}
          </button>

          {error !== null && (
            <p className="mt-3 rounded-md border border-[var(--accent-rose)] bg-[rgba(242,95,92,0.1)] px-2 py-2 text-sm text-[var(--accent-rose)]">
              {error}
            </p>
          )}
        </section>
      </section>
    </main>
  );
}
