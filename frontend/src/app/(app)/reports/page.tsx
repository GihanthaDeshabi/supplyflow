"use client";

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { STATUS_ICON, StockBadge } from "@/components/badges";
import { MovementChart, RankedBars, RevenueChart } from "@/components/charts/charts";
import { DateRange, useDateRange } from "@/components/date-range";
import { StockGauge } from "@/components/stock-gauge";
import { Button } from "@/components/ui/button";
import { Failed, PageHeader, Panel, Skeleton, TextLink } from "@/components/ui/surface";
import { api, query } from "@/lib/api";
import { STATUS_LABEL } from "@/lib/domain";
import { count, day, money, plural } from "@/lib/format";
import { useList } from "@/lib/hooks";
import type { MovementDay, SalesReport, Stock } from "@/lib/types";

export default function ReportsPage() {
  const period = useDateRange("90");
  const range = period.range;
  const { data, error, refetch } = useQuery({ queryKey: ["/reports", "sales", range], queryFn: () => api<SalesReport>(`/reports/sales${query(range)}`) });
  const movements = useQuery({ queryKey: ["/inventory/movements", "summary", range], queryFn: () => api<MovementDay[]>(`/inventory/movements/summary${query(range)}`) });
  const low = useList<Stock>("/inventory/low-stock", { page_size: 6 });
  const csv = (kind: string) => (
    <Button asChild size="sm" variant="ghost"><a href={`/api/v1/reports/sales/export${query({ kind, ...range })}`} download><Download />CSV</a></Button>
  );
  const allOrders = data?.orders_by_status.reduce((s, x) => s + x.orders, 0) ?? 0;
  return (
    <>
      <PageHeader title="Reports" note={`${day(range.date_from)} to ${day(range.date_to)}`}><DateRange value={period} /></PageHeader>
      {error && !data ? <Panel><Failed error={error} retry={() => refetch()} /></Panel> : !data ? <div className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-96 lg:col-span-2" /><Skeleton className="h-96" /><Skeleton className="h-96" /></div> : (
        <div className="grid gap-4 lg:grid-cols-6">
          <Panel title="Revenue by date" note="Excludes cancelled and refunded orders. Tax included." className="lg:col-span-4" action={csv("revenue-by-date")}>
            <dl className="mb-5 flex flex-wrap gap-x-10 gap-y-3">
              {[["Revenue", money(data.totals.revenue)], ["Orders", count(data.totals.orders)], ["Average order", money(data.totals.average_order)]].map(([l, v]) => <div key={l}><dt className="text-sm text-ink-2">{l}</dt><dd className="text-2xl font-semibold tracking-tight">{v}</dd></div>)}
            </dl>
            <RevenueChart data={data.revenue_by_date} />
          </Panel>
          <Panel title="Orders by status" note={plural(allOrders, "order")} className="lg:col-span-2">
            <RankedBars format={count} rows={data.orders_by_status.map((s) => { const Icon = STATUS_ICON[s.status]; return { key: s.status, label: <span className="inline-flex items-center gap-2"><Icon className="size-4 text-ink-2" aria-hidden />{STATUS_LABEL[s.status]}</span>, note: allOrders ? `${Math.round((s.orders / allOrders) * 100)}%` : "", value: s.orders }; })} />
          </Panel>
          <Panel title="Top products" note="By revenue before tax" className="lg:col-span-3" action={csv("top-products")}>
            {data.top_products.length ? <RankedBars format={money} rows={data.top_products.map((p) => ({ key: p.product_id, label: <TextLink href={`/products/${p.product_id}`} className="font-normal text-ink">{p.product_name}</TextLink>, note: plural(p.units, "unit"), value: Number(p.revenue) }))} /> : <p className="text-sm text-ink-2">No sales in this period.</p>}
          </Panel>
          <Panel title="Top customers" note="By revenue, tax included" className="lg:col-span-3" action={csv("revenue-by-customer")}>
            {data.revenue_by_customer.length ? <RankedBars format={money} rows={data.revenue_by_customer.map((c) => ({ key: c.customer_id, label: <TextLink href={`/customers/${c.customer_id}`} className="font-normal text-ink">{c.customer_name}</TextLink>, note: plural(c.orders, "order"), value: Number(c.revenue) }))} /> : <p className="text-sm text-ink-2">No sales in this period.</p>}
          </Panel>
        </div>
      )}
      <div className="mt-4 grid gap-4 lg:grid-cols-6">
        <Panel title="Goods in and out" note="Units" className="lg:col-span-4">
          {movements.error ? <Failed error={movements.error} retry={() => movements.refetch()} /> : !movements.data ? <Skeleton className="h-64" /> : movements.data.length ? <MovementChart data={movements.data} /> : <p className="text-sm text-ink-2">No stock moved in this period.</p>}
        </Panel>
        <Panel title="Low stock" note="As of now" className="lg:col-span-2" action={low.data && low.data.meta.total > low.data.items.length ? <TextLink href="/inventory?sort=urgency" className="text-[13px]">See all {low.data.meta.total}</TextLink> : undefined}>
          {low.error ? <Failed error={low.error} retry={() => low.refetch()} /> : (
            <ul className="space-y-3.5">
              {low.data?.items.map((s) => <li key={s.product_id}><div className="mb-1.5 flex items-center gap-2 text-sm"><TextLink href={`/products/${s.product_id}`} className="min-w-0 flex-1 truncate font-normal text-ink">{s.name}</TextLink><StockBadge state={s.state} /><span className="nums w-8 text-right">{count(s.available_quantity)}</span></div><StockGauge stock={s} /></li>)}
              {low.data?.items.length === 0 && <li className="text-sm text-ink-2">Every product is above its reorder level.</li>}
            </ul>
          )}
        </Panel>
      </div>
    </>
  );
}
