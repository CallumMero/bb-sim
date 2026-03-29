import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

interface CompWinsDatum {
  name: string;
  wins: number;
}

interface CompWinsMiniChartProps {
  data: CompWinsDatum[];
  barColor?: string;
  hideXAxis?: boolean;
}

export function CompWinsMiniChart({ data, barColor = "#2ec4b6", hideXAxis = true }: CompWinsMiniChartProps) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data}>
        <CartesianGrid stroke="#33415a" strokeDasharray="3 3" />
        <XAxis dataKey="name" hide={hideXAxis} />
        <YAxis />
        <Tooltip />
        <Bar dataKey="wins" fill={barColor} />
      </BarChart>
    </ResponsiveContainer>
  );
}
