"use client";

import { LayoutGrid, List, Plus, Truck } from "lucide-react";
import Link from "next/link";
import { PaymentBadge, STATUS_ICON, StatusBadge } from "@/components/badges";
import { type Column, DataTable } from "@/components/data-table";
import { Button } from "@/components/ui/button";
import { Input, SearchBox, Select } from "@/components/ui/form";
import { Empty, Failed, PageHeader, Skeleton, TextLink } from "@/components/ui/surface";
import { cn } from "@/lib/cn";
import { ROUTE, STATUS_LABEL } from "@/lib/domain";
import { ago, count, money, plural, when } from "@/lib/format";
import { useFilters, useList, useRole } from "@/lib/hooks";
import type { OrderStatus, OrderSummary } from "@/lib/types";

const columns: Column<OrderSummary>[] = [
  { header: "Order", sort: "order_number", cell: (o) => <TextLink href={`/orders/${o.id}`} className="whitespace-nowrap font-mono text-[13px]">{o.order_number}</TextLink> },
  { header: "Customer", sort: "customer_name", cell: (o) => <span className="block max-w-56 truncate">{o.customer_name}</span> },
  { header: "Status", cell: (o) => <StatusBadge status={o.status} /> },
  { header: "Payment", wide: true, cell: (o) => <PaymentBadge status={o.payment_status} /> },
  { header: "Lines", wide: true, align: "right", cell: (o) => count(o.item_count) },
  { header: "Total", sort: "total", align: "right", cell: (o) => money(o.total) },
  { header: "Placed", sort: "created_at", cell: (o) => <span className="whitespace-nowrap text-ink-2" title={ago(o.created_at)}>{when(o.created_at)}</span> },
];

function Lane({ status, search }: { status: OrderStatus; search: string }) {
  const orders = useList<OrderSummary>("/orders", { status, search, page_size: 12, order: status === "delivered" ? "desc" : "asc" });
  const Icon = STATUS_ICON[status];
  const total = orders.data?.meta.total ?? 0;
  return (
    <section aria-label={STATUS_LABEL[status]} className="flex w-64 shrink-0 flex-col xl:w-auto xl:flex-1">
      <header className="mb-3 flex items-center gap-2 border-b-[3px] border-[var(--series-1)] pb-2 text-sm font-semibold">
        <Icon className="size-4 text-accent" aria-hidden />
        <span className="flex-1">{STATUS_LABEL[status]}</span>
        <span className="nums text-ink-2">{orders.data && count(total)}</span>
      </header>
      {orders.error ? <Failed error={orders.error} retry={() => orders.refetch()} /> : !orders.data ? <Skeleton className="h-40" /> : (
        <ul className="space-y-2">
          {orders.data.items.map((o) => (
            <li key={o.id}>
              <Link href={`/orders/${o.id}`} className="block rounded-md border bg-surface p-3 text-sm hover:border-accent">
                <span className="flex justify-between gap-2 text-xs text-ink-2"><span className="font-mono">{o.order_number}</span>{ago(o.created_at)}</span>
                <span className="mt-1 block truncate font-medium">{o.customer_name}</span>
                <span className="mt-1 flex justify-between text-ink-2"><span>{plural(o.item_count, "line")}</span><span className="nums text-ink">{money(o.total)}</span></span>
              </Link>
            </li>
          ))}
          {total === 0 && <li className="rounded-md border border-dashed p-4 text-center text-xs text-ink-2">Nothing here</li>}
          {total > orders.data.items.length && <li className="pt-1 text-center"><TextLink href={`/orders?status=${status}`} className="text-xs">See all {count(total)}</TextLink></li>}
        </ul>
      )}
    </section>
  );
}

export default function OrdersPage() {
  const role = useRole();
  const { values, page, set } = useFilters({ view: "", search: "", status: "", payment_status: "", date_from: "", date_to: "", sort: "created_at", order: "desc" });
  const { view, ...filters } = values;
  const board = view === "board";
  const orders = useList<OrderSummary>("/orders", { ...filters, page, page_size: 15 }, { enabled: !board });
  const filtered = Boolean(filters.search || filters.status || filters.payment_status || filters.date_from || filters.date_to);
  const clear = () => set({ search: "", status: "", payment_status: "", date_from: "", date_to: "" });

  return (
    <>
      <PageHeader title="Orders">
        <div role="group" aria-label="View" className="flex rounded-md border border-line-strong bg-surface p-0.5">
          {([["", "List", List], ["board", "Board", LayoutGrid]] as const).map(([v, label, Icon]) => (
            <button key={label} type="button" aria-pressed={view === v} onClick={() => set({ view: v, status: "" })} className={cn("flex h-7.5 items-center gap-1.5 rounded px-3 text-[13px]", view === v ? "bg-accent-soft font-medium text-accent" : "text-ink-2")}>
              <Icon className="size-4" />{label}
            </button>
          ))}
        </div>
        {role !== "warehouse" && <Button asChild><Link href="/orders/new"><Plus />New order</Link></Button>}
      </PageHeader>

      {board ? (
        <>
          <SearchBox label="Search order or customer" className="mb-5 max-w-sm" value={filters.search} onChange={(search) => set({ search })} />
          <div className="flex gap-4 overflow-x-auto pb-4">{ROUTE.map((s) => <Lane key={s} status={s} search={filters.search} />)}</div>
        </>
      ) : (
        <div className="rounded-lg border bg-surface">
          <div className="flex flex-wrap gap-2 p-4">
            <SearchBox label="Search order or customer" className="min-w-56 flex-1" value={filters.search} onChange={(search) => set({ search })} />
            <Select aria-label="Status" className="w-36" value={filters.status} onChange={(e) => set({ status: e.target.value })}>
              <option value="">Any status</option>
              {Object.entries(STATUS_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
            <Select aria-label="Payment" className="w-36" value={filters.payment_status} onChange={(e) => set({ payment_status: e.target.value })}>
              <option value="">Any payment</option><option value="unpaid">Unpaid</option><option value="paid">Paid</option><option value="refunded">Refunded</option>
            </Select>
            <Input type="date" aria-label="Placed from" className="w-36" value={filters.date_from} max={filters.date_to || undefined} onChange={(e) => set({ date_from: e.target.value })} />
            <Input type="date" aria-label="Placed until" className="w-36" value={filters.date_to} min={filters.date_from || undefined} onChange={(e) => set({ date_to: e.target.value })} />
            {filtered && <Button variant="ghost" onClick={clear}>Clear filters</Button>}
          </div>
          <DataTable
            label="Orders"
            query={orders}
            columns={columns}
            rowKey={(o) => o.id}
            sorting={{ sort: filters.sort, order: filters.order, set: (sort, order) => set({ sort, order }) }}
            onPage={(p) => set({ page: String(p) })}
            empty={<Empty icon={Truck} title={filtered ? "No orders match these filters" : "No orders yet"} action={filtered && <Button variant="outline" size="sm" onClick={clear}>Clear filters</Button>} />}
          />
        </div>
      )}
    </>
  );
}
