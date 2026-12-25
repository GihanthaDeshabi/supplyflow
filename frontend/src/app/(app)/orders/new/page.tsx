"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Contact, Minus, PackagePlus, Plus, Trash2 } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { StockBadge } from "@/components/badges";
import { StockGauge } from "@/components/stock-gauge";
import { Button } from "@/components/ui/button";
import { Field, Input, SearchBox, Textarea } from "@/components/ui/form";
import { Empty, Failed, PageHeader, Panel, Skeleton } from "@/components/ui/surface";
import { ApiError, api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { CUSTOMER_TYPES } from "@/lib/domain";
import { cents, count, money, plural } from "@/lib/format";
import { useList, useRole } from "@/lib/hooks";
import type { Customer, Order, Stock } from "@/lib/types";

interface Line {
  stock: Stock;
  quantity: number;
}

const addressText = (c: Customer) => (c.delivery_address ? Object.values({ a: c.delivery_address.line1, b: c.delivery_address.city, c: c.delivery_address.postal_code }).join(", ") : "");

function CustomerStep({ value, onChange }: { value: Customer | null; onChange: (c: Customer | null) => void }) {
  // "New order" on a customer's page arrives here with the name filled in.
  const [search, setSearch] = useState(useSearchParams().get("customer") ?? "");
  const customers = useList<Customer>("/customers", { search, is_active: true, page_size: 6 }, { enabled: !value });
  if (value) {
    return (
      <div className="flex items-center gap-4">
        <span className="grid size-10 place-items-center rounded-full bg-accent-soft text-accent"><Contact className="size-5" aria-hidden /></span>
        <div className="min-w-0 flex-1 text-sm"><p className="font-medium">{value.company_name}</p><p className="truncate text-ink-2">{value.contact_person}, {value.phone}</p></div>
        <Button variant="outline" size="sm" onClick={() => onChange(null)}>Change</Button>
      </div>
    );
  }
  return (
    <>
      <SearchBox label="Search customers" value={search} onChange={setSearch} />
      {customers.error ? <Failed error={customers.error} retry={() => customers.refetch()} /> : (
        <ul className="mt-3 grid gap-2 sm:grid-cols-2">
          {!customers.data && Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-14" />)}
          {customers.data?.items.map((c) => (
            <li key={c.id}>
              <button type="button" onClick={() => onChange(c)} className="w-full rounded-md border px-3 py-2 text-left text-sm hover:border-accent hover:bg-accent-soft/50">
                <span className="block truncate font-medium">{c.company_name}</span>
                <span className="text-xs text-ink-2">{CUSTOMER_TYPES[c.customer_type]}, {c.delivery_address?.city}</span>
              </button>
            </li>
          ))}
          {customers.data?.items.length === 0 && <li className="py-4 text-sm text-ink-2">{search ? `No active customer matches “${search}”.` : "No active customers yet. Add one on the Customers page first."}</li>}
        </ul>
      )}
    </>
  );
}

function Quantity({ line, onChange }: { line: Line; onChange: (n: number) => void }) {
  const { name } = line.stock;
  const step = "grid size-8 place-items-center text-ink-2 hover:text-ink disabled:opacity-40";
  return (
    <div className="flex items-center rounded-md border border-line-strong">
      <button type="button" className={step} aria-label={`One less ${name}`} disabled={line.quantity <= 1} onClick={() => onChange(line.quantity - 1)}><Minus className="size-3.5" /></button>
      <input
        aria-label={`Quantity of ${name}`}
        inputMode="numeric"
        className="nums h-8 w-12 border-x bg-transparent text-center text-sm"
        value={line.quantity || ""}
        onChange={(e) => onChange(Math.min(100_000, Number(e.target.value.replace(/\D/g, ""))))}
        onBlur={() => line.quantity < 1 && onChange(1)}
      />
      <button type="button" className={step} aria-label={`One more ${name}`} onClick={() => onChange(line.quantity + 1)}><Plus className="size-3.5" /></button>
    </div>
  );
}

export default function NewOrderPage() {
  const router = useRouter();
  const client = useQueryClient();
  const role = useRole();
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [address, setAddress] = useState("");
  const [notes, setNotes] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const [search, setSearch] = useState("");
  const stock = useList<Stock>("/inventory", { search, active_only: true, page_size: 8 });

  // One key per distinct order: a retry of the same content can never create a second order,
  // while an edited order counts as a new request.
  const attempt = useRef({ content: "", key: "" });

  const create = useMutation({
    mutationFn: () => {
      const body = {
        customer_id: customer!.id,
        items: lines.map((l) => ({ product_id: l.stock.product_id, quantity: l.quantity })),
        delivery_address: address.trim() || null,
        notes: notes.trim(),
      };
      const content = JSON.stringify(body);
      if (attempt.current.content !== content) {
        const bytes = crypto.getRandomValues(new Uint8Array(16));
        attempt.current = { content, key: Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("") };
      }
      return api<Order>("/orders", { method: "POST", body, headers: { "Idempotency-Key": attempt.current.key } });
    },
    onSuccess: (order) => {
      client.setQueryData(["/orders", order.id], order);
      for (const key of ["/orders", "/reports", "/inventory", "/inventory/low-stock"]) client.invalidateQueries({ queryKey: [key], refetchType: "none" });
      toast.success(`${order.order_number} created`);
      router.push(`/orders/${order.id}`);
    },
    onError: async (error) => {
      if (error instanceof ApiError && error.code === "insufficient_stock") {
        const short = new Map((error.details as { product_id: string; available: number }[]).map((d) => [d.product_id, d.available]));
        setLines((all) => all.map((l) => (short.has(l.stock.product_id) ? { ...l, stock: { ...l.stock, available_quantity: short.get(l.stock.product_id)! } } : l)));
        await stock.refetch();
      }
    },
  });

  if (role === "warehouse") return <Failed error={new Error("Your role cannot create orders.")} />;

  const update = (id: string, quantity: number) => setLines((all) => all.map((l) => (l.stock.product_id === id ? { ...l, quantity } : l)));
  const subtotal = lines.reduce((sum, l) => sum + cents(l.stock.unit_price) * l.quantity, 0) / 100;
  const short = lines.some((l) => l.quantity > l.stock.available_quantity);
  const invalid = lines.some((l) => l.quantity < 1);
  const blocker = !customer ? "Choose a customer." : !lines.length ? "Add at least one product." : short ? "Some quantities are higher than the available stock." : invalid ? "Enter every quantity." : address.trim().length < 5 ? "Enter a delivery address." : null;

  return (
    <>
      <PageHeader title="New order" />
      <div className="grid items-start gap-4 lg:grid-cols-[1fr_24rem]">
        <div className="min-w-0 space-y-4">
          <Panel title="Customer"><CustomerStep value={customer} onChange={(c) => { setCustomer(c); setAddress(c ? addressText(c) : ""); }} /></Panel>
          <Panel title="Products">
            <SearchBox label="Search products by name or SKU" value={search} onChange={setSearch} />
            {stock.error ? <Failed error={stock.error} retry={() => stock.refetch()} /> : (
              <ul className={cn("mt-3 divide-y", stock.isPlaceholderData && "opacity-60")}>
                {!stock.data && <Skeleton className="h-96" />}
                {stock.data?.items.map((s) => {
                  const added = lines.some((l) => l.stock.product_id === s.product_id);
                  return (
                    <li key={s.product_id} className="flex items-center gap-4 py-2.5 text-sm">
                      <div className="min-w-0 flex-1"><p className="truncate font-medium">{s.name}</p><p className="truncate text-xs text-ink-2"><span className="font-mono">{s.sku}</span>, {s.unit}</p></div>
                      <div className="hidden w-32 sm:block"><p className="mb-1.5 text-xs text-ink-2">{count(s.available_quantity)} available</p><StockGauge stock={s} /></div>
                      <span className="nums w-16 text-right">{money(s.unit_price)}</span>
                      {s.state === "out" ? <StockBadge state="out" /> : (
                        <Button size="sm" variant="outline" className="w-20" disabled={added} aria-label={added ? `${s.name} added` : `Add ${s.name}`} onClick={() => setLines((all) => [...all, { stock: s, quantity: 1 }])}>{added ? "Added" : <><Plus />Add</>}</Button>
                      )}
                    </li>
                  );
                })}
                {stock.data?.items.length === 0 && <li className="py-6 text-sm text-ink-2">{search ? `No product matches “${search}”.` : "No products yet. Add one on the Products page first."}</li>}
              </ul>
            )}
          </Panel>
        </div>

        <Panel title="Order sheet" note={lines.length ? plural(lines.length, "product") : undefined} className="lg:sticky lg:top-22" bodyClassName="px-0 pb-0">
          {lines.length === 0 ? <Empty icon={PackagePlus} title="Nothing added yet" hint="Products you add appear here." /> : (
            <ul className="max-h-[38vh] divide-y overflow-y-auto border-t">
              {lines.map((l) => (
                <li key={l.stock.product_id} className="px-5 py-3 text-sm">
                  <div className="flex items-start gap-2"><p className="min-w-0 flex-1 font-medium">{l.stock.name}</p><span className="nums">{money((cents(l.stock.unit_price) * l.quantity) / 100)}</span></div>
                  <div className="mt-2 flex items-center gap-2">
                    <Quantity line={l} onChange={(q) => update(l.stock.product_id, q)} />
                    <span className={cn("flex-1 text-xs", l.quantity > l.stock.available_quantity ? "font-medium text-bad" : "text-ink-2")}>{l.quantity > l.stock.available_quantity ? `Only ${count(l.stock.available_quantity)} available` : `of ${count(l.stock.available_quantity)}`}</span>
                    <Button variant="ghost" size="icon" className="size-8" aria-label={`Remove ${l.stock.name}`} onClick={() => setLines((all) => all.filter((x) => x !== l))}><Trash2 /></Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
          <form className="space-y-4 border-t p-5" onSubmit={(e) => { e.preventDefault(); if (!blocker && !create.isPending) create.mutate(); }}>
            <Field label="Delivery address">{(p) => <Input {...p} value={address} maxLength={400} onChange={(e) => setAddress(e.target.value)} />}</Field>
            <Field label="Notes (optional)">{(p) => <Textarea {...p} className="min-h-16" value={notes} maxLength={500} onChange={(e) => setNotes(e.target.value)} />}</Field>
            <div className="nums flex items-baseline justify-between"><span className="text-sm text-ink-2">Subtotal, before tax</span><span className="text-xl font-semibold">{money(subtotal)}</span></div>
            <Button type="submit" className="w-full" disabled={Boolean(blocker)} busy={create.isPending || create.isSuccess} aria-describedby="blocker">Place order</Button>
            <p id="blocker" className="text-center text-xs text-ink-2">{blocker ?? "Tax is added and stock is reserved when you place the order."}</p>
          </form>
        </Panel>
      </div>
    </>
  );
}
