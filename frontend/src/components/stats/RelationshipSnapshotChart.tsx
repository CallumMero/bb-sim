import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

interface RelationshipDatum {
  label: string;
  value: number;
}

interface RelationshipSnapshotChartProps {
  data: RelationshipDatum[];
}

export function RelationshipSnapshotChart({ data }: RelationshipSnapshotChartProps) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={data}>
        <CartesianGrid stroke="#33415a" strokeDasharray="3 3" />
        <XAxis dataKey="label" />
        <YAxis />
        <Tooltip />
        <Line dataKey="value" stroke="#2ec4b6" strokeWidth={3} />
      </LineChart>
    </ResponsiveContainer>
  );
}
