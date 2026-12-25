"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, Plus } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { StatusBadge, StockBadge } from "@/components/badges";
import { RankedBars, RevenueChart } from "@/components/charts/charts";
import { DateRange, useDateRange } from "@/components/date-range";
import { HealthStrip } from "@/components/health";
import { FlowMap } from "@/components/route-line";
import { StockGauge } from "@/components/stock-gauge";
import { Button } from "@/components/ui/button";
import { Failed, PageHeader, Panel, Skeleton, TextLink } from "@/components/ui/surface";
import { api, query } from "@/lib/api";
import { cn } from "@/lib/cn";
import { ago, compactMoney, count, daysAgo, plural } from "@/lib/format";
import { useList, useMe, useStockStats } from "@/lib/hooks";
import type { OrderSummary, SalesReport, StatusCount, Stock } from "@/lib/types";

function Stat({ label, value, note, href }: { label: string; value: ReactNode; note?: ReactNode; href?: string }) {
  const body = (
    <>
      <p className="text-sm text-ink-2">{label}</p>
      <div className="mt-1 text-2xl font-semibold tracking-tight">{value || <Skeleton className="h-8 w-24" />}</div>
      <div className="mt-1 min-h-4 text-xs text-ink-2">{note}</div>
    </>
  );
  const style = "block bg-surface px-5 py-4";
  return href ? <Link href={href} className={cn(style, "hover:bg-sunken")}>{body}</Link> : <div className={style}>{body}</div>;
}

function Delta({ now, before }: { now: number; before: number }) {
  if (!before) return <span>No earlier period to compare</span>;
  const change = ((now - before) / before) * 100;
  const Icon = change >= 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span className="flex items-center gap-1">
      <span className={cn("flex items-center font-medium", change >= 0 ? "text-good" : "text-bad")}>
        <Icon className="size-3.5" aria-hidden />
        {change >= 0 ? "+" : ""}
        {change.toFixed(0)}%
      </span>
      vs previous period
    </span>
  );
}

