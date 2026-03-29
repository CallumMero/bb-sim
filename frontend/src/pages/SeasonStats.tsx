import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { LoadingState } from "../components/system/LoadingState";
import { getCompetitions, getRelationships, getSeasonState } from "../services/api";
import type { Competition, Relationship, SeasonStateResponse } from "../types/simulation";

const SeasonStatsCharts = lazy(() =>
  import("../components/stats/SeasonStatsCharts").then((module) => ({ default: module.SeasonStatsCharts })),
);

export function SeasonStatsPage() {
  const params = useParams();
  const seasonId = Number(params.seasonId ?? 0);
  const [seasonState, setSeasonState] = useState<SeasonStateResponse | null>(null);
  const [competitions, setCompetitions] = useState<Competition[]>([]);
  const [relationships, setRelationships] = useState<Relationship[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const loadRequestRef = useRef(0);

  const loadStats = useCallback(async (targetSeasonId: number): Promise<void> => {
    const requestId = ++loadRequestRef.current;
    setLoading(true);
    setError(null);
    try {
      const [state, comps, rels] = await Promise.all([
        getSeasonState(targetSeasonId),
        getCompetitions(targetSeasonId),
        getRelationships(targetSeasonId),
      ]);
      if (requestId !== loadRequestRef.current) {
        return;
      }
      setSeasonState(state);
      setCompetitions(comps);
      setRelationships(rels);
    } catch (caughtError: unknown) {
      if (requestId !== loadRequestRef.current) {
        return;
      }
      setSeasonState(null);
      setCompetitions([]);
      setRelationships([]);
      setError(caughtError instanceof Error ? caughtError.message : "Failed to load season stats.");
    } finally {
      if (requestId === loadRequestRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    if (!Number.isFinite(seasonId) || seasonId <= 0) {
      setSeasonState(null);
      setCompetitions([]);
      setRelationships([]);
      setError("Invalid season id.");
      setLoading(false);
      return;
    }
    void loadStats(seasonId);
  }, [loadStats, seasonId]);

  const compWinsData = useMemo(() => {
    if (seasonState === null) {
      return [];
    }
    const tally = new Map<number, number>();
    for (const competition of competitions) {
      if (competition.winner_id !== null) {
        tally.set(competition.winner_id, (tally.get(competition.winner_id) ?? 0) + 1);
      }
    }
    return seasonState.houseguests.map((houseguest) => ({
      name: houseguest.name,
      wins: tally.get(houseguest.id) ?? 0,
    }));
  }, [competitions, seasonState]);

  const relationshipTrend = useMemo(() => {
    if (relationships.length === 0) {
      return [];
    }
    const averageTrust =
      relationships.reduce((total, relationship) => total + relationship.trust, 0) / relationships.length;
    const averagePersonal =
      relationships.reduce((total, relationship) => total + relationship.personal_affinity, 0) / relationships.length;
    const averageStrategic =
      relationships.reduce((total, relationship) => total + relationship.strategic_assessment, 0) /
      relationships.length;
    return [
      { metric: "Personal", value: averagePersonal },
      { metric: "Strategic", value: averageStrategic },
      { metric: "Trust", value: averageTrust },
    ];
  }, [relationships]);

  return (
    <div className="mx-auto w-full max-w-6xl p-4">
      <div className="mb-3 flex items-center justify-between">
        <h1 className="brand-heading text-4xl">Season Stats</h1>
        <Link
          to={`/dashboard/${seasonId}`}
          className="rounded border border-[var(--line)] px-3 py-1 text-sm text-[var(--text-muted)]"
        >
          Back to Dashboard
        </Link>
      </div>
      {error !== null && (
        <section className="card-shell p-3">
          <p className="text-sm text-[var(--accent-rose)]">{error}</p>
        </section>
      )}
      {loading ? (
        <section className="card-shell p-3">
          <LoadingState label="Loading season stats..." />
        </section>
      ) : error !== null ? null : seasonState === null ? (
        <section className="card-shell p-3">
          <p className="panel-subtle">No stats data available for this season.</p>
        </section>
      ) : (
        <Suspense
          fallback={(
            <section className="card-shell p-3">
              <LoadingState label="Loading charts..." />
            </section>
          )}
        >
          <SeasonStatsCharts compWinsData={compWinsData} relationshipTrend={relationshipTrend} />
        </Suspense>
      )}
    </div>
  );
}
