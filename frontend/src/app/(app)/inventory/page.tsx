"use client";

import { Boxes } from "lucide-react";
import { useState } from "react";
import { StockBadge } from "@/components/badges";
import { type Column, DataTable } from "@/components/data-table";
import { Ledger } from "@/components/ledger";
import { StockDialog } from "@/components/stock-dialog";
import { GaugeKey, StockGauge } from "@/components/stock-gauge";
import { Button } from "@/components/ui/button";
import { SearchBox, Select } from "@/components/ui/form";
import { Empty, PageHeader, TextLink } from "@/components/ui/surface";
import { cn } from "@/lib/cn";
import { MOVEMENTS } from "@/lib/domain";
import { compactMoney, count, plural } from "@/lib/format";
import { useCategories, useFilters, useList, useRole, useStockStats } from "@/lib/hooks";
import type { Stock } from "@/lib/types";

export default function InventoryPage() {
  const role = useRole();
  const [editing, setEditing] = useState<Stock | null>(null);
  const categories = useCategories();
  const stats = useStockStats().data;
  const { values, page, set } = useFilters({ tab: "", search: "", category_id: "", state: "", movement_type: "", sort: "name", order: "asc" });
  const ledger = values.tab === "ledger" && role !== "sales";
  const stock = useList<Stock>("/inventory", { search: values.search, category_id: values.category_id, state: values.state, sort: values.sort, order: values.order, page, page_size: 15 }, { enabled: !ledger });

  const columns: Column<Stock>[] = [
    { header: "Product", sort: "name", className: "min-w-44", cell: (s) => <><TextLink href={`/products/${s.product_id}`}>{s.name}</TextLink><span className="block text-xs text-ink-2"><span className="font-mono">{s.sku}</span>, {s.unit}</span></> },
    { header: "Shelf", sort: "urgency", className: "w-1/3 min-w-40", cell: (s) => <StockGauge stock={s} /> },
    { header: "Available", sort: "available", align: "right", cell: (s) => <span className="font-medium">{count(s.available_quantity)}</span> },
    { header: "Reserved", wide: true, align: "right", cell: (s) => count(s.reserved_quantity) },
    { header: "Reorder at", wide: true, align: "right", cell: (s) => count(s.reorder_level) },
    { header: "Status", cell: (s) => <StockBadge state={s.state} /> },
    ...(role === "sales" ? [] : [{ header: "Action", align: "right" as const, cell: (s: Stock) => <Button size="sm" variant="outline" aria-label={`Update stock of ${s.name}`} onClick={() => setEditing(s)}>Update</Button> }]),
  ];
  return (
    <>
      <PageHeader title="Inventory" note={stats ? `${count(stats.units_available)} units available, ${count(stats.units_reserved)} reserved. Stock on hand is worth ${compactMoney(stats.stock_value)}.` : "Loading stock totals"} />
      <div className="rounded-lg border bg-surface">
        {role !== "sales" && (
          <div role="group" aria-label="View" className="flex gap-5 border-b px-5">
            {([["", "Stock levels"], ["ledger", "Stock ledger"]] as const).map(([tab, label]) => (
              <button key={tab} type="button" aria-pressed={values.tab === tab} onClick={() => set({ tab, search: "", state: "", category_id: "", movement_type: "" })} className={cn("-mb-px h-11 border-b-2 text-sm", values.tab === tab ? "border-accent font-medium" : "border-transparent text-ink-2 hover:text-ink")}>{label}</button>
            ))}
          </div>
        )}
        <div className="flex flex-wrap gap-2 p-4">
          <SearchBox key={values.tab} label={ledger ? "Search product, SKU or order" : "Search name or SKU"} className="min-w-56 flex-1" value={values.search} onChange={(search) => set({ search })} />
          {ledger ? (
            <Select aria-label="Movement" className="w-44" value={values.movement_type} onChange={(e) => set({ movement_type: e.target.value })}><option value="">All movements</option>{Object.entries(MOVEMENTS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>
          ) : (
            <>
              <Select aria-label="Category" className="w-44" value={values.category_id} onChange={(e) => set({ category_id: e.target.value })}><option value="">All categories</option>{categories.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
              <Select aria-label="Stock status" className="w-44" value={values.state} onChange={(e) => set({ state: e.target.value })}>
                <option value="">Any status</option><option value="ok">In stock</option><option value="low">Low{stats ? ` (${stats.low})` : ""}</option><option value="out">Out of stock{stats ? ` (${stats.out})` : ""}</option>
              </Select>
            </>
          )}
        </div>
        {ledger ? <Ledger showProduct params={{ search: values.search, movement_type: values.movement_type, page, page_size: 15 }} onPage={(p) => set({ page: String(p) })} /> : (
          <>
            <div className="px-5 pb-4"><GaugeKey /></div>
            <DataTable label={`Stock of ${plural(stats?.products ?? 0, "product")}`} query={stock} columns={columns} rowKey={(s) => s.product_id} sorting={{ sort: values.sort, order: values.order, set: (sort, order) => set({ sort, order }) }} onPage={(p) => set({ page: String(p) })}
              empty={<Empty icon={Boxes} title={(values.search || values.category_id || values.state) ? "No stock matches these filters" : "No stock yet"} hint={(values.search || values.category_id || values.state) ? undefined : "Stock appears here once you add a product."} action={((values.search || values.category_id || values.state)) && <Button size="sm" variant="outline" onClick={() => set({ search: "", category_id: "", state: "" })}>Clear filters</Button>} />} />
          </>
        )}
      </div>
      <StockDialog stock={editing} onClose={() => setEditing(null)} />
    </>
  );
}
