import { Area, AreaChart, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { day, money, month } from "./lib";

const axis = { tickLine: false, axisLine: false, tick: { fontSize: 11, fill: "#6b6485" } } as const;
const grid = <CartesianGrid stroke="#eeebf8" vertical={false} />;
const tip = <Tooltip formatter={(v: any) => Array.isArray(v) ? `${money(v[0])} to ${money(v[1])}` : money(Number(v))} labelFormatter={(l: any) => String(l).length > 7 ? day(String(l)) : month(String(l))} contentStyle={{ borderRadius: 12, border: "1px solid #e9e5f7", fontSize: 12 }} />;
const rupeeAxis = <YAxis {...axis} width={58} tickFormatter={(v) => money(v, true)} />;

export function ForecastChart({ data, height = 280, range = true }: { data: any[]; height?: number; range?: boolean }) {
  const rows = data.map((r) => ({ date: r.date, balance: r.balance, range: r.low != null ? [r.low, r.high] : undefined }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={rows}>
        {grid}<XAxis dataKey="date" {...axis} tickFormatter={day} minTickGap={28} />{rupeeAxis}{tip}
        {range && <Area dataKey="range" name="Scenario range" stroke="none" fill="#6a45e8" fillOpacity={0.13} />}
        <Line dataKey="balance" name="Projected balance" stroke="#6a45e8" strokeWidth={3} dot={false} />
        <ReferenceLine y={0} stroke="#e11d48" strokeDasharray="5 4" />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export const CompareChart = ({ base, sim }: { base: any[]; sim: any[] }) => (
  <ResponsiveContainer width="100%" height={300}>
    <ComposedChart data={base.map((r, i) => ({ date: r.date, original: r.balance, simulated: sim[i].balance }))}>
      {grid}<XAxis dataKey="date" {...axis} tickFormatter={day} minTickGap={28} />{rupeeAxis}{tip}<Legend />
      <Line dataKey="original" name="Original" stroke="#9c93bd" strokeWidth={2} strokeDasharray="6 4" dot={false} />
      <Line dataKey="simulated" name="Simulated" stroke="#6a45e8" strokeWidth={3} dot={false} />
      <ReferenceLine y={0} stroke="#e11d48" strokeDasharray="3 3" />
    </ComposedChart>
  </ResponsiveContainer>
);

export const TrendChart = ({ data }: { data: any[] }) => (
  <ResponsiveContainer width="100%" height={250}>
    <BarChart data={data} barGap={3}>
      {grid}<XAxis dataKey="month" {...axis} tickFormatter={month} />{rupeeAxis}{tip}<Legend />
      <Bar dataKey="income" name="Income" fill="#5b8def" radius={[6, 6, 0, 0]} />
      <Bar dataKey="expense" name="Expenses" fill="#b79cf5" radius={[6, 6, 0, 0]} />
    </BarChart>
  </ResponsiveContainer>
);

export const HistoryChart = ({ data }: { data: any[] }) => (
  <ResponsiveContainer width="100%" height={250}>
    <AreaChart data={data}>
      {grid}<XAxis dataKey="date" {...axis} tickFormatter={day} minTickGap={28} />{rupeeAxis}{tip}
      <Area dataKey="balance" name="Cash balance" stroke="#5b8def" strokeWidth={2.5} fill="#5b8def" fillOpacity={0.14} />
    </AreaChart>
  </ResponsiveContainer>
);

export function CategoryBars({ items }: { items: { category: string; amount: number }[] }) {
  const total = items.reduce((s, i) => s + i.amount, 0);
  return (
    <ul className="space-y-3">
      {items.map((i) => (
        <li key={i.category}>
          <div className="flex justify-between text-sm"><span className="font-semibold">{i.category}</span><span className="num">{money(i.amount)} <span className="text-mute">· {Math.round((100 * i.amount) / total)}%</span></span></div>
          <div className="mt-1 h-2 rounded-full bg-lav"><div className="h-2 rounded-full bg-gradient-to-r from-brand to-sky-400" style={{ width: `${(100 * i.amount) / items[0].amount}%` }} /></div>
        </li>
      ))}
    </ul>
  );
}
