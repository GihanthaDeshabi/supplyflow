"use client";

import { Table2 } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "@/components/ui/button";
import { compactMoney, count, day, money } from "@/lib/format";
import type { MovementDay, SalesReport } from "@/lib/types";

const tick = { fill: "var(--ink-2)", fontSize: 12 };

function Tip({ title, rows }: { title: string; rows: { color?: string; label: string; value: string }[] }) {
  return (
    <div className="rounded-md border bg-surface px-3 py-2 text-xs shadow-lg">
      <p className="mb-1 font-medium">{title}</p>
      {rows.map((r) => (
        <p key={r.label} className="flex items-center gap-2">
          {r.color && <span className="size-2 rounded-full" style={{ background: r.color }} />}
          <span className="text-ink-2">{r.label}</span>
          <span className="nums ml-auto pl-4 font-medium">{r.value}</span>
        </p>
      ))}
    </div>
  );
}

/** A chart with a table of the same numbers one click away. */
export function ChartWithTable({ label, head, rows, children }: { label: string; head: string[]; rows: ReactNode[][]; children: ReactNode }) {
  const [table, setTable] = useState(false);
  return (
    <div>
      {table ? (
        <div className="max-h-64 overflow-y-auto" tabIndex={0} role="region" aria-label={label}>
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-surface text-left text-xs text-ink-2">
              <tr>{head.map((h, i) => <th key={h} className={i ? "py-1.5 text-right font-medium" : "py-1.5 font-medium"}>{h}</th>)}</tr>
            </thead>
            <tbody className="nums">
              {rows.map((row, r) => (
                <tr key={r} className="border-t">
                  {row.map((cell, i) => <td key={i} className={i ? "py-1.5 text-right" : "py-1.5"}>{cell}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div role="img" aria-label={label} className="h-64">{children}</div>
      )}
      <Button variant="ghost" size="sm" className="-ml-3 mt-1" onClick={() => setTable(!table)} aria-pressed={table}>
        <Table2 />
        {table ? "Show chart" : "Show as table"}
      </Button>
    </div>
  );
}

/** Over long periods daily points are only noise, so days are summed into weeks. */
function bucket<T extends { day: string }>(rows: T[], add: (a: T, b: T) => T): { rows: T[]; weekly: boolean } {
  if (rows.length <= 62) return { rows, weekly: false };
  const weeks: T[] = [];
  // Count back from the end so that the newest bucket is always a full week.
  for (let end = rows.length; end > 0; end -= 7) {
    const slice = rows.slice(Math.max(0, end - 7), end);
    weeks.unshift({ ...slice.reduce(add), day: slice[0]!.day });
  }
  return { rows: weeks, weekly: true };
}

export function RevenueChart({ data }: { data: SalesReport["revenue_by_date"] }) {
  const { rows, weekly } = bucket(
    data.map((d) => ({ day: d.day, orders: d.orders, revenue: Number(d.revenue) })),
    (a, b) => ({ day: a.day, orders: a.orders + b.orders, revenue: a.revenue + b.revenue }),
  );
  const title = (d: string) => (weekly ? `Week from ${day(d)}` : day(d));
  return (
    <ChartWithTable
      label={`Revenue per ${weekly ? "week" : "day"}`}
      head={[weekly ? "Week from" : "Day", "Orders", "Revenue"]}
      rows={[...rows].reverse().map((r) => [day(r.day), count(r.orders), money(r.revenue)])}
    >
      <ResponsiveContainer>
        <AreaChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis dataKey="day" tickFormatter={day} tick={tick} tickLine={false} axisLine={{ stroke: "var(--line-strong)" }} minTickGap={40} />
          <YAxis tickFormatter={(v: number) => `$${v >= 1000 ? `${v / 1000}K` : v}`} tick={tick} tickLine={false} axisLine={false} width={52} />
          <Tooltip
            cursor={{ stroke: "var(--ink-2)", strokeWidth: 1 }}
            content={({ active, payload }) => {
              const row = active ? (payload?.[0]?.payload as (typeof rows)[number] | undefined) : undefined;
              return row ? <Tip title={title(row.day)} rows={[{ label: "Revenue", value: money(row.revenue) }, { label: "Orders", value: count(row.orders) }]} /> : null;
            }}
          />
          <Area type="linear" dataKey="revenue" stroke="var(--series-1)" strokeWidth={2} fill="var(--series-1)" fillOpacity={0.1} activeDot={{ r: 5, stroke: "var(--surface)", strokeWidth: 2 }} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </ChartWithTable>
  );
}

const FLOWS = [
  { key: "received", label: "Received", color: "var(--series-1)" },
  { key: "shipped", label: "Shipped", color: "var(--series-2)" },
] as const;

export function MovementChart({ data }: { data: MovementDay[] }) {
  const { rows, weekly } = bucket(data, (a, b) => ({
    day: a.day,
    received: a.received + b.received,
    shipped: a.shipped + b.shipped,
    adjusted: a.adjusted + b.adjusted,
  }));
  return (
    <>
      <ul className="mb-2 flex gap-4 text-xs text-ink-2">
        {FLOWS.map((f) => (
          <li key={f.key} className="flex items-center gap-1.5">
            <span className="size-2.5 rounded-sm" style={{ background: f.color }} />
            {f.label}
          </li>
        ))}
      </ul>
      <ChartWithTable
        label={`Units received and shipped per ${weekly ? "week" : "day"}`}
        head={[weekly ? "Week from" : "Day", "Received", "Shipped", "Adjusted"]}
        rows={[...rows].reverse().map((r) => [day(r.day), count(r.received), count(r.shipped), count(r.adjusted)])}
      >
        <ResponsiveContainer>
          <BarChart data={rows} barGap={2} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--grid)" />
            <XAxis dataKey="day" tickFormatter={day} tick={tick} tickLine={false} axisLine={false} minTickGap={40} />
            <YAxis tickFormatter={count} tick={tick} tickLine={false} axisLine={false} width={48} />
            <ReferenceLine y={0} stroke="var(--line-strong)" />
            <Tooltip
              cursor={{ fill: "var(--accent-soft)", opacity: 0.6 }}
              content={({ active, payload }) => {
                const row = active ? (payload?.[0]?.payload as MovementDay | undefined) : undefined;
                return row ? (
                  <Tip
                    title={weekly ? `Week from ${day(row.day)}` : day(row.day)}
                    rows={[...FLOWS.map((f) => ({ color: f.color, label: f.label, value: count(row[f.key]) })), { label: "Adjusted", value: count(row.adjusted) }]}
                  />
                ) : null;
              }}
            />
            {FLOWS.map((f) => <Bar key={f.key} dataKey={f.key} fill={f.color} maxBarSize={18} radius={[4, 4, 0, 0]} isAnimationActive={false} />)}
          </BarChart>
        </ResponsiveContainer>
      </ChartWithTable>
    </>
  );
}

/** Ranked horizontal bars with the value written beside each one. */
export function RankedBars({ rows, format = compactMoney }: { rows: { key: string; label: ReactNode; note: string; value: number }[]; format?: (n: number) => string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ol className="space-y-3.5">
      {rows.map((r) => (
        <li key={r.key}>
          <div className="flex items-baseline gap-3 text-sm">
            <span className="min-w-0 flex-1 truncate">{r.label}</span>
            <span className="text-xs text-ink-2">{r.note}</span>
            <span className="nums w-20 text-right font-medium">{format(r.value)}</span>
          </div>
          <div className="mt-1.5 h-2">
            <div className="h-full rounded-r bg-[var(--series-1)]" style={{ width: `${(r.value / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ol>
  );
}
