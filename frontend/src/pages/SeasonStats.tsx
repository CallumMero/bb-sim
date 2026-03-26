import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { getCompetitions, getRelationships, getSeasonState } from "../services/api";
import type { Competition, Relationship, SeasonStateResponse } from "../types/simulation";

export function SeasonStatsPage() {
  const params = useParams();
  const seasonId = Number(params.seasonId ?? 0);
  const [seasonState, setSeasonState] = useState<SeasonStateResponse | null>(null);
  const [competitions, setCompetitions] = useState<Competition[]>([]);
  const [relationships, setRelationships] = useState<Relationship[]>([]);

  useEffect(() => {
    if (!Number.isFinite(seasonId) || seasonId <= 0) {
      return;
    }
    void Promise.all([getSeasonState(seasonId), getCompetitions(seasonId), getRelationships(seasonId)]).then(
      ([state, comps, rels]) => {
        setSeasonState(state);
        setCompetitions(comps);
        setRelationships(rels);
      },
    );
  }, [seasonId]);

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
      <div className="grid gap-4 md:grid-cols-2">
        <section className="card-shell p-3">
          <h2 className="panel-title mb-2">Competition Wins</h2>
          <div className="h-[320px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={compWinsData}>
                <CartesianGrid stroke="#33415a" strokeDasharray="3 3" />
                <XAxis dataKey="name" hide />
                <YAxis />
                <Tooltip />
                <Bar dataKey="wins" fill="#f3b543" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="card-shell p-3">
          <h2 className="panel-title mb-2">Relationship Averages</h2>
          <div className="h-[320px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={relationshipTrend}>
                <CartesianGrid stroke="#33415a" strokeDasharray="3 3" />
                <XAxis dataKey="metric" />
                <YAxis />
                <Tooltip />
                <Line dataKey="value" stroke="#2ec4b6" strokeWidth={3} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>
    </div>
  );
}
