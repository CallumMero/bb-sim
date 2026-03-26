import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

interface ChartDatum {
  name?: string;
  metric?: string;
  wins?: number;
  value?: number;
}

interface SeasonStatsChartsProps {
  compWinsData: ChartDatum[];
  relationshipTrend: ChartDatum[];
}

export function SeasonStatsCharts({ compWinsData, relationshipTrend }: SeasonStatsChartsProps) {
  return (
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
  );
}
