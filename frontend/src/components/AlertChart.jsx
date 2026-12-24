import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { date } from "../utils/format.js";

// One hue from light to dark, because severity is an order. Drawn from the bottom up.
const LEVELS = [["medium", "Medium", "#e9a05f"], ["high", "High", "#cf5a26"], ["critical", "Critical", "#8f1d1d"]];
const shortDay = (iso) => date(iso).replace(/ \d{4}$/, "");
const Swatch = ({ color }) => <span className="inline-block size-2.5 rounded-sm" style={{ background: color }} aria-hidden />;

function Tip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-md border border-line bg-white px-3 py-2 text-sm shadow-md">
      <p className="text-muted">{date(p.day)}</p>
      {LEVELS.toReversed().map(([key, name, color]) => <p key={key} className="flex items-center gap-2"><Swatch color={color} />{name}<span className="ml-auto pl-4 font-semibold tabular-nums">{p[key]}</span></p>)}
    </div>
  );
}

export default function AlertChart({ days }) {
  const [table, setTable] = useState(false);
  if (!days.some((d) => LEVELS.some(([key]) => d[key]))) return <p className="py-16 text-center text-sm text-muted">No alerts in this period.</p>;
  return (
    <>
      {table ? (
        <div className="max-h-72 overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-muted"><tr><th scope="col" className="py-1.5 font-medium">Day</th>{LEVELS.map(([key, name]) => <th key={key} scope="col" className="text-right font-medium">{name}</th>)}</tr></thead>
            <tbody className="divide-y divide-line tabular-nums">
              {days.map((d) => <tr key={d.day}><td className="py-1.5">{date(d.day)}</td>{LEVELS.map(([key]) => <td key={key} className="text-right">{d[key]}</td>)}</tr>)}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          <ul className="mb-2 flex gap-5 text-sm">{LEVELS.map(([key, name, color]) => <li key={key} className="flex items-center gap-2"><Swatch color={color} />{name}</li>)}</ul>
          <div className="h-64" role="img" aria-label="Stacked bar chart of medium, high and critical events on each day. Use Show as table for the figures.">
            <ResponsiveContainer>
              <BarChart data={days} margin={{ top: 8, right: 0, bottom: 0, left: 0 }}>
                <CartesianGrid vertical={false} stroke="#e8edf4" />
                <XAxis dataKey="day" tickFormatter={shortDay} tickLine={false} axisLine={{ stroke: "#c3cedc" }} tick={{ fill: "#56657b", fontSize: 12 }} interval="preserveStartEnd" minTickGap={16} />
                <YAxis allowDecimals={false} width={36} tickLine={false} axisLine={false} tick={{ fill: "#56657b", fontSize: 12 }} />
                <Tooltip content={<Tip />} cursor={{ fill: "#eef3f9" }} />
                {LEVELS.map(([key, , color]) => <Bar key={key} dataKey={key} stackId="alerts" fill={color} stroke="#fff" strokeWidth={days.length > 40 ? 0 : 1} maxBarSize={28} isAnimationActive={false} />)}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
      <button type="button" onClick={() => setTable(!table)} className="mt-3 text-sm font-semibold text-brand">{table ? "Show as chart" : "Show as table"}</button>
    </>
  );
}
