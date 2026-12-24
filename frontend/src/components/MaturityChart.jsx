import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { money, monthName, shortMoney } from "../utils/format.js";

const receipts = (n) => `${n} ${n === 1 ? "receipt" : "receipts"}`;

function Tip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-md border border-line bg-white px-3 py-2 text-sm shadow-md">
      <p className="text-muted">{monthName(p.month, true)}</p>
      <p className="font-semibold">{money(p.amount)}</p>
      <p>{receipts(p.count)}</p>
    </div>
  );
}

export default function MaturityChart({ points }) {
  const [table, setTable] = useState(false);
  const data = points.map((p) => ({ ...p, value: Number(p.amount) }));
  if (!points.some((p) => p.count)) return <p className="py-16 text-center text-sm text-muted">Nothing matures in the next 12 months.</p>;
  return (
    <>
      {table ? (
        <table className="w-full text-sm">
          <thead className="text-left text-muted"><tr><th scope="col" className="py-1.5 font-medium">Month</th><th scope="col" className="text-right font-medium">Receipts</th><th scope="col" className="text-right font-medium">Value</th></tr></thead>
          <tbody className="divide-y divide-line tabular-nums">
            {points.map((p) => <tr key={p.month}><td className="py-1.5">{monthName(p.month, true)}</td><td className="text-right">{p.count}</td><td className="text-right">{money(p.amount)}</td></tr>)}
          </tbody>
        </table>
      ) : (
        <div className="h-64" role="img" aria-label="Bar chart of deposit value maturing in each of the next 12 months. Use Show as table for the figures.">
          <ResponsiveContainer>
            <BarChart data={data} margin={{ top: 8, right: 0, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke="#e8edf4" />
              <XAxis dataKey="month" tickFormatter={(m) => monthName(m)} tickLine={false} axisLine={{ stroke: "#c3cedc" }} tick={{ fill: "#56657b", fontSize: 12 }} interval="preserveStartEnd" />
              <YAxis tickFormatter={shortMoney} width={64} tickLine={false} axisLine={false} tick={{ fill: "#56657b", fontSize: 12 }} />
              <Tooltip content={<Tip />} cursor={{ fill: "#eef3f9" }} />
              <Bar dataKey="value" fill="#257de0" radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      <button type="button" onClick={() => setTable(!table)} className="mt-3 text-sm font-semibold text-brand">{table ? "Show as chart" : "Show as table"}</button>
    </>
  );
}
