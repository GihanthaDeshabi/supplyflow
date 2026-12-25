"use client";

import { Input, Select } from "@/components/ui/form";
import { daysAgo } from "@/lib/format";
import { useFilters } from "@/lib/hooks";

const PRESETS: Record<string, string> = { "7": "Last 7 days", "30": "Last 30 days", "90": "Last 90 days", "180": "Last 180 days" };

/** The period is kept in the URL and always ends up as two calendar days. */
export function useDateRange(defaultDays: string) {
  const filters = useFilters({ period: defaultDays, from: "", to: "" });
  const { period, from, to } = filters.values;
  const custom = period === "custom" && Boolean(from && to) && from <= to;
  const days = PRESETS[period] ? Number(period) : Number(defaultDays);
  return {
    period,
    range: custom ? { date_from: from, date_to: to } : { date_from: daysAgo(days - 1), date_to: daysAgo(0) },
    label: custom ? "in this period" : `last ${days} days`,
    set: filters.set,
  };
}

export function DateRange({ value }: { value: ReturnType<typeof useDateRange> }) {
  const { period, range, set } = value;
  return (
    <div className="flex flex-wrap gap-2">
      {period === "custom" && (
        <>
          <Input type="date" aria-label="From" className="w-36" value={range.date_from} max={range.date_to} onChange={(e) => e.target.value && set({ from: e.target.value })} />
          <Input type="date" aria-label="To" className="w-36" value={range.date_to} min={range.date_from} max={daysAgo(0)} onChange={(e) => e.target.value && set({ to: e.target.value })} />
        </>
      )}
      <Select
        aria-label="Period"
        className="w-40"
        value={period}
        onChange={(e) =>
          set(e.target.value === "custom" ? { period: "custom", from: range.date_from, to: range.date_to } : { period: e.target.value, from: "", to: "" })
        }
      >
        {Object.entries(PRESETS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        <option value="custom">Custom dates</option>
      </Select>
    </div>
  );
}
