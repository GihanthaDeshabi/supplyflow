"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PackagePlus, Pencil } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { ActiveBadge, StockBadge } from "@/components/badges";
import { Barcode } from "@/components/barcode";
import { Ledger } from "@/components/ledger";
import { ProductDialog } from "@/components/product-form";
import { StockDialog } from "@/components/stock-dialog";
import { GaugeKey, StockGauge } from "@/components/stock-gauge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Facts, Failed, PageHeader, Panel, Skeleton } from "@/components/ui/surface";
import { api } from "@/lib/api";
import { count, date, money, when } from "@/lib/format";
import { useRole } from "@/lib/hooks";
import type { Product, Stock } from "@/lib/types";

export default function ProductPage() {
  const { id } = useParams<{ id: string }>();
  const role = useRole();
  const client = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [adjusting, setAdjusting] = useState(false);
  const [page, setPage] = useState(1);
  const { data: product, error, refetch } = useQuery({ queryKey: ["/products", id], queryFn: () => api<Product>(`/products/${id}`) });
  const { data: stock, error: stockError, refetch: refetchStock } = useQuery({ queryKey: ["/inventory", id], queryFn: () => api<Stock>(`/inventory/${id}`) });
  const setActive = useMutation({
    mutationFn: (is_active: boolean) => api<Product>(`/products/${id}`, { method: "PATCH", body: { is_active } }),
    onSuccess: (saved) => {
      client.setQueryData(["/products", id], saved);
      for (const key of ["/products", "/inventory", "/inventory/low-stock"]) client.invalidateQueries({ queryKey: [key] });
      toast.success(`${saved.name} ${saved.is_active ? "is on sale again" : "taken off sale"}`);
    },
  });
  if (error && !product) return <Failed error={error} retry={() => refetch()} />;
  if (!product) return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-72" /></div>;
  return (
    <>
      <PageHeader title={product.name} note={<span className="flex items-center gap-3">{product.category.name}<ActiveBadge active={product.is_active} /></span>}>
        {role === "admin" && (
          <>
            {product.is_active ? (
              <ConfirmDialog danger title={`Take ${product.name} off sale?`} description="It can no longer be added to orders. Existing orders and stock stay as they are." confirmLabel="Deactivate" onConfirm={() => setActive.mutateAsync(false)} trigger={(open) => <Button variant="quietDanger" onClick={open}>Deactivate</Button>} />
            ) : <Button variant="outline" busy={setActive.isPending} onClick={() => setActive.mutate(true)}>Reactivate</Button>}
            <Button variant="outline" onClick={() => setEditing(true)}><Pencil />Edit</Button>
          </>
        )}
        {role !== "sales" && <Button disabled={!stock} onClick={() => setAdjusting(true)}><PackagePlus />Update stock</Button>}
      </PageHeader>
      <div className="grid items-stretch gap-4 lg:grid-cols-3">
        <Panel title="On the shelf" className="lg:col-span-2" action={stock && <StockBadge state={stock.state} />}>
          {stockError && !stock ? <Failed error={stockError} retry={() => refetchStock()} /> : !stock ? <Skeleton className="h-40" /> : (
            <>
              <dl className="mb-7 grid grid-cols-2 gap-4 sm:grid-cols-4">
                {([["Available", stock.available_quantity], ["Reserved", stock.reserved_quantity], ["On hand", stock.on_hand_quantity], ["Reorder level", stock.reorder_level]] as const).map(([label, value]) => (
                  <div key={label}><dt className="text-sm text-ink-2">{label}</dt><dd className="text-3xl font-semibold tracking-tight">{count(value)}</dd></div>
                ))}
              </dl>
              <StockGauge stock={stock} className="mb-5 h-8" />
              <GaugeKey />
            </>
          )}
        </Panel>
        <Panel title="Label">
          <div className="mb-5 rounded-md border border-line-strong bg-white px-4 pb-2 pt-3 text-center text-[#0b1b36]"><Barcode value={product.sku} className="h-14" /><p className="mt-1 font-mono text-sm tracking-[0.2em]">{product.sku}</p></div>
          <Facts items={[["Price", <span key="p" className="font-medium">{money(product.unit_price)}</span>], ["Sold per", product.unit], ["Added", date(product.created_at)], ["Last changed", when(product.updated_at)]]} />
        </Panel>
      </div>
      {product.description && <Panel title="Description" className="mt-4"><p className="max-w-prose text-sm">{product.description}</p></Panel>}
      {role !== "sales" && <Panel title="Stock ledger" className="mt-4" bodyClassName="px-0 pb-0"><Ledger params={{ product_id: id, page, page_size: 10 }} onPage={setPage} /></Panel>}
      <ProductDialog key={product.updated_at} open={editing} onOpenChange={setEditing} product={product} />
      <StockDialog stock={adjusting ? (stock ?? null) : null} onClose={() => setAdjusting(false)} />
    </>
  );
}
