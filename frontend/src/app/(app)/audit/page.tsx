"use client";

import { ClipboardList } from "lucide-react";
import { DataTable } from "@/components/data-table";
import { Input, SearchBox, Select } from "@/components/ui/form";
import { Empty, PageHeader } from "@/components/ui/surface";
import { cn } from "@/lib/cn";
import { when } from "@/lib/format";
import { useFilters, useList } from "@/lib/hooks";
import type { AuditLog } from "@/lib/types";

const SOURCES = {
  orders: { label: "Orders", actions: ["order.created", "order.status_changed", "order.cancelled", "order.payment_changed"] },
  inventory: { label: "Products & stock", actions: ["product.created", "product.updated", "product.deactivated", "inventory.adjusted", "inventory.reorder_level"] },
  identity: { label: "Customers & access", actions: ["auth.login", "user.created", "user.updated", "customer.created", "customer.updated", "customer.deactivated"] },
} as const;
type Source = keyof typeof SOURCES;

const words = (action: string) => action.replace(/[._]/g, " ");

function detail(details: Record<string, unknown>): string {
  const { changes, ...rest } = details;
  const parts = Object.entries(rest)
    .filter(([k]) => k !== "from" && k !== "to") // already in the summary
    .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`);
  for (const [field, pair] of Object.entries((changes as Record<string, unknown[]>) ?? {})) parts.push(`${words(field)}: ${pair[0]} → ${pair[1]}`);
  return parts.join(" · ");
}

export default function AuditPage() {
  const { values, page, set } = useFilters({ source: "orders", search: "", action: "", date_from: "", date_to: "" });
  const source: Source = values.source in SOURCES ? (values.source as Source) : "orders";
  const { search, action, date_from, date_to } = values;
  const logs = useList<AuditLog>(`/audit/${source}`, { search, action, date_from, date_to, page, page_size: 20 });
  return (
    <>
      <PageHeader title="Audit logs" note="Each service keeps its own log and writes it in the same transaction as the change it describes." />
      <div className="rounded-lg border bg-surface">
        <div role="group" aria-label="Source" className="flex gap-5 overflow-x-auto border-b px-5">
          {(Object.keys(SOURCES) as Source[]).map((s) => (
            <button key={s} type="button" aria-pressed={source === s} onClick={() => set({ source: s, action: "" })} className={cn("-mb-px h-11 whitespace-nowrap border-b-2 text-sm", source === s ? "border-accent font-medium" : "border-transparent text-ink-2 hover:text-ink")}>{SOURCES[s].label}</button>
          ))}
        </div>
        <div className="flex flex-wrap gap-2 p-4">
          <SearchBox label="Search summary or person" className="min-w-56 flex-1" value={search} onChange={(v) => set({ search: v })} />
          <Select aria-label="Action" className="w-48" value={action} onChange={(e) => set({ action: e.target.value })}><option value="">All actions</option>{SOURCES[source].actions.map((a) => <option key={a} value={a}>{words(a)}</option>)}</Select>
          <Input type="date" aria-label="From" className="w-36" value={date_from} onChange={(e) => set({ date_from: e.target.value })} />
          <Input type="date" aria-label="Until" className="w-36" value={date_to} onChange={(e) => set({ date_to: e.target.value })} />
        </div>
        <DataTable label="Audit log" query={logs} rowKey={(l) => l.id} onPage={(p) => set({ page: String(p) })}
          columns={[
            { header: "When", cell: (l) => <span className="whitespace-nowrap text-ink-2">{when(l.created_at)}</span> },
            { header: "Who", cell: (l) => <span className="whitespace-nowrap">{l.actor_name}</span> },
            { header: "What", className: "min-w-64", cell: (l) => <>{l.summary}<span className="block text-xs text-ink-2">{detail(l.details)}</span></> },
            { header: "Action", wide: true, cell: (l) => <span className="whitespace-nowrap text-ink-2">{words(l.action)}</span> },
            { header: "Request ID", wide: true, cell: (l) => <span className="font-mono text-xs text-ink-2" title={l.request_id}>{l.request_id.slice(0, 12)}</span> },
          ]}
          empty={<Empty icon={ClipboardList} title="No entries match these filters" />} />
      </div>
    </>
  );
}