export default function OverviewPage() {
  const me = useMe().data!;
  const sells = me.role !== "warehouse";
  const period = useDateRange("30");
  const range = period.range;

  const statuses = (r: { date_from: string; date_to: string }) => ({
    queryKey: ["/reports", "by-status", r],
    queryFn: () => api<StatusCount[]>(`/reports/orders-by-status${query(r)}`),
  });
  const open = useQuery(statuses({ date_from: daysAgo(730), date_to: daysAgo(0) }));
  const inPeriod = useQuery(statuses(range));
  const sales = useQuery({
    queryKey: ["/reports", "sales", range],
    queryFn: () => api<SalesReport>(`/reports/sales${query(range)}`),
    enabled: sells,
  });
  const customers = useQuery({
    queryKey: ["/customers", "stats"],
    queryFn: () => api<{ total: number; active: number }>("/customers/stats"),
    enabled: sells,
  });
  const stock = useStockStats();
  const recent = useList<OrderSummary>("/orders", { page_size: 7 });
  const low = useList<Stock>("/inventory/low-stock", { page_size: 6 });

  // Open stages show everything that waits now; "delivered" is an outcome of the chosen period.
  const flow = open.data && inPeriod.data
    ? [...open.data.filter((s) => s.status !== "delivered"), ...inPeriod.data.filter((s) => s.status === "delivered")]
    : null;
  const totals = sales.data?.totals;
  const all = inPeriod.data?.reduce((sum, s) => sum + s.orders, 0);
  const cancelled = inPeriod.data?.find((s) => s.status === "cancelled")?.orders;

  return (
    <>
      <PageHeader title="Overview" note={`Signed in as ${me.full_name}`}>
        <DateRange value={period} />
        {sells && <Button asChild><Link href="/orders/new"><Plus />New order</Link></Button>}
      </PageHeader>

      <section aria-labelledby="flow" className="on-navy overflow-hidden rounded-lg bg-navy p-6 text-navy-ink dark:ring-1 dark:ring-navy-line">
        <h2 id="flow" className="mb-6 text-[15px] font-semibold">Orders on the move</h2>
        {open.error || inPeriod.error ? (
          <Failed error={open.error ?? inPeriod.error} retry={() => { open.refetch(); inPeriod.refetch(); }} />
        ) : flow ? <FlowMap counts={flow} days={period.label} /> : <div className="h-36 animate-pulse rounded bg-navy-2" />}
      </section>

      <div className={cn("mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-line", sells ? "lg:grid-cols-4" : "lg:grid-cols-3")}>
        {sells ? (
          <>
            <Stat label="Revenue" value={sales.error ? "Unavailable" : totals && compactMoney(totals.revenue)} note={totals && <Delta now={Number(totals.revenue)} before={Number(totals.previous_revenue)} />} href="/reports" />
            <Stat label="Orders placed" value={inPeriod.error ? "Unavailable" : all !== undefined && count(all)} note={cancelled !== undefined && `${count(cancelled)} cancelled, ${period.label}`} href="/orders" />
            <Stat label="Active customers" value={customers.error ? "Unavailable" : customers.data && count(customers.data.active)} note={customers.data && `of ${plural(customers.data.total, "customer")}`} href="/customers" />
          </>
        ) : (
          <>
            <Stat label="Units available" value={stock.data && count(stock.data.units_available)} note="ready to sell" href="/inventory" />
            <Stat label="Units reserved" value={stock.data && count(stock.data.units_reserved)} note="promised to open orders" href="/inventory" />
          </>
        )}
        <Stat label="Products to reorder" value={stock.error ? "Unavailable" : stock.data && count(stock.data.low + stock.data.out)} note={stock.data && `${count(stock.data.out)} out of stock`} href="/inventory?sort=urgency" />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        {sells && (
          <>
            <Panel title="Revenue" note="Excludes cancelled and refunded orders. Tax included." className="xl:col-span-2">
              {sales.error ? <Failed error={sales.error} retry={() => sales.refetch()} /> : sales.data ? <RevenueChart data={sales.data.revenue_by_date} /> : <Skeleton className="h-64" />}
            </Panel>
            <Panel title="Best sellers" note="By revenue before tax" action={<TextLink href="/reports" className="text-[13px]">All reports</TextLink>}>
              {sales.data ? (
                sales.data.top_products.length ? (
                  <RankedBars rows={sales.data.top_products.slice(0, 6).map((p) => ({ key: p.product_id, label: <TextLink href={`/products/${p.product_id}`} className="font-normal text-ink">{p.product_name}</TextLink>, note: plural(p.units, "unit"), value: Number(p.revenue) }))} />
                ) : <p className="text-sm text-ink-2">No sales in this period.</p>
              ) : !sales.error && <Skeleton className="h-64" />}
            </Panel>
          </>
        )}
        <Panel title="Recent orders" className="xl:col-span-2" bodyClassName="px-0 pb-1" action={<TextLink href="/orders" className="text-[13px]">All orders</TextLink>}>
          {recent.error ? <Failed error={recent.error} retry={() => recent.refetch()} /> : (
            <ul>
              {(recent.data?.items ?? []).map((o) => (
                <li key={o.id} className="border-t">
                  <Link href={`/orders/${o.id}`} className="grid grid-cols-[1fr_auto] items-center gap-x-4 px-5 py-2.5 text-sm hover:bg-sunken sm:grid-cols-[5.5rem_1fr_8rem_6rem]">
                    <span className="hidden font-mono text-[13px] text-ink-2 sm:block">{o.order_number}</span>
                    <span className="min-w-0"><span className="block truncate font-medium">{o.customer_name}</span><span className="text-xs text-ink-2">{ago(o.created_at)}</span></span>
                    <span><StatusBadge status={o.status} /></span>
                    <span className="nums hidden text-right sm:block">{compactMoney(o.total)}</span>
                  </Link>
                </li>
              ))}
              {!recent.data && <Skeleton className="mx-5 h-72" />}
            </ul>
          )}
        </Panel>
        <Panel title="Running low" note="Most urgent first" action={<TextLink href="/inventory?sort=urgency" className="text-[13px]">Inventory</TextLink>}>
          {low.error ? <Failed error={low.error} retry={() => low.refetch()} /> : (
            <ul className="space-y-4">
              {low.data?.items.map((s) => (
                <li key={s.product_id}>
                  <div className="mb-2 flex items-center gap-2 text-sm">
                    <TextLink href={`/products/${s.product_id}`} className="min-w-0 flex-1 truncate font-normal text-ink">{s.name}</TextLink>
                    <StockBadge state={s.state} />
                    <span className="nums w-8 text-right font-medium">{count(s.available_quantity)}</span>
                  </div>
                  <StockGauge stock={s} />
                </li>
              ))}
              {low.data?.items.length === 0 && <li className="text-sm text-ink-2">Every product is above its reorder level.</li>}
              {!low.data && <Skeleton className="h-64" />}
            </ul>
          )}
        </Panel>
      </div>
      <HealthStrip detailed={me.role === "admin"} />
    </>
  );
}
