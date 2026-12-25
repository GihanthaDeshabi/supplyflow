"use client";

import { Plus, ShoppingBasket } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ActiveBadge } from "@/components/badges";
import { Barcode } from "@/components/barcode";
import { Pager } from "@/components/data-table";
import { ProductDialog } from "@/components/product-form";
import { Button } from "@/components/ui/button";
import { SearchBox, Select } from "@/components/ui/form";
import { Empty, Failed, PageHeader, Skeleton } from "@/components/ui/surface";
import { cn } from "@/lib/cn";
import { money } from "@/lib/format";
import { useCategories, useFilters, useList, useRole } from "@/lib/hooks";
import type { Product } from "@/lib/types";

/** A product looks like the shipping label on its crate. */
function CrateLabel({ product }: { product: Product }) {
  return (
    <Link href={`/products/${product.id}`} className={cn("group flex h-full flex-col rounded-lg border bg-surface transition-colors hover:border-accent", !product.is_active && "opacity-70")}>
      <div className="flex-1 p-4">
        <div className="flex min-h-6 items-center justify-between gap-2 text-xs text-ink-2">{product.category.name}{!product.is_active && <ActiveBadge active={false} />}</div>
        <p className="mt-2 text-lg font-semibold leading-snug tracking-tight group-hover:text-accent">{product.name}</p>
      </div>
      <div className="flex items-end justify-between gap-3 border-t border-dashed border-line-strong px-4 py-3">
        <span className="text-sm text-ink-2">{product.unit}</span><span className="nums text-lg font-semibold">{money(product.unit_price)}</span>
      </div>
      <div className="flex items-center gap-3 rounded-b-lg border-t bg-white px-4 py-2.5"><Barcode value={product.sku} className="h-7 flex-1" /><span className="font-mono text-[13px] text-[#0b1b36]">{product.sku}</span></div>
    </Link>
  );
}

export default function ProductsPage() {
  const role = useRole();
  const router = useRouter();
  const [adding, setAdding] = useState(false);
  const categories = useCategories();
  const { values, page, set } = useFilters({ search: "", category_id: "", is_active: "", sort: "name", order: "asc" });
  const products = useList<Product>("/products", { ...values, page, page_size: 24 });
  return (
    <>
      <PageHeader title="Products">{role === "admin" && <Button onClick={() => setAdding(true)}><Plus />Add product</Button>}</PageHeader>
      <div className="mb-4 flex flex-wrap gap-2">
        <SearchBox label="Search name or SKU" className="min-w-56 flex-1" value={values.search} onChange={(search) => set({ search })} />
        <Select aria-label="Category" className="w-44" value={values.category_id} onChange={(e) => set({ category_id: e.target.value })}>
          <option value="">All categories</option>{categories.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Select aria-label="Status" className="w-36" value={values.is_active} onChange={(e) => set({ is_active: e.target.value })}>
          <option value="">Any status</option><option value="true">Active</option><option value="false">Inactive</option>
        </Select>
        <Select aria-label="Sort by" className="w-44" value={`${values.sort}:${values.order}`} onChange={(e) => { const [sort, order] = e.target.value.split(":"); set({ sort, order }); }}>
          <option value="name:asc">Name, A to Z</option><option value="name:desc">Name, Z to A</option><option value="sku:asc">SKU</option><option value="unit_price:asc">Price, low to high</option><option value="unit_price:desc">Price, high to low</option><option value="created_at:desc">Newest first</option>
        </Select>
      </div>
      {products.error && !products.data ? <Failed error={products.error} retry={() => products.refetch()} /> : products.data?.items.length === 0 ? (
        <Empty icon={ShoppingBasket} title={(values.search || values.category_id || values.is_active) ? "No products match" : "No products yet"} hint={(values.search || values.category_id || values.is_active) ? undefined : "Use Add product to create the first one."} action={((values.search || values.category_id || values.is_active)) && <Button size="sm" variant="outline" onClick={() => set({ search: "", category_id: "", is_active: "" })}>Clear filters</Button>} />
      ) : (
        <>
          <ul className={cn("grid gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4", products.isPlaceholderData && "opacity-60")}>
            {products.data ? products.data.items.map((p) => <li key={p.id}><CrateLabel product={p} /></li>) : Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-52 rounded-lg" />)}
          </ul>
          {products.data && <div className="mt-4 rounded-lg border bg-surface [&>nav]:border-0"><Pager meta={products.data.meta} onPage={(p) => set({ page: String(p) })} /></div>}
        </>
      )}
      <ProductDialog open={adding} onOpenChange={setAdding} onSaved={(p) => router.push(`/products/${p.id}`)} />
    </>
  );
}
